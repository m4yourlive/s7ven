
"""Tests for background worker lifecycle integration."""

from unittest.mock import AsyncMock

import pytest

from seven.core.integrations.background.lifecycle import (
    BackgroundWorkerIntegrationService,
)
from seven.core.integrations.background.queue import BackgroundTaskQueue
from seven.core.integrations.background.worker import BackgroundWorkerPool
from seven.core.integrations.background.executor import BackgroundTaskEngine


@pytest.fixture
def service() -> BackgroundWorkerIntegrationService:
    pool = BackgroundWorkerPool(
        task_queue=BackgroundTaskQueue(),
        executor=BackgroundTaskEngine(
            lambda action, parameters: None
        ),
        worker_count=1,
    )
    return BackgroundWorkerIntegrationService(pool)


def test_service_exposes_integration_contract(
    service: BackgroundWorkerIntegrationService,
) -> None:
    assert service.name == "background-worker-pool"
    assert service.is_running is False


def test_service_starts_and_stops_worker_pool(
    service: BackgroundWorkerIntegrationService,
) -> None:
    service.start()

    try:
        assert service.is_running is True
    finally:
        service.stop()

    assert service.is_running is False


def test_service_start_is_idempotent(
    service: BackgroundWorkerIntegrationService,
) -> None:
    service.start()

    try:
        thread = service._thread

        service.start()

        assert service._thread is thread
        assert service.is_running is True
    finally:
        service.stop()


def test_service_stop_before_start_is_safe(
    service: BackgroundWorkerIntegrationService,
) -> None:
    service.stop()

    assert service.is_running is False


def test_service_rejects_invalid_worker_pool() -> None:
    with pytest.raises(TypeError):
        BackgroundWorkerIntegrationService(None)  # type: ignore[arg-type]
