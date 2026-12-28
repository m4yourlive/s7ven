
"""Protected execution adapter for scheduled integration tasks."""

from typing import Any

from seven.core.agents.safety import SafetyDecision
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.context import ToolExecutionContext
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.models import ToolCall, ToolResult


class ProtectedScheduledTaskExecutor:
    """Execute scheduled actions through the protected tool boundary."""

    def __init__(
        self,
        tool_execution_engine: ToolExecutionEngine,
        tool_authorizer: ToolAuthorizer,
    ) -> None:
        if not isinstance(tool_execution_engine, ToolExecutionEngine):
            raise TypeError(
                "tool_execution_engine must be a ToolExecutionEngine."
            )

        if not isinstance(tool_authorizer, ToolAuthorizer):
            raise TypeError(
                "tool_authorizer must be a ToolAuthorizer."
            )

        self._tool_execution_engine = tool_execution_engine
        self._tool_authorizer = tool_authorizer

    @property
    def tool_execution_engine(self) -> ToolExecutionEngine:
        """Return the shared tool execution engine."""
        return self._tool_execution_engine

    @property
    def tool_authorizer(self) -> ToolAuthorizer:
        """Return the shared tool authorizer."""
        return self._tool_authorizer

    async def execute(
        self,
        action: str,
        parameters: dict[str, Any],
    ) -> Any:
        """Authorize and execute one scheduled action."""

        if not isinstance(action, str) or not action.strip():
            raise ValueError("Scheduled action cannot be empty.")

        if not isinstance(parameters, dict):
            raise TypeError("Scheduled parameters must be a dictionary.")

        call = ToolCall(
            tool_name=action,
            arguments=parameters,
        )

        context = ToolExecutionContext(
            metadata={
                "execution_source": "scheduled_task",
                "scheduled_action": action,
            },
        )

        definition = (
            self._tool_execution_engine.registry.get_definition(action)
        )

        authorization = self._tool_authorizer.authorize(
            definition,
            context,
        )

        if authorization.decision is SafetyDecision.REQUIRE_APPROVAL:
            raise PermissionError(
                "Scheduled execution requires user approval and cannot "
                "proceed without an interactive approval flow."
            )

        if authorization.decision is not SafetyDecision.ALLOW:
            raise PermissionError(
                "Scheduled execution was not explicitly authorized."
            )

        result = await self._tool_execution_engine.execute(
            call,
            context=context,
        )

        if not isinstance(result, ToolResult):
            raise TypeError(
                "Tool execution engine must return a ToolResult."
            )

        if result.call_id != call.call_id:
            raise RuntimeError(
                "Tool result call_id does not match the scheduled call."
            )

        if result.tool_name != action:
            raise RuntimeError(
                "Tool result name does not match the scheduled action."
            )

        if not result.success:
            raise RuntimeError(
                result.error or "Scheduled tool execution failed."
            )

        return result.output
