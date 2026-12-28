
"""Bridge autonomous agent execution to system integration tools."""

import json
import math
from typing import Callable, Mapping, Protocol
from uuid import UUID

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.interfaces.executor import Executor
from seven.core.agents.models import AgentStep, AgentTask
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import (
    ToolAuthorizationDeniedError,
    ToolAuthorizer,
)
from seven.core.agents.tools.context import ToolExecutionContext
from seven.core.agents.tools.models import ToolCall, ToolResult
from seven.core.agents.tools.registry import ToolRegistry


ToolCallBuilder = Callable[
    [AgentTask, AgentStep, Mapping[UUID, str]],
    ToolCall,
]


class ToolEngine(Protocol):
    """Define the execution engine contract."""

    async def execute(
        self,
        call: ToolCall,
        context: ToolExecutionContext | None = None,
    ) -> ToolResult:
        """Execute a registered tool call."""


class IntegrationToolExecutor(Executor):
    """Execute integration tools with centralized authorization."""

    def __init__(
        self,
        tool_engine: ToolEngine,
        call_builder: ToolCallBuilder,
        tool_registry: ToolRegistry,
        safety_policy: SafetyPolicyEngine | None = None,
        confirmation_manager: ConfirmationManager | None = None,
        confirmation_timeout_seconds: float = 60.0,
        *,
        tool_authorizer: ToolAuthorizer | None = None,
    ) -> None:
        if not callable(getattr(tool_engine, "execute", None)):
            raise TypeError("tool_engine must provide an execute method.")

        if not callable(call_builder):
            raise TypeError("call_builder must be callable.")

        if not isinstance(tool_registry, ToolRegistry):
            raise TypeError("tool_registry must be a ToolRegistry instance.")

        if safety_policy is not None and not isinstance(
            safety_policy,
            SafetyPolicyEngine,
        ):
            raise TypeError(
                "safety_policy must be a SafetyPolicyEngine instance or None."
            )

        if tool_authorizer is not None and not isinstance(
            tool_authorizer,
            ToolAuthorizer,
        ):
            raise TypeError(
                "tool_authorizer must be a ToolAuthorizer instance or None."
            )

        if safety_policy is not None and tool_authorizer is not None:
            raise ValueError(
                "Provide either safety_policy or tool_authorizer, not both."
            )

        if tool_authorizer is None:
            if safety_policy is None:
                raise ValueError(
                    "A safety_policy or tool_authorizer must be provided."
                )

            tool_authorizer = ToolAuthorizer(safety_policy)

        if not isinstance(confirmation_manager, ConfirmationManager):
            raise TypeError(
                "confirmation_manager must be a ConfirmationManager instance."
            )

        if (
            not isinstance(confirmation_timeout_seconds, (int, float))
            or isinstance(confirmation_timeout_seconds, bool)
        ):
            raise TypeError("confirmation_timeout_seconds must be a number.")

        try:
            timeout = float(confirmation_timeout_seconds)
        except (OverflowError, ValueError):
            raise ValueError(
                "confirmation_timeout_seconds must be finite and greater "
                "than zero."
            ) from None

        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError(
                "confirmation_timeout_seconds must be finite and greater "
                "than zero."
            )

        self._tool_engine = tool_engine
        self._call_builder = call_builder
        self._tool_registry = tool_registry
        self._tool_authorizer = tool_authorizer
        self._confirmation_manager = confirmation_manager
        self._confirmation_timeout_seconds = timeout

    @property
    def tool_authorizer(self) -> ToolAuthorizer:
        """Return the configured tool authorizer."""
        return self._tool_authorizer

    async def execute(
        self,
        task: AgentTask,
        step: AgentStep,
        context: Mapping[UUID, str],
    ) -> str:
        """Execute an agent step through the protected tool system."""
        if not isinstance(task, AgentTask):
            raise TypeError("task must be an AgentTask instance.")

        if not isinstance(step, AgentStep):
            raise TypeError("step must be an AgentStep instance.")

        if not isinstance(context, Mapping):
            raise TypeError("context must be a mapping.")

        call = self._call_builder(task, step, context)

        if not isinstance(call, ToolCall):
            raise TypeError("call_builder must return a ToolCall instance.")

        execution_context = ToolExecutionContext(
            task_id=task.task_id,
            metadata={
                "agent_step_id": str(step.step_id),
                "agent_step_position": step.position,
                "agent_goal": task.goal,
            },
        )

        definition = self._tool_registry.get_definition(call.tool_name)

        try:
            policy_result = self._tool_authorizer.authorize(
                definition,
                execution_context,
            )
        except ToolAuthorizationDeniedError as exc:
            raise PermissionError(exc.result.reason) from exc

        if policy_result.decision.value == "require_approval":
            await self._request_approval(
                call,
                task.task_id,
                policy_result.reason,
            )

        result = await self._tool_engine.execute(
            call,
            context=execution_context,
        )

        if not isinstance(result, ToolResult):
            raise TypeError("Tool engine must return a ToolResult instance.")

        if result.call_id != call.call_id:
            raise RuntimeError("Tool result call_id does not match the request.")

        if result.tool_name != call.tool_name:
            raise RuntimeError(
                "Tool result tool_name does not match the request."
            )

        if not result.success:
            raise RuntimeError(
                result.error or "Integration tool execution failed."
            )

        if isinstance(result.output, str):
            return result.output

        try:
            return json.dumps(result.output, ensure_ascii=False)
        except (TypeError, ValueError):
            return str(result.output)

    async def _request_approval(
        self,
        call: ToolCall,
        task_id: UUID,
        reason: str,
    ) -> None:
        """Wait for explicit approval and consume it exactly once."""
        request = self._confirmation_manager.create_request(
            call=call,
            task_id=task_id,
            timeout_seconds=self._confirmation_timeout_seconds,
        )

        decision = await self._confirmation_manager.wait_for_decision(
            request.request_id
        )

        if not decision.approved:
            raise PermissionError(decision.reason or reason)

        if not self._confirmation_manager.consume_approval(
            request.request_id,
            call,
        ):
            raise PermissionError(
                "Tool execution approval could not be verified or consumed."
            )
