
"""Tests for the autonomous agent integration bridge."""

from uuid import UUID

import pytest

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.models import AgentStep, AgentTask
from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tools.context import ToolExecutionContext
from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.agent_bridge import IntegrationToolExecutor


class RegisteredTestTool(Tool):
    @property
    def definition(self):
        return ToolDefinition(
            name="read_text_file",
            description="Read a text file.",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call):
        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output={"message": "Tool executed"},
        )


class FakeToolEngine:
    def __init__(self, result=None):
        self.result = result
        self.received_call = None
        self.received_context = None

    async def execute(self, call, context=None):
        self.received_call = call
        self.received_context = context

        if self.result is not None:
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                success=self.result.success,
                output=self.result.output,
                error=self.result.error,
            )

        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output={"message": "Tool executed"},
        )


@pytest.fixture
def agent_data():
    task = AgentTask(goal="Read a file")
    step = AgentStep(
        instruction="Read the requested file",
        position=0,
    )
    return task, step


def build_call(task, step, context):
    return ToolCall(
        tool_name="read_text_file",
        arguments={"path": "example.txt"},
    )


def create_executor(engine, call_builder=build_call):
    registry = ToolRegistry()
    registry.register(RegisteredTestTool())

    permissions = ToolPermissionSet(
        permissions=(
            ToolPermission(
                tool_name="read_text_file",
                level=PermissionLevel.ALLOWED,
                reason="Explicitly permitted for bridge testing.",
            ),
        )
    )

    return IntegrationToolExecutor(
        tool_engine=engine,
        call_builder=call_builder,
        tool_registry=registry,
        safety_policy=SafetyPolicyEngine(
            permissions=permissions,
            default_permission=PermissionLevel.DENIED,
        ),
        confirmation_manager=ConfirmationManager(),
    )


@pytest.mark.asyncio
async def test_bridge_executes_tool_and_serializes_output(agent_data):
    task, step = agent_data
    engine = FakeToolEngine()

    executor = create_executor(engine)

    output = await executor.execute(task, step, {})

    assert output == '{"message": "Tool executed"}'
    assert engine.received_call.tool_name == "read_text_file"


@pytest.mark.asyncio
async def test_bridge_preserves_string_output(agent_data):
    task, step = agent_data

    engine = FakeToolEngine(
        ToolResult(
            call_id=UUID(int=0),
            tool_name="read_text_file",
            success=True,
            output="File content",
        )
    )

    executor = create_executor(engine)

    output = await executor.execute(task, step, {})

    assert output == "File content"


@pytest.mark.asyncio
async def test_bridge_raises_when_tool_execution_fails(agent_data):
    task, step = agent_data

    engine = FakeToolEngine(
        ToolResult(
            call_id=UUID(int=0),
            tool_name="read_text_file",
            success=False,
            error="Access denied",
        )
    )

    executor = create_executor(engine)

    with pytest.raises(RuntimeError, match="Access denied"):
        await executor.execute(task, step, {})


@pytest.mark.asyncio
async def test_bridge_rejects_invalid_call_builder_result(agent_data):
    task, step = agent_data

    executor = create_executor(
        FakeToolEngine(),
        lambda task, step, context: None,
    )

    with pytest.raises(TypeError, match="ToolCall"):
        await executor.execute(task, step, {})


def test_bridge_rejects_invalid_call_builder():
    registry = ToolRegistry()
    registry.register(RegisteredTestTool())

    with pytest.raises(TypeError, match="call_builder"):
        IntegrationToolExecutor(
            tool_engine=FakeToolEngine(),
            call_builder=None,
            tool_registry=registry,
            safety_policy=SafetyPolicyEngine(),
            confirmation_manager=ConfirmationManager(),
        )


@pytest.mark.asyncio
async def test_bridge_propagates_agent_task_id(agent_data):
    task, step = agent_data
    engine = FakeToolEngine()

    executor = create_executor(engine)

    await executor.execute(task, step, {})

    assert isinstance(engine.received_context, ToolExecutionContext)
    assert engine.received_context.task_id == task.task_id


@pytest.mark.asyncio
async def test_bridge_propagates_agent_step_metadata(agent_data):
    task, step = agent_data
    engine = FakeToolEngine()

    executor = create_executor(engine)

    await executor.execute(task, step, {})

    metadata = engine.received_context.metadata

    assert metadata["agent_step_id"] == str(step.step_id)
    assert metadata["agent_step_position"] == step.position
    assert metadata["agent_goal"] == task.goal
