
import pytest

from seven.core.events import EventBus
from seven.core.integrations import IntegrationServiceManager
from seven.core.runtime import (
    RuntimeManager,
    RuntimeStarted,
    RuntimeStarting,
    RuntimeState,
    RuntimeStopped,
    RuntimeStopping,
)
from seven.core.runtime.runtime_events import RuntimeFailed


class FakeConfigManager:
    def __init__(self, fail: bool = False):
        self.is_loaded = False
        self.fail = fail

    def load(self):
        if self.fail:
            raise RuntimeError("Configuration failed")

        self.is_loaded = True


class FakeLogger:
    def __init__(self, fail: bool = False):
        self.is_running = False
        self.fail = fail

    def start(self):
        if self.fail:
            raise RuntimeError("Logger failed")

        self.is_running = True

    def stop(self):
        self.is_running = False

    def get_logger(self, module: str):
        return FakeLog()


class FakeLog:
    def success(self, message: str):
        pass

    def info(self, message: str):
        pass

    def exception(self, message: str):
        pass


class FakeIntegrationService:
    def __init__(
        self,
        name: str,
        fail_start: bool = False,
        fail_stop: bool = False,
    ):
        self._name = name
        self._running = False
        self.fail_start = fail_start
        self.fail_stop = fail_stop

    @property
    def name(self):
        return self._name

    @property
    def is_running(self):
        return self._running

    def start(self):
        if self.fail_start:
            raise RuntimeError(f"{self.name} startup failed")

        self._running = True

    def stop(self):
        if self.fail_stop:
            raise RuntimeError(f"{self.name} shutdown failed")

        self._running = False


class FailingEventBus(EventBus):
    def __init__(self, fail_event_type):
        super().__init__()
        self.fail_event_type = fail_event_type
        self.failed_once = False

    def publish(self, event):
        if (
            isinstance(event, self.fail_event_type)
            and not self.failed_once
        ):
            self.failed_once = True
            raise RuntimeError(
                f"{type(event).__name__} publication failed"
            )

        return super().publish(event)


def create_manager(
    config=None,
    logger=None,
    bus=None,
    integration_manager=None,
):
    config = config or FakeConfigManager()
    logger = logger or FakeLogger()
    bus = bus or EventBus()

    manager = RuntimeManager(
        config_manager=config,
        logger_service_provider=lambda: logger,
        event_bus_provider=lambda: bus,
        integration_manager_provider=(
            (lambda: integration_manager)
            if integration_manager is not None
            else None
        ),
    )

    return manager, config, logger, bus


def test_initial_state():
    manager, _, _, _ = create_manager()

    assert manager.state == RuntimeState.STOPPED
    assert manager.is_running is False


def test_runtime_start():
    manager, config, logger, _ = create_manager()

    result = manager.start()

    assert result is True
    assert config.is_loaded
    assert logger.is_running
    assert manager.state == RuntimeState.RUNNING
    assert manager.is_running


def test_start_publishes_events():
    manager, _, _, bus = create_manager()
    received = []

    bus.subscribe(
        RuntimeStarting,
        lambda event: received.append("starting"),
    )
    bus.subscribe(
        RuntimeStarted,
        lambda event: received.append("started"),
    )

    manager.start()

    assert received == ["starting", "started"]


def test_start_is_idempotent():
    manager, _, logger, _ = create_manager()

    assert manager.start() is True
    assert manager.start() is False

    assert logger.is_running
    assert manager.state == RuntimeState.RUNNING


def test_runtime_stop():
    manager, _, logger, bus = create_manager()
    received = []

    manager.start()

    bus.subscribe(
        RuntimeStopping,
        lambda event: received.append("stopping"),
    )
    bus.subscribe(
        RuntimeStopped,
        lambda event: received.append("stopped"),
    )

    result = manager.stop()

    assert result is True
    assert received == ["stopping", "stopped"]
    assert logger.is_running is False
    assert manager.state == RuntimeState.STOPPED


def test_stop_is_idempotent():
    manager, _, _, _ = create_manager()

    manager.start()

    assert manager.stop() is True
    assert manager.stop() is False

    assert manager.state == RuntimeState.STOPPED


def test_config_failure():
    config = FakeConfigManager(fail=True)
    manager, _, logger, _ = create_manager(config=config)

    with pytest.raises(RuntimeError, match="Configuration failed"):
        manager.start()

    assert manager.state == RuntimeState.FAILED
    assert logger.is_running is False


def test_logger_failure():
    logger = FakeLogger(fail=True)
    manager, _, _, _ = create_manager(logger=logger)

    with pytest.raises(RuntimeError, match="Logger failed"):
        manager.start()

    assert manager.state == RuntimeState.FAILED
    assert logger.is_running is False


def test_start_failure_preserves_active_integration_manager():
    service = FakeIntegrationService(
        "filesystem",
        fail_stop=True,
    )
    failed_service = FakeIntegrationService(
        "processes",
        fail_start=True,
    )
    integration_manager = IntegrationServiceManager(
        [service, failed_service]
    )

    manager, _, logger, _ = create_manager(
        integration_manager=integration_manager,
    )

    with pytest.raises(ExceptionGroup):
        manager.start()

    assert manager.state == RuntimeState.FAILED
    assert logger.is_running is False
    assert integration_manager.is_running is True

    service.fail_stop = False

    assert manager.stop() is True
    assert integration_manager.is_running is False
    assert manager.state == RuntimeState.STOPPED


def test_start_failure_event_does_not_skip_cleanup():
    logger = FakeLogger()
    bus = FailingEventBus(RuntimeFailed)

    integration_manager = IntegrationServiceManager(
        [
            FakeIntegrationService(
                "filesystem",
                fail_start=True,
            )
        ]
    )

    manager, _, _, _ = create_manager(
        logger=logger,
        bus=bus,
        integration_manager=integration_manager,
    )

    with pytest.raises(ExceptionGroup):
        manager.start()

    assert logger.is_running is False
    assert manager.state == RuntimeState.FAILED
    assert integration_manager.is_running is False

def test_stopping_event_failure_does_not_skip_cleanup():
    bus = FailingEventBus(RuntimeStopping)
    manager, _, logger, _ = create_manager(bus=bus)

    manager.start()

    with pytest.raises(ExceptionGroup):
        manager.stop()

    assert logger.is_running is False
    assert manager.state == RuntimeState.FAILED

    assert manager.stop() is True
    assert manager.state == RuntimeState.STOPPED


def test_integration_shutdown_failure_can_be_retried():
    service = FakeIntegrationService(
        "filesystem",
        fail_stop=True,
    )
    integration_manager = IntegrationServiceManager([service])

    manager, _, logger, _ = create_manager(
        integration_manager=integration_manager,
    )
    manager.start()

    with pytest.raises(ExceptionGroup):
        manager.stop()

    assert integration_manager.is_running is True
    assert logger.is_running is False
    assert manager.state == RuntimeState.FAILED

    service.fail_stop = False

    assert manager.stop() is True
    assert manager.state == RuntimeState.STOPPED
    assert integration_manager.is_running is False
