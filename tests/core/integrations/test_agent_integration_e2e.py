
"""End-to-end tests for autonomous agent system integration."""

import asyncio

import pytest

from seven.core.agents.autonomous_agent import AutonomousAgent
from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.interfaces import Executor, Planner
from seven.core.agents.models import AgentPlan, AgentStep, AgentTask
from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.agent_bridge import IntegrationToolExecutor


class FakeTool(Tool):
    def __init__(self, success=True):
        self.success = success

    @property
    def definition(self):
        return ToolDefinition(
            name="test_integration",
            description="Execute a test integration.",
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        )

    async def execute(self, call):
        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=self.success,
            output={"completed": True} if self.success else None,
            error=None if self.success else "Simulated tool failure.",
        )


class FakeToolEngine:
    def __init__(self, registry):
        self.registry = registry

    async def execute(self, call, context=None):
        tool = self.registry.get(call.tool_name)
        return await tool.execute(call)


class FakePlanner(Planner):
    async def plan(self, task):
        return AgentPlan(
            task_id=task.task_id,
            steps=(
                AgentStep(
                    instruction="Execute test integration.",
                    position=0,
                ),
            ),
        )


class BridgeExecutor(Executor):
    def __init__(self, bridge):
        self.bridge = bridge

    async def execute(self, task, step, context):
        return await self.bridge.execute(task, step, context)


def create_agent(
    permission_level=PermissionLevel.ALLOWED,
    tool_success=True,
):
    registry = ToolRegistry()
    registry.register(FakeTool(success=tool_success))

    permissions = ToolPermissionSet(
        permissions=(
            ToolPermission(
                tool_name="test_integration",
                level=permission_level,
                reason=(
                    "Tool execution denied by integration test policy."
                    if permission_level is PermissionLevel.DENIED
                    else "Integration test permission."
                ),
            ),
        )
    )

    confirmation_manager = ConfirmationManager()

    bridge = IntegrationToolExecutor(
        tool_engine=FakeToolEngine(registry),
        call_builder=lambda task, step, context: ToolCall(
            tool_name="test_integration",
            arguments={},
        ),
        tool_registry=registry,
        safety_policy=SafetyPolicyEngine(
            permissions=permissions,
            default_permission=PermissionLevel.DENIED,
        ),
        confirmation_manager=confirmation_manager,
    )

    agent = AutonomousAgent(
        planner=FakePlanner(),
        executor=BridgeExecutor(bridge),
    )

    return agent, confirmation_manager


async def wait_for_pending_request(confirmation_manager):
    for _ in range(100):
        requests = confirmation_manager.list_pending()

        if requests:
            return requests[0]

        await asyncio.sleep(0.01)

    raise AssertionError("Confirmation request was not created.")


@pytest.mark.asyncio
async def test_agent_executes_integration_tool_end_to_end():
    agent, _ = create_agent()
    task = AgentTask(goal="Execute integration test.")

    result = await agent.run(task)

    assert result.success is True
    assert result.task_id == task.task_id
    assert result.output == '{"completed": true}'
    assert len(result.completed_step_ids) == 1


@pytest.mark.asyncio
async def test_agent_waits_for_approval_before_execution():
    agent, confirmation_manager = create_agent(
        PermissionLevel.REQUIRES_APPROVAL
    )
    task = AgentTask(goal="Execute protected integration.")

    running_task = asyncio.create_task(agent.run(task))
    request = await wait_for_pending_request(confirmation_manager)

    assert not running_task.done()

    confirmation_manager.resolve(
        request.request_id,
        approved=True,
        decided_by="test",
    )

    result = await running_task

    assert result.success is True
    assert result.output == '{"completed": true}'


@pytest.mark.asyncio
async def test_agent_rejects_execution_when_approval_is_denied():
    agent, confirmation_manager = create_agent(
        PermissionLevel.REQUIRES_APPROVAL
    )
    task = AgentTask(goal="Execute protected integration.")

    running_task = asyncio.create_task(agent.run(task))
    request = await wait_for_pending_request(confirmation_manager)

    confirmation_manager.resolve(
        request.request_id,
        approved=False,
        decided_by="test",
        reason="Rejected by end-to-end test.",
    )

    result = await running_task

    assert result.success is False
    assert "Rejected by end-to-end test." in result.error


@pytest.mark.asyncio
async def test_agent_propagates_tool_execution_failure():
    agent, _ = create_agent(tool_success=False)
    task = AgentTask(goal="Execute failing integration.")

    result = await agent.run(task)

    assert result.success is False
    assert "Simulated tool failure." in result.error
    assert result.failed_step_id is not None
    assert result.completed_step_ids == ()


@pytest.mark.asyncio
async def test_agent_rejects_tool_execution_denied_by_policy():
    agent, _ = create_agent(PermissionLevel.DENIED)
    task = AgentTask(goal="Execute denied integration.")

    result = await agent.run(task)

    assert result.success is False
    assert "denied" in result.error.lower()
    assert result.failed_step_id is not None
    assert result.completed_step_ids == ()


@pytest.mark.asyncio
async def test_agent_rejects_invalid_task():
    agent, _ = create_agent()

    with pytest.raises(TypeError):
        await agent.run(None)

    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_agent_records_completed_state_after_execution():
    agent, _ = create_agent()
    task = AgentTask(goal="Verify completed agent state.")

    result = await agent.run(task)
    state = agent.get_state(task.task_id)

    assert result.success is True
    assert state is not None
    assert state.status.name == "COMPLETED"
    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_agent_records_failed_state_after_execution_failure():
    agent, _ = create_agent(tool_success=False)
    task = AgentTask(goal="Verify failed agent state.")

    result = await agent.run(task)
    state = agent.get_state(task.task_id)

    assert result.success is False
    assert state is not None
    assert state.status.name == "FAILED"
    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_agent_cleans_active_state_after_policy_denial():
    agent, _ = create_agent(PermissionLevel.DENIED)
    task = AgentTask(goal="Verify cleanup after policy denial.")

    result = await agent.run(task)

    assert result.success is False
    assert agent.get_state(task.task_id) is not None
    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_agent_handles_multiple_sequential_executions():
    agent, _ = create_agent()

    first_task = AgentTask(goal="First integration execution.")
    second_task = AgentTask(goal="Second integration execution.")

    first_result = await agent.run(first_task)
    second_result = await agent.run(second_task)

    assert first_result.success is True
    assert second_result.success is True

    assert agent.get_state(first_task.task_id) is not None
    assert agent.get_state(second_task.task_id) is not None

    assert agent.get_state(first_task.task_id).status.name == "COMPLETED"
    assert agent.get_state(second_task.task_id).status.name == "COMPLETED"

    assert agent.active_count == 0
