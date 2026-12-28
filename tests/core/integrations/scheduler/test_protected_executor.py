
"""Tests for protected scheduled task execution."""

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import (
    ToolAuthorizationDeniedError,
    ToolAuthorizer,
)
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.interfaces import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.scheduler.protected_executor import (
    ProtectedScheduledTaskExecutor,
)


class FakeTool(Tool):
    """Provide a real registered tool for execution tests."""

    def __init__(self, *, success: bool = True) -> None:
        self._definition = ToolDefinition(
            name="system.health_check",
            description="Run a system health check.",
        )
        self.success = success
        self.execute_calls = 0
        self.last_call = None

    @property
    def definition(self) -> ToolDefinition:
        return self._definition

    async def execute(self, call: ToolCall) -> ToolResult:
        self.execute_calls += 1
        self.last_call = call

        if self.success:
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                success=True,
                output={"status": "healthy"},
            )

        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=False,
            error="Health check failed.",
        )


def create_executor(
    permission: PermissionLevel = PermissionLevel.ALLOWED,
    *,
    tool: FakeTool | None = None,
) -> tuple[ProtectedScheduledTaskExecutor, FakeTool]:
    registered_tool = tool or FakeTool()

    registry = ToolRegistry()
    registry.register(registered_tool)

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

    return (
        ProtectedScheduledTaskExecutor(
            tool_execution_engine=execution_engine,
            tool_authorizer=authorizer,
        ),
        registered_tool,
    )


@pytest.mark.asyncio
async def test_allowed_scheduled_action_executes():
    executor, tool = create_executor()

    result = await executor.execute(
        "system.health_check",
        {"verbose": True},
    )

    assert result == {"status": "healthy"}
    assert tool.execute_calls == 1
    assert tool.last_call.arguments == {"verbose": True}


@pytest.mark.asyncio
async def test_denied_action_never_reaches_execution():
    executor, tool = create_executor(
        PermissionLevel.DENIED,
    )

    with pytest.raises(ToolAuthorizationDeniedError):
        await executor.execute(
            "system.health_check",
            {},
        )

    assert tool.execute_calls == 0


@pytest.mark.asyncio
async def test_approval_required_action_is_not_executed():
    executor, tool = create_executor(
        PermissionLevel.REQUIRES_APPROVAL,
    )

    with pytest.raises(PermissionError, match="approval"):
        await executor.execute(
            "system.health_check",
            {},
        )

    assert tool.execute_calls == 0


@pytest.mark.asyncio
async def test_unregistered_action_is_rejected():
    executor, tool = create_executor()

    with pytest.raises(Exception, match="not registered"):
        await executor.execute(
            "system.unknown_action",
            {},
        )

    assert tool.execute_calls == 0


@pytest.mark.asyncio
async def test_failed_tool_result_raises_runtime_error():
    executor, tool = create_executor(
        tool=FakeTool(success=False),
    )

    with pytest.raises(RuntimeError, match="Health check failed"):
        await executor.execute(
            "system.health_check",
            {},
        )

    assert tool.execute_calls == 1


@pytest.mark.asyncio
async def test_each_execution_is_authorized_independently():
    executor, tool = create_executor()

    first = await executor.execute(
        "system.health_check",
        {},
    )
    second = await executor.execute(
        "system.health_check",
        {},
    )

    assert first == {"status": "healthy"}
    assert second == {"status": "healthy"}
    assert tool.execute_calls == 2


@pytest.mark.asyncio
async def test_empty_action_is_rejected():
    executor, tool = create_executor()

    with pytest.raises(ValueError, match="cannot be empty"):
        await executor.execute("", {})

    assert tool.execute_calls == 0


@pytest.mark.asyncio
async def test_invalid_parameters_are_rejected():
    executor, tool = create_executor()

    with pytest.raises(TypeError, match="dictionary"):
        await executor.execute(
            "system.health_check",
            [],
        )

    assert tool.execute_calls == 0
