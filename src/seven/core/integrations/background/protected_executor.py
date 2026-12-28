
"""Protected background task execution through the agent security boundary."""

from datetime import datetime, timezone
from typing import Any

from seven.core.agents.safety import SafetyDecision
from seven.core.agents.tool_authorizer import (
    ToolAuthorizationDeniedError,
    ToolAuthorizer,
)
from seven.core.agents.tools.context import ToolExecutionContext
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.models import ToolCall
from seven.core.integrations.background.executor import BackgroundTaskEngine
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskResult,
    BackgroundTaskStatus,
)


class ProtectedBackgroundTaskEngine(BackgroundTaskEngine):
    """Execute background tasks only through authorized registered tools."""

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

        super().__init__(self._reject_unprotected_execution)

        self._tool_execution_engine = tool_execution_engine
        self._tool_authorizer = tool_authorizer

    @staticmethod
    def _reject_unprotected_execution(
        action: str,
        parameters: dict[str, Any],
    ) -> None:
        """Reject attempts to use the legacy callable execution path."""
        raise RuntimeError(
            "Direct background action handlers are not permitted."
        )

    @property
    def tool_execution_engine(self) -> ToolExecutionEngine:
        """Return the protected tool execution engine."""
        return self._tool_execution_engine

    @property
    def tool_authorizer(self) -> ToolAuthorizer:
        """Return the configured tool authorizer."""
        return self._tool_authorizer

    async def execute(
        self,
        task: BackgroundTask,
    ) -> BackgroundTaskResult:
        """Authorize and execute a background task."""
        if not isinstance(task, BackgroundTask):
            raise TypeError("task must be a BackgroundTask.")

        started_at = datetime.now(timezone.utc)

        try:
            call = ToolCall(
                tool_name=task.action,
                arguments=task.parameters,
            )

            context = ToolExecutionContext(
                task_id=task.task_id,
                metadata={
                    "execution_source": "background",
                    "background_task_name": task.name,
                },
            )

            definition = (
                self._tool_execution_engine.registry.get_definition(
                    call.tool_name
                )
            )

            authorization = self._tool_authorizer.authorize(
                definition,
                context,
            )

            if authorization.decision is not SafetyDecision.ALLOW:
                raise PermissionError(
                    "Background execution requires explicit user "
                    "confirmation. The task was not executed."
                )

            result = await self._tool_execution_engine.execute(
                call,
                context,
            )

            finished_at = datetime.now(timezone.utc)

            if not result.success:
                return BackgroundTaskResult(
                    task_id=task.task_id,
                    status=BackgroundTaskStatus.FAILED,
                    error=result.error or "Tool execution failed.",
                    started_at=started_at,
                    finished_at=finished_at,
                )

            return BackgroundTaskResult(
                task_id=task.task_id,
                status=BackgroundTaskStatus.COMPLETED,
                output=result.output,
                started_at=started_at,
                finished_at=finished_at,
            )

        except ToolAuthorizationDeniedError as exc:
            error = str(exc)

        except Exception as exc:
            error = str(exc)

        return BackgroundTaskResult(
            task_id=task.task_id,
            status=BackgroundTaskStatus.FAILED,
            error=error or "Background task execution was blocked.",
            started_at=started_at,
            finished_at=datetime.now(timezone.utc),
        )
