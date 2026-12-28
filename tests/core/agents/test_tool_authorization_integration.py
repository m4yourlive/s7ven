
"""Integration tests for protected autonomous tool execution."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from seven.core.ai.engine import AIEngine
from seven.core.ai.models import FunctionCall, GenerationResponse
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.agents.confirmation import ConfirmationStatus
from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.models import AgentTask
from seven.core.agents.reasoning import ReasoningStatus
from seven.core.agents.reasoning_engine import ReasoningEngine
from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.interfaces import Tool
from seven.core.agents.tools.models import ToolCall, ToolDefinition, ToolResult
from seven.core.agents.tools.registry import ToolRegistry


class CountingTool(Tool):
    """Track whether a real tool execution occurred."""

    def __init__(self) -> None:
        self.execution_count = 0

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="counting_tool",
            description="Record a test execution.",
            parameters={
                "type": "object",
                "properties": {
                    "value": {"type": "string"},
                },
                "required": ["value"],
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        self.execution_count += 1

        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output=call.arguments["value"],
        )


def create_response(
    *,
    content: str = "",
    tool_calls: tuple[FunctionCall, ...] = (),
) -> GenerationResponse:
    """Create a mocked AI provider response."""
    return GenerationResponse(
        content=content,
        model="gpt-4o-mini",
        provider="openai",
        tool_calls=tool_calls,
    )


def create_engine(
    permission: PermissionLevel,
    *,
    confirmation_manager: ConfirmationManager | None = None,
    confirmation_timeout_seconds: float = 60.0,
) -> tuple[ReasoningEngine, CountingTool, AIEngine]:
    """Build the real execution stack with a mocked AI provider."""
    provider = OpenAIProvider(api_key="test-api-key")
    ai_engine = AIEngine(provider)

    function_call = FunctionCall(
        call_id="call-authorization-test",
        name="counting_tool",
        arguments={"value": "integration-test"},
    )

    ai_engine.generate = AsyncMock(
        side_effect=[
            create_response(tool_calls=(function_call,)),
            create_response(content="Task completed."),
        ]
    )  # type: ignore[method-assign]

    tool = CountingTool()
    registry = ToolRegistry()
    registry.register(tool)

    execution_engine = ToolExecutionEngine(registry)

    policy = SafetyPolicyEngine(
        permissions=ToolPermissionSet(
            permissions=(
                ToolPermission(
                    tool_name="counting_tool",
                    level=permission,
                ),
            )
        ),
        default_permission=PermissionLevel.DENIED,
    )

    reasoning_engine = ReasoningEngine(
        ai_engine=ai_engine,
        tool_execution_engine=execution_engine,
        model="gpt-4o-mini",
        tool_authorizer=ToolAuthorizer(policy),
        confirmation_manager=confirmation_manager,
        confirmation_timeout_seconds=confirmation_timeout_seconds,
    )

    return reasoning_engine, tool, ai_engine


async def wait_for_pending_request(
    manager: ConfirmationManager,
):
    """Wait until a confirmation request becomes available."""
    async with asyncio.timeout(2):
        while True:
            requests = manager.list_pending()

            if requests:
                return requests[0]

            await asyncio.sleep(0.001)


@pytest.mark.asyncio
async def test_denied_tool_never_reaches_execution_engine() -> None:
    engine, tool, ai_engine = create_engine(PermissionLevel.DENIED)

    result = await engine.reason(
        AgentTask(goal="Execute the protected tool.")
    )

    assert result.status is ReasoningStatus.COMPLETED
    assert tool.execution_count == 0
    assert ai_engine.generate.await_count == 2

    follow_up_request = ai_engine.generate.await_args_list[1].args[0]
    tool_message = follow_up_request.messages[-1]

    assert tool_message.role.value == "tool"
    assert "execution_blocked" in tool_message.content
    assert "deny" in tool_message.content


@pytest.mark.asyncio
async def test_allowed_tool_executes_through_real_execution_engine() -> None:
    engine, tool, ai_engine = create_engine(PermissionLevel.ALLOWED)

    result = await engine.reason(
        AgentTask(goal="Execute the permitted tool.")
    )

    assert result.status is ReasoningStatus.COMPLETED
    assert tool.execution_count == 1
    assert ai_engine.generate.await_count == 2

    follow_up_request = ai_engine.generate.await_args_list[1].args[0]
    tool_message = follow_up_request.messages[-1]

    assert tool_message.role.value == "tool"
    assert "integration-test" in tool_message.content


@pytest.mark.asyncio
async def test_approved_tool_executes_only_after_confirmation() -> None:
    manager = ConfirmationManager()
    engine, tool, ai_engine = create_engine(
        PermissionLevel.REQUIRES_APPROVAL,
        confirmation_manager=manager,
    )

    reasoning_task = asyncio.create_task(
        engine.reason(
            AgentTask(goal="Execute the approved tool.")
        )
    )

    request = await wait_for_pending_request(manager)

    assert request.status is ConfirmationStatus.PENDING
    assert tool.execution_count == 0

    manager.resolve(request.request_id, approved=True)

    result = await reasoning_task

    assert result.status is ReasoningStatus.COMPLETED
    assert tool.execution_count == 1
    assert manager.get_request(request.request_id).status is (
        ConfirmationStatus.CONSUMED
    )
    assert ai_engine.generate.await_count == 2


@pytest.mark.asyncio
async def test_rejected_tool_never_reaches_execution_engine() -> None:
    manager = ConfirmationManager()
    engine, tool, ai_engine = create_engine(
        PermissionLevel.REQUIRES_APPROVAL,
        confirmation_manager=manager,
    )

    reasoning_task = asyncio.create_task(
        engine.reason(
            AgentTask(goal="Execute the rejected tool.")
        )
    )

    request = await wait_for_pending_request(manager)

    assert tool.execution_count == 0

    manager.resolve(request.request_id, approved=False)

    result = await reasoning_task

    assert result.status is ReasoningStatus.COMPLETED
    assert tool.execution_count == 0
    assert manager.get_request(request.request_id).status is (
        ConfirmationStatus.REJECTED
    )
    assert ai_engine.generate.await_count == 2


@pytest.mark.asyncio
async def test_expired_confirmation_never_reaches_execution_engine() -> None:
    manager = ConfirmationManager()
    engine, tool, ai_engine = create_engine(
        PermissionLevel.REQUIRES_APPROVAL,
        confirmation_manager=manager,
        confirmation_timeout_seconds=0.02,
    )

    result = await engine.reason(
        AgentTask(goal="Execute the expired tool.")
    )

    requests = tuple(
        request
        for request in manager.list_pending()
    )

    assert result.status is ReasoningStatus.COMPLETED
    assert tool.execution_count == 0
    assert manager.pending_count == 0
    assert ai_engine.generate.await_count == 2

    assert not requests
