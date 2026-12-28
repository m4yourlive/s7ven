
"""Tests for protected background task execution."""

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
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskStatus,
)
from seven.core.integrations.background.protected_executor import (
    ProtectedBackgroundTaskEngine,
)


class CountingTool(Tool):
    """A test tool that records actual executions."""

    def __init__(self) -> None:
        self.execution_count = 0

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="background.echo",
            description="Return a background task message.",
            parameters={
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                },
                "required": ["message"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        self.execution_count += 1

        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output=call.arguments["message"],
        )


def create_executor(
    permission_level: PermissionLevel,
) -> tuple[ProtectedBackgroundTaskEngine, CountingTool]:
    tool = CountingTool()

    registry = ToolRegistry()
    registry.register(tool)

    execution_engine = ToolExecutionEngine(registry)

    policy_engine = SafetyPolicyEngine(
        permissions=ToolPermissionSet(
            permissions=(
                ToolPermission(
                    tool_name="background.echo",
                    level=permission_level,
                ),
            ),
        ),
    )

    authorizer = ToolAuthorizer(policy_engine)

    executor = ProtectedBackgroundTaskEngine(
        tool_execution_engine=execution_engine,
        tool_authorizer=authorizer,
    )

    return executor, tool


def create_task() -> BackgroundTask:
    return BackgroundTask(
        name="Background authorization test",
        action="background.echo",
        parameters={"message": "Execution completed."},
    )


@pytest.mark.asyncio
async def test_allowed_background_tool_executes() -> None:
    executor, tool = create_executor(PermissionLevel.ALLOWED)

    result = await executor.execute(create_task())

    assert result.status is BackgroundTaskStatus.COMPLETED
    assert result.output == "Execution completed."
    assert tool.execution_count == 1


@pytest.mark.asyncio
async def test_denied_background_tool_never_executes() -> None:
    executor, tool = create_executor(PermissionLevel.DENIED)

    result = await executor.execute(create_task())

    assert result.status is BackgroundTaskStatus.FAILED
    assert result.error is not None
    assert "Authorization failed" in result.error
    assert tool.execution_count == 0


@pytest.mark.asyncio
async def test_background_tool_requires_approval_before_execution() -> None:
    executor, tool = create_executor(
        PermissionLevel.REQUIRES_APPROVAL,
    )

    result = await executor.execute(create_task())

    assert result.status is BackgroundTaskStatus.FAILED
    assert result.error is not None
    assert "confirmation" in result.error.lower()
    assert tool.execution_count == 0


@pytest.mark.asyncio
async def test_protected_executor_rejects_legacy_action_handler() -> None:
    executor, _ = create_executor(PermissionLevel.ALLOWED)

    with pytest.raises(
        RuntimeError,
        match="Direct background action handlers are not permitted",
    ):
        executor._action_handler(
            "background.echo",
            {"message": "Bypass attempt."},
        )
