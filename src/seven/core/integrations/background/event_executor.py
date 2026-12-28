
"""Background task executor with integration lifecycle event publishing."""

import asyncio

from seven.core.integrations.background.executor import BackgroundTaskEngine
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskResult,
    BackgroundTaskStatus,
)
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEventStatus,
    IntegrationType,
)


class EventPublishingBackgroundTaskEngine(BackgroundTaskEngine):
    """Publish lifecycle events around background task execution."""

    def __init__(
        self,
        action_handler,
        event_publisher: IntegrationEventPublisher,
    ) -> None:
        super().__init__(action_handler)

        if not isinstance(event_publisher, IntegrationEventPublisher):
            raise TypeError(
                "event_publisher must be an IntegrationEventPublisher."
            )

        self._event_publisher = event_publisher

    async def execute(self, task: BackgroundTask) -> BackgroundTaskResult:
        self._event_publisher.publish(
            integration_id=task.task_id,
            integration_type=IntegrationType.BACKGROUND,
            status=IntegrationEventStatus.STARTED,
            details={
                "task_name": task.name,
                "action": task.action,
            },
        )

        try:
            result = await super().execute(task)
        except asyncio.CancelledError:
            self._event_publisher.publish(
                integration_id=task.task_id,
                integration_type=IntegrationType.BACKGROUND,
                status=IntegrationEventStatus.CANCELLED,
                details={"task_name": task.name},
            )
            raise

        if result.status == BackgroundTaskStatus.COMPLETED:
            status = IntegrationEventStatus.COMPLETED
        elif result.status == BackgroundTaskStatus.CANCELLED:
            status = IntegrationEventStatus.CANCELLED
        else:
            status = IntegrationEventStatus.FAILED

        self._event_publisher.publish(
            integration_id=task.task_id,
            integration_type=IntegrationType.BACKGROUND,
            status=status,
            details={
                "task_name": task.name,
                "action": task.action,
                "error": result.error,
            },
        )

        return result
