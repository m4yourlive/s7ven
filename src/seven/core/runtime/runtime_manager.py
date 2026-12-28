
from collections.abc import Callable
from threading import RLock

from seven.core.config import ConfigurationManager
from seven.core.events import EventBus
from seven.core.integrations import IntegrationServiceManager
from seven.core.logging import LoggerService
from seven.core.runtime.runtime_events import (
    RuntimeFailed,
    RuntimeStarted,
    RuntimeStarting,
    RuntimeStopped,
    RuntimeStopping,
)
from seven.core.runtime.runtime_state import RuntimeState


class RuntimeManager:
    """Control the lifecycle of the Seven application."""

    def __init__(
        self,
        config_manager: ConfigurationManager,
        logger_service_provider: Callable[[], LoggerService],
        event_bus_provider: Callable[[], EventBus],
        integration_manager_provider: (
            Callable[[], IntegrationServiceManager] | None
        ) = None,
    ) -> None:
        self._config_manager = config_manager
        self._logger_service_provider = logger_service_provider
        self._event_bus_provider = event_bus_provider
        self._integration_manager_provider = integration_manager_provider

        self._logger_service: LoggerService | None = None
        self._event_bus: EventBus | None = None
        self._integration_manager: IntegrationServiceManager | None = None

        self._state = RuntimeState.STOPPED
        self._lock = RLock()

    @property
    def state(self) -> RuntimeState:
        return self._state

    @property
    def is_running(self) -> bool:
        return self._state == RuntimeState.RUNNING

    def start(self) -> bool:
        """Initialize core services and start Seven."""

        with self._lock:
            if self._state == RuntimeState.RUNNING:
                return False

            if self._state in (
                RuntimeState.STARTING,
                RuntimeState.STOPPING,
            ):
                raise RuntimeError(
                    f"Cannot start while runtime is {self._state.value}"
                )

            if (
                self._integration_manager is not None
                and self._integration_manager.is_running
            ):
                raise RuntimeError(
                    "Cannot start while integration services remain active. "
                    "Stop the runtime before retrying startup."
                )

            self._state = RuntimeState.STARTING

            try:
                if not self._config_manager.is_loaded:
                    self._config_manager.load()

                self._logger_service = self._logger_service_provider()
                self._logger_service.start()

                self._event_bus = self._event_bus_provider()
                self._event_bus.publish(RuntimeStarting())

                if self._integration_manager_provider is not None:
                    self._integration_manager = (
                        self._integration_manager_provider()
                    )
                    self._integration_manager.start()

                self._state = RuntimeState.RUNNING

                self._logger_service.get_logger(
                    "RuntimeManager"
                ).success("Seven runtime started")

                self._event_bus.publish(RuntimeStarted())

                return True

            except Exception as startup_error:
                self._state = RuntimeState.FAILED
                cleanup_errors: list[Exception] = []

                if (
                    self._integration_manager is not None
                    and self._integration_manager.is_running
                ):
                    try:
                        self._integration_manager.stop()
                    except Exception as cleanup_error:
                        cleanup_errors.append(cleanup_error)

                if (
                    self._integration_manager is not None
                    and not self._integration_manager.is_running
                ):
                    self._integration_manager = None

                if (
                    self._logger_service is not None
                    and self._logger_service.is_running
                ):
                    try:
                        self._logger_service.stop()
                    except Exception as cleanup_error:
                        cleanup_errors.append(cleanup_error)

                if (
                    self._logger_service is not None
                    and not self._logger_service.is_running
                ):
                    self._logger_service = None

                if self._event_bus is not None:
                    try:
                        self._event_bus.publish(
                            RuntimeFailed(reason=str(startup_error))
                        )
                    except Exception as cleanup_error:
                        cleanup_errors.append(cleanup_error)

                if cleanup_errors:
                    raise ExceptionGroup(
                        "Runtime startup and cleanup failed.",
                        [startup_error, *cleanup_errors],
                    ) from startup_error

                self._event_bus = None
                raise

    def stop(self) -> bool:
        """Gracefully shut down Seven."""

        with self._lock:
            if self._state == RuntimeState.STOPPED:
                return False

            if self._state in (
                RuntimeState.STARTING,
                RuntimeState.STOPPING,
            ):
                raise RuntimeError(
                    f"Cannot stop while runtime is {self._state.value}"
                )

            self._state = RuntimeState.STOPPING
            errors: list[Exception] = []

            if self._event_bus is not None:
                try:
                    self._event_bus.publish(RuntimeStopping())
                except Exception as error:
                    errors.append(error)

            if (
                self._logger_service is not None
                and self._logger_service.is_running
            ):
                try:
                    self._logger_service.get_logger(
                        "RuntimeManager"
                    ).info("Seven runtime shutting down")
                except Exception as error:
                    errors.append(error)

            if (
                self._integration_manager is not None
                and self._integration_manager.is_running
            ):
                try:
                    self._integration_manager.stop()
                except Exception as error:
                    errors.append(error)

            integrations_stopped = (
                self._integration_manager is None
                or not self._integration_manager.is_running
            )

            if integrations_stopped:
                self._integration_manager = None

                if self._event_bus is not None:
                    try:
                        self._event_bus.publish(RuntimeStopped())
                    except Exception as error:
                        errors.append(error)

            if (
                self._logger_service is not None
                and self._logger_service.is_running
            ):
                try:
                    self._logger_service.stop()
                except Exception as error:
                    errors.append(error)

            if (
                self._logger_service is not None
                and not self._logger_service.is_running
            ):
                self._logger_service = None

            if errors:
                self._state = RuntimeState.FAILED
                raise ExceptionGroup(
                    "Runtime shutdown failed.",
                    errors,
                )

            self._state = RuntimeState.STOPPED
            self._event_bus = None
            self._integration_manager = None
            self._logger_service = None

            return True
