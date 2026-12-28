
"""Background task tools for controlled agent integration."""

from typing import Any
from uuid import UUID

from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import ToolCall, ToolDefinition, ToolResult
from seven.core.integrations.background.cancellation import (
    BackgroundTaskCancellationManager,
)
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskStatus,
)
from seven.core.integrations.background.progress import (
    BackgroundTaskProgressTracker,
)
from seven.core.integrations.background.worker import BackgroundWorkerPool
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEventStatus,
    IntegrationType,
)


class BackgroundTaskTool(Tool):
    """Provide shared behavior for background task tools."""

    def __init__(
        self,
        worker_pool: BackgroundWorkerPool,
        progress_tracker: BackgroundTaskProgressTracker,
    ) -> None:
        if not isinstance(worker_pool, BackgroundWorkerPool):
            raise TypeError("worker_pool must be a BackgroundWorkerPool.")
        if not isinstance(progress_tracker, BackgroundTaskProgressTracker):
            raise TypeError(
                "progress_tracker must be a BackgroundTaskProgressTracker."
            )

        self._worker_pool = worker_pool
        self._progress_tracker = progress_tracker

    @staticmethod
    def _result(call: ToolCall, output: Any) -> ToolResult:
        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output=output,
        )

    @staticmethod
    def _serialize_progress(progress: Any) -> dict[str, Any] | None:
        if progress is None:
            return None

        return {
            "task_id": str(progress.task_id),
            "status": progress.status.value,
            "percentage": progress.percentage,
            "message": progress.message,
            "updated_at": (
                progress.updated_at.isoformat()
                if progress.updated_at is not None
                else None
            ),
        }


class SubmitBackgroundTaskTool(BackgroundTaskTool):
    """Submit a new task to the background worker queue."""

    def __init__(
        self,
        worker_pool: BackgroundWorkerPool,
        progress_tracker: BackgroundTaskProgressTracker,
        event_publisher: IntegrationEventPublisher | None = None,
    ) -> None:
        super().__init__(worker_pool, progress_tracker)

        if event_publisher is not None and not isinstance(
            event_publisher,
            IntegrationEventPublisher,
        ):
            raise TypeError(
                "event_publisher must be an IntegrationEventPublisher."
            )

        self._event_publisher = event_publisher

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="submit_background_task",
            description="Submit a task for background execution.",
            requires_confirmation=True,
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "action": {"type": "string"},
                    "parameters": {"type": "object"},
                    "priority": {"type": "integer"},
                },
                "required": ["name", "action"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        arguments = dict(call.arguments)

        task = BackgroundTask(
            name=arguments["name"],
            action=arguments["action"],
            parameters=arguments.get("parameters", {}),
            priority=arguments.get("priority", 0),
        )

        await self._progress_tracker.register(
            task.task_id,
            BackgroundTaskStatus.PENDING,
        )

        try:
            task_id = await self._worker_pool.submit(task)
        except BaseException:
            await self._progress_tracker.remove(task.task_id)
            raise

        if self._event_publisher is not None:
            self._event_publisher.publish(
                integration_id=task_id,
                integration_type=IntegrationType.BACKGROUND,
                status=IntegrationEventStatus.SUBMITTED,
                details={
                    "task_name": task.name,
                    "action": task.action,
                    "priority": task.priority,
                },
            )

        return self._result(
            call,
            {
                "task_id": str(task_id),
                "status": BackgroundTaskStatus.PENDING.value,
            },
        )


class GetBackgroundTaskStatusTool(BackgroundTaskTool):
    """Retrieve the tracked status and progress of a task."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="get_background_task_status",
            description="Get the current status and progress of a background task.",
            parameters={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "format": "uuid"},
                },
                "required": ["task_id"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        try:
            task_id = UUID(str(call.arguments["task_id"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A valid task_id is required.") from exc

        progress = await self._progress_tracker.get(task_id)
        return self._result(call, self._serialize_progress(progress))


class CancelBackgroundTaskTool(BackgroundTaskTool):
    """Cancel a queued or running background task."""

    def __init__(
        self,
        worker_pool: BackgroundWorkerPool,
        progress_tracker: BackgroundTaskProgressTracker,
        cancellation_manager: BackgroundTaskCancellationManager | None = None,
    ) -> None:
        super().__init__(worker_pool, progress_tracker)

        if cancellation_manager is not None and not isinstance(
            cancellation_manager,
            BackgroundTaskCancellationManager,
        ):
            raise TypeError(
                "cancellation_manager must be a BackgroundTaskCancellationManager."
            )

        self._cancellation_manager = cancellation_manager or (
            BackgroundTaskCancellationManager(
                worker_pool,
                progress_tracker,
            )
        )

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="cancel_background_task",
            description="Cancel a queued or running background task.",
            requires_confirmation=True,
            parameters={
                "type": "object",
                "properties": {
                    "task_id": {"type": "string", "format": "uuid"},
                },
                "required": ["task_id"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        try:
            task_id = UUID(str(call.arguments["task_id"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A valid task_id is required.") from exc

        cancelled = await self._cancellation_manager.cancel(task_id)

        return self._result(
            call,
            {
                "task_id": str(task_id),
                "cancelled": cancelled,
            },
        )


class WaitForBackgroundTasksTool(BackgroundTaskTool):
    """Wait until all queued and active tasks have finished."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="wait_for_background_tasks",
            description="Wait until the background task queue becomes idle.",
            requires_confirmation=False,
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        await self._worker_pool.wait_until_idle()

        return self._result(
            call,
            {
                "idle": True,
                "active_tasks": self._worker_pool.active_task_count,
            },
        )
