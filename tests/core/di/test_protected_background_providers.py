
"""Tests for protected background dependency providers."""

from dependency_injector import providers

from seven.core.di.container import SevenContainer
from seven.core.integrations.background import (
    BackgroundTaskQueue,
    BackgroundWorkerPool,
    ProtectedBackgroundTaskEngine,
)


def create_container() -> SevenContainer:
    """Create a container isolated from application configuration."""
    container = SevenContainer()
    container.event_bus.override(providers.Object(None))
    return container


def test_background_providers_use_singletons() -> None:
    container = create_container()

    queue = container.background_task_queue()
    executor = container.protected_background_executor()
    worker_pool = container.background_worker_pool()

    assert isinstance(queue, BackgroundTaskQueue)
    assert isinstance(executor, ProtectedBackgroundTaskEngine)
    assert isinstance(worker_pool, BackgroundWorkerPool)

    assert container.background_task_queue() is queue
    assert container.protected_background_executor() is executor
    assert container.background_worker_pool() is worker_pool

    assert executor.tool_authorizer is container.tool_authorizer()
    assert (
        executor.tool_execution_engine
        is container.tool_execution_engine()
    )


def test_background_worker_pool_is_not_started_automatically() -> None:
    container = create_container()

    worker_pool = container.background_worker_pool()

    assert worker_pool.is_running is False
    assert worker_pool.active_worker_count == 0
