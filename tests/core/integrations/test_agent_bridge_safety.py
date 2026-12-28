
import asyncio

import pytest

from seven.core.agents.confirmation import ConfirmationStatus
from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.interfaces.executor import Executor
from seven.core.agents.models import AgentStep, AgentTask
from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import ToolCall, ToolDefinition, ToolResult
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.agent_bridge import IntegrationToolExecutor


class FakeTool(Tool):
    def __init__(self, definition):
        self._definition = definition

    @property
    def definition(self):
        return self._definition

    async def execute(self, call):
        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output="Executed",
        )


class FakeToolEngine:
    def __init__(self):
        self.calls = []

    async def execute(self, call, context=None):
        self.calls.append((call, context))
        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output="Executed",
        )


def build_call(task, step, context):
    return ToolCall(
        tool_name="read_text_file",
        arguments={"path": "example.txt"},
    )


def create_executor(
    permission=PermissionLevel.ALLOWED,
    requires_confirmation=False,
):
    definition = ToolDefinition(
        name="read_text_file",
        description="Read a text file",
        parameters={},
        requires_confirmation=requires_confirmation,
    )

    registry = ToolRegistry()
    registry.register(FakeTool(definition))

    engine = FakeToolEngine()
    confirmation_manager = ConfirmationManager()

    policy = SafetyPolicyEngine(
        permissions=ToolPermissionSet(
            permissions=(
                ToolPermission(
                    tool_name="read_text_file",
                    level=permission,
                ),
            )
        )
    )

    executor = IntegrationToolExecutor(
        tool_engine=engine,
        call_builder=build_call,
        tool_registry=registry,
        safety_policy=policy,
        confirmation_manager=confirmation_manager,
    )

    return executor, engine, confirmation_manager


@pytest.fixture
def agent_data():
    return (
        AgentTask(goal="Read a file"),
        AgentStep(
            instruction="Read the requested file",
            position=0,
        ),
    )


async def wait_for_pending_request(manager):
    for _ in range(100):
        requests = manager.list_pending()

        if requests:
            return requests[0]

        await asyncio.sleep(0.01)

    pytest.fail("Confirmation request was not created.")


@pytest.mark.asyncio
async def test_allowed_tool_executes(agent_data):
    task, step = agent_data
    executor, engine, _ = create_executor()

    output = await executor.execute(task, step, {})

    assert output == "Executed"
    assert len(engine.calls) == 1


@pytest.mark.asyncio
async def test_denied_tool_never_executes(agent_data):
    task, step = agent_data
    executor, engine, _ = create_executor(
        permission=PermissionLevel.DENIED,
    )

    with pytest.raises(PermissionError):
        await executor.execute(task, step, {})

    assert engine.calls == []


@pytest.mark.asyncio
async def test_approval_is_required_before_execution(agent_data):
    task, step = agent_data
    executor, engine, manager = create_executor(
        permission=PermissionLevel.REQUIRES_APPROVAL,
    )

    execution = asyncio.create_task(
        executor.execute(task, step, {})
    )

    request = await wait_for_pending_request(manager)

    assert engine.calls == []

    manager.resolve(
        request.request_id,
        approved=True,
    )

    assert await execution == "Executed"
    assert len(engine.calls) == 1

    assert (
        manager.get_request(request.request_id).status
        is ConfirmationStatus.CONSUMED
    )


@pytest.mark.asyncio
async def test_rejected_approval_never_executes(agent_data):
    task, step = agent_data
    executor, engine, manager = create_executor(
        permission=PermissionLevel.REQUIRES_APPROVAL,
    )

    execution = asyncio.create_task(
        executor.execute(task, step, {})
    )

    request = await wait_for_pending_request(manager)

    manager.resolve(
        request.request_id,
        approved=False,
        reason="User rejected the request.",
    )

    with pytest.raises(PermissionError, match="User rejected"):
        await execution

    assert engine.calls == []


@pytest.mark.asyncio
async def test_confirmation_flag_requires_approval(agent_data):
    task, step = agent_data
    executor, engine, manager = create_executor(
        permission=PermissionLevel.ALLOWED,
        requires_confirmation=True,
    )

    execution = asyncio.create_task(
        executor.execute(task, step, {})
    )

    request = await wait_for_pending_request(manager)

    assert engine.calls == []

    manager.resolve(
        request.request_id,
        approved=True,
    )

    assert await execution == "Executed"
    assert len(engine.calls) == 1


@pytest.mark.asyncio
async def test_approval_timeout_never_executes(agent_data):
    task, step = agent_data
    executor, engine, _ = create_executor(
        permission=PermissionLevel.REQUIRES_APPROVAL,
    )

    executor._confirmation_timeout_seconds = 0.01

    with pytest.raises(PermissionError):
        await executor.execute(task, step, {})

    assert engine.calls == []


@pytest.mark.asyncio
async def test_consumed_approval_cannot_be_reused():
    manager = ConfirmationManager()

    call = ToolCall(
        tool_name="read_text_file",
        arguments={"path": "example.txt"},
    )

    request = manager.create_request(call)

    manager.resolve(request.request_id, approved=True)

    assert manager.consume_approval(request.request_id, call) is True
    assert manager.consume_approval(request.request_id, call) is False


@pytest.mark.asyncio
async def test_approval_cannot_authorize_different_tool_call():
    manager = ConfirmationManager()

    original_call = ToolCall(
        tool_name="read_text_file",
        arguments={"path": "example.txt"},
    )

    different_call = ToolCall(
        tool_name="read_text_file",
        arguments={"path": "secret.txt"},
    )

    request = manager.create_request(original_call)

    manager.resolve(request.request_id, approved=True)

    assert (
        manager.consume_approval(request.request_id, different_call)
        is False
    )


@pytest.mark.asyncio
async def test_expired_approval_cannot_be_consumed():
    manager = ConfirmationManager()

    call = ToolCall(
        tool_name="read_text_file",
        arguments={"path": "example.txt"},
    )

    request = manager.create_request(
        call,
        timeout_seconds=0.01,
    )

    await asyncio.sleep(0.02)

    decision = await manager.wait_for_decision(request.request_id)

    assert decision.status is ConfirmationStatus.EXPIRED
    assert manager.consume_approval(request.request_id, call) is False
