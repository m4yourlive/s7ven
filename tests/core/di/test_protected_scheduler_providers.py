
"""Tests for protected scheduler dependency providers."""

from dependency_injector import providers

from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.di.container import SevenContainer
from seven.core.integrations.scheduler.engine import ScheduledTaskEngine
from seven.core.integrations.scheduler.protected_executor import (
    ProtectedScheduledTaskExecutor,
)
from seven.core.integrations.scheduler.validation import (
    DefaultScheduleValidator,
)


def create_container() -> SevenContainer:
    """Create an isolated container without loading application config."""
    container = SevenContainer()
    container.event_bus.override(providers.Object(None))
    return container


def test_protected_scheduler_executor_uses_shared_security_dependencies():
    container = create_container()

    executor = container.protected_scheduled_task_executor()

    assert isinstance(executor, ProtectedScheduledTaskExecutor)
    assert isinstance(executor.tool_execution_engine, ToolExecutionEngine)
    assert isinstance(executor.tool_authorizer, ToolAuthorizer)

    assert executor.tool_execution_engine is container.tool_execution_engine()
    assert executor.tool_authorizer is container.tool_authorizer()


def test_scheduled_task_engine_uses_protected_executor():
    container = create_container()

    engine = container.scheduled_task_engine()

    assert isinstance(engine, ScheduledTaskEngine)
    assert isinstance(
        engine._action_handler,
        ProtectedScheduledTaskExecutor,
    )
    assert isinstance(engine._validator, DefaultScheduleValidator)


def test_protected_scheduler_dependencies_are_shared():
    container = create_container()

    assert (
        container.protected_scheduled_task_executor()
        is container.protected_scheduled_task_executor()
    )
    assert (
        container.scheduled_task_engine()
        is container.scheduled_task_engine()
    )
