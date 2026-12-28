
"""Centralized authorization boundary for autonomous agent tools."""

from seven.core.agents.exceptions import AgentExecutionError
from seven.core.agents.safety import (
    SafetyDecision,
    SafetyPolicyResult,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tools.context import ToolExecutionContext
from seven.core.agents.tools.models import ToolDefinition


class ToolAuthorizationError(AgentExecutionError):
    """Base exception for tool authorization failures."""

    def __init__(self, result: SafetyPolicyResult) -> None:
        if not isinstance(result, SafetyPolicyResult):
            raise TypeError("result must be a SafetyPolicyResult instance.")

        self.result = result
        super().__init__(
            f"Authorization failed for tool '{result.tool_name}': "
            f"{result.reason}"
        )


class ToolAuthorizationDeniedError(ToolAuthorizationError):
    """Raised when a tool execution request is denied by policy."""


class ToolAuthorizer:
    """Authorize tool execution requests through the safety policy engine."""

    def __init__(self, policy_engine: SafetyPolicyEngine) -> None:
        if not isinstance(policy_engine, SafetyPolicyEngine):
            raise TypeError(
                "policy_engine must be a SafetyPolicyEngine instance."
            )

        self._policy_engine = policy_engine

    @property
    def policy_engine(self) -> SafetyPolicyEngine:
        """Return the configured safety policy engine."""
        return self._policy_engine

    def authorize(
        self,
        definition: ToolDefinition,
        context: ToolExecutionContext | None = None,
    ) -> SafetyPolicyResult:
        """Evaluate authorization and raise when execution is denied."""
        if not isinstance(definition, ToolDefinition):
            raise TypeError("definition must be a ToolDefinition instance.")

        if context is not None and not isinstance(
            context,
            ToolExecutionContext,
        ):
            raise TypeError(
                "context must be a ToolExecutionContext instance or None."
            )

        result = self._policy_engine.evaluate(definition, context)

        if result.decision is SafetyDecision.DENY:
            raise ToolAuthorizationDeniedError(result)

        return result
