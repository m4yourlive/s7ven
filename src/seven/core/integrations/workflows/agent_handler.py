
"""Bridge workflow actions to safety-controlled agent integration tools."""

from typing import Any, Mapping
from uuid import UUID

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.models import AgentStep, AgentTask
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.models import ToolCall
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.agent_bridge import IntegrationToolExecutor


class WorkflowAgentActionHandler:
    """Execute workflow actions through the protected agent tool system."""

    def __init__(
        self,
        tool_engine: Any,
        tool_registry: ToolRegistry,
        tool_authorizer: ToolAuthorizer,
        confirmation_manager: ConfirmationManager,
        confirmation_timeout_seconds: float = 60.0,
    ) -> None:
        if not isinstance(tool_registry, ToolRegistry):
            raise TypeError("tool_registry must be a ToolRegistry instance.")

        if not isinstance(tool_authorizer, ToolAuthorizer):
            raise TypeError(
                "tool_authorizer must be a ToolAuthorizer instance."
            )

        if not isinstance(confirmation_manager, ConfirmationManager):
            raise TypeError(
                "confirmation_manager must be a ConfirmationManager instance."
            )

        self._executor = IntegrationToolExecutor(
            tool_engine=tool_engine,
            call_builder=self._build_call,
            tool_registry=tool_registry,
            tool_authorizer=tool_authorizer,
            confirmation_manager=confirmation_manager,
            confirmation_timeout_seconds=confirmation_timeout_seconds,
        )

    @staticmethod
    def _build_call(
        task: AgentTask,
        step: AgentStep,
        context: Mapping[UUID, str],
    ) -> ToolCall:
        """Build a tool call from workflow action data."""
        metadata = task.metadata

        action = metadata.get("workflow_action")
        parameters = metadata.get("workflow_parameters")

        if not isinstance(action, str) or not action.strip():
            raise ValueError("Workflow action must be a non-empty string.")

        if not isinstance(parameters, dict):
            raise TypeError("Workflow parameters must be a dictionary.")

        return ToolCall(
            tool_name=action,
            arguments=parameters,
        )

    async def execute(
        self,
        action: str,
        parameters: dict[str, Any],
    ) -> str:
        """Execute one workflow action with safety enforcement."""
        if not isinstance(action, str) or not action.strip():
            raise ValueError("Action must be a non-empty string.")

        if not isinstance(parameters, dict):
            raise TypeError("Parameters must be a dictionary.")

        task = AgentTask(
            goal=f"Execute workflow action: {action}",
            metadata={
                "workflow_action": action,
                "workflow_parameters": dict(parameters),
            },
        )

        step = AgentStep(
            instruction=action,
            position=0,
        )

        return await self._executor.execute(
            task=task,
            step=step,
            context={},
        )
