
import asyncio

import pytest

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.workflows.agent_handler import (
    WorkflowAgentActionHandler,
)
from seven.core.integrations.workflows.engine import WorkflowEngine
from seven.core.integrations.workflows.models import (
    Workflow,
    WorkflowStatus,
    WorkflowStep,
)
from seven.core.integrations.workflows.policy import WorkflowExecutionPolicy


class FakeTool(Tool):
    def __init__(self):
        self._definition = ToolDefinition(
            name="read_text_file",
            description="Read a text file",
            parameters={},
        )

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
            output="File content",
        )


class FakeValidator:
    def validate(self, workflow):
        return None


def create_workflow(action="read_text_file"):
    return Workflow(
        name="Test Workflow",
        steps=(
            WorkflowStep(
                name="Read file",
                action=action,
                parameters={"path": "example.txt"},
            ),
        ),
    )


def create_integration(
    permission=PermissionLevel.ALLOWED,
    allowed_actions={"read_text_file"},
):
    registry = ToolRegistry()
    registry.register(FakeTool())

    tool_engine = FakeToolEngine()
    confirmation_manager = ConfirmationManager()

    safety_policy = SafetyPolicyEngine(
        permissions=ToolPermissionSet(
            permissions=(
                ToolPermission(
                    tool_name="read_text_file",
                    level=permission,
                ),
            )
        )
    )
    tool_authorizer = ToolAuthorizer(safety_policy)

    action_handler = WorkflowAgentActionHandler(
        tool_engine=tool_engine,
        tool_registry=registry,
        tool_authorizer=tool_authorizer,
        confirmation_manager=confirmation_manager,
    )

    workflow_engine = WorkflowEngine(
        action_handler=action_handler,
        validator=FakeValidator(),
        policy=WorkflowExecutionPolicy(
            allowed_actions=allowed_actions,
        ),
    )

    return workflow_engine, tool_engine, confirmation_manager


@pytest.mark.asyncio
async def test_workflow_executes_through_agent_tool_engine():
    engine, tool_engine, _ = create_integration()

    result = await engine.execute(create_workflow())

    assert result.status is WorkflowStatus.COMPLETED
    assert len(tool_engine.calls) == 1
    assert tool_engine.calls[0][0].tool_name == "read_text_file"


@pytest.mark.asyncio
async def test_workflow_respects_safety_denial():
    engine, tool_engine, _ = create_integration(
        permission=PermissionLevel.DENIED,
    )

    result = await engine.execute(create_workflow())

    assert result.status is WorkflowStatus.FAILED
    assert tool_engine.calls == []


@pytest.mark.asyncio
async def test_workflow_requires_user_approval():
    engine, tool_engine, manager = create_integration(
        permission=PermissionLevel.REQUIRES_APPROVAL,
    )

    execution = asyncio.create_task(
        engine.execute(create_workflow())
    )

    for _ in range(100):
        requests = manager.list_pending()

        if requests:
            break

        await asyncio.sleep(0.01)

    assert manager.pending_count == 1
    assert tool_engine.calls == []

    request = manager.list_pending()[0]

    manager.resolve(
        request.request_id,
        approved=True,
    )

    result = await execution

    assert result.status is WorkflowStatus.COMPLETED
    assert len(tool_engine.calls) == 1


@pytest.mark.asyncio
async def test_workflow_respects_action_allowlist():
    engine, tool_engine, _ = create_integration(
        allowed_actions=frozenset({"other_action"}),
    )

    result = await engine.execute(create_workflow())

    assert result.status is WorkflowStatus.FAILED
    assert tool_engine.calls == []


@pytest.mark.asyncio
async def test_workflow_rejection_prevents_tool_execution():
    engine, tool_engine, manager = create_integration(
        permission=PermissionLevel.REQUIRES_APPROVAL,
    )

    execution = asyncio.create_task(
        engine.execute(create_workflow())
    )

    for _ in range(100):
        requests = manager.list_pending()

        if requests:
            break

        await asyncio.sleep(0.01)

    request = manager.list_pending()[0]

    manager.resolve(
        request.request_id,
        approved=False,
        reason="Workflow action rejected.",
    )

    result = await execution

    assert result.status is WorkflowStatus.FAILED
    assert tool_engine.calls == []
