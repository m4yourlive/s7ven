
"""Integration tests for protected scheduled task execution."""

from datetime import datetime, timezone

import pytest

from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.interfaces import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.scheduler.engine import ScheduledTaskEngine
from seven.core.integrations.scheduler.models import (
    ScheduleType,
    ScheduledTask,
    ScheduledTaskStatus,
)
from seven.core.integrations.scheduler.protected_executor import (
    ProtectedScheduledTaskExecutor,
)
from seven.core.integrations.scheduler.validation import (
    DefaultScheduleValidator,
)


class IntegrationTestTool(Tool):
    """A real registered tool used by scheduler integration tests."""

    def __init__(self) -> None:
        self._definition = ToolDefinition(
            name="system.health_check",
            description="Run a system health check.",
        )
        self.execute_calls = 0

    @property
    def definition(self) -> ToolDefinition:
        return self._definition

    async def execute(self, call: ToolCall) -> ToolResult:
        self.execute_calls += 1

        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output={"status": "healthy"},
        )


def create_scheduler(
    permission: PermissionLevel,
) -> tuple[ScheduledTaskEngine, IntegrationTestTool]:
    tool = IntegrationTestTool()

    registry = ToolRegistry()
    registry.register(tool)

    execution_engine = ToolExecutionEngine(registry)

    policy_engine = SafetyPolicyEngine(
        permissions=ToolPermissionSet(
            permissions=(
                ToolPermission(
                    tool_name="system.health_check",
                    level=permission,
                ),
            ),
        ),
    )

    authorizer = ToolAuthorizer(policy_engine)

    protected_executor = ProtectedScheduledTaskExecutor(
        tool_execution_engine=execution_engine,
        tool_authorizer=authorizer,
    )

    scheduler = ScheduledTaskEngine(
        action_handler=protected_executor,
        validator=DefaultScheduleValidator(),
    )

    return scheduler, tool


def create_task() -> ScheduledTask:
    return ScheduledTask(
        name="System health check",
        action="system.health_check",
        schedule_type=ScheduleType.ONCE,
        run_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        parameters={"verbose": True},
    )


@pytest.mark.asyncio
async def test_scheduler_executes_allowed_action_through_security_boundary():
    scheduler, tool = create_scheduler(PermissionLevel.ALLOWED)

    result = await scheduler.execute(create_task())

    assert result.status is ScheduledTaskStatus.COMPLETED
    assert result.output == {"status": "healthy"}
    assert result.error is None
    assert tool.execute_calls == 1


@pytest.mark.asyncio
async def test_scheduler_records_denied_action_without_executing_tool():
    scheduler, tool = create_scheduler(PermissionLevel.DENIED)

    result = await scheduler.execute(create_task())

    assert result.status is ScheduledTaskStatus.FAILED
    assert result.error is not None
    assert "denied" in result.error.casefold()
    assert tool.execute_calls == 0


@pytest.mark.asyncio
async def test_scheduler_blocks_action_requiring_approval():
    scheduler, tool = create_scheduler(
        PermissionLevel.REQUIRES_APPROVAL,
    )

    result = await scheduler.execute(create_task())

    assert result.status is ScheduledTaskStatus.FAILED
    assert result.error is not None
    assert "approval" in result.error.casefold()
    assert tool.execute_calls == 0


@pytest.mark.asyncio
async def test_scheduler_reauthorizes_each_execution():
    scheduler, tool = create_scheduler(PermissionLevel.ALLOWED)
    task = create_task()

    first = await scheduler.execute(task)
    second = await scheduler.execute(task)

    assert first.status is ScheduledTaskStatus.COMPLETED
    assert second.status is ScheduledTaskStatus.COMPLETED
    assert tool.execute_calls == 2
