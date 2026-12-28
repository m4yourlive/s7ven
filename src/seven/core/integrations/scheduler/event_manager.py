
"""Scheduler manager with integration lifecycle event publishing."""

import asyncio
from datetime import datetime
from uuid import UUID

from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEventStatus,
    IntegrationType,
)
from seven.core.integrations.scheduler.manager import SchedulerManager
from seven.core.integrations.scheduler.models import (
    ScheduledExecution,
    ScheduledTask,
)


class EventPublishingSchedulerManager(SchedulerManager):
    """Publish lifecycle events for scheduled task execution."""

    def __init__(
        self,
        engine,
        store,
        event_publisher: IntegrationEventPublisher,
    ) -> None:
        super().__init__(engine=engine, store=store)

        if not isinstance(event_publisher, IntegrationEventPublisher):
            raise TypeError(
                "event_publisher must be an IntegrationEventPublisher."
            )

        self._event_publisher = event_publisher

    async def register(self, task: ScheduledTask) -> UUID:
        schedule_id = await super().register(task)

        self._event_publisher.publish(
            integration_id=schedule_id,
            integration_type=IntegrationType.SCHEDULER,
            status=IntegrationEventStatus.SUBMITTED,
            details={
                "task_name": task.name,
                "action": task.action,
            },
        )

        return schedule_id

    async def execute(
        self,
        schedule_id: UUID,
        scheduled_for: datetime | None = None,
    ) -> ScheduledExecution:
        self._event_publisher.publish(
            integration_id=schedule_id,
            integration_type=IntegrationType.SCHEDULER,
            status=IntegrationEventStatus.STARTED,
            details={"schedule_id": str(schedule_id)},
        )

        try:
            result = await super().execute(
                schedule_id,
                scheduled_for=scheduled_for,
            )
        except asyncio.CancelledError:
            self._publish_terminal(
                schedule_id,
                IntegrationEventStatus.CANCELLED,
            )
            raise
        except Exception as exc:
            self._publish_terminal(
                schedule_id,
                IntegrationEventStatus.FAILED,
                error=str(exc),
            )
            raise

        if result.status.value == "completed":
            status = IntegrationEventStatus.COMPLETED
        elif result.status.value == "cancelled":
            status = IntegrationEventStatus.CANCELLED
        else:
            status = IntegrationEventStatus.FAILED

        self._publish_terminal(
            schedule_id,
            status,
            execution_id=str(result.execution_id),
            error=result.error,
        )

        return result

    def _publish_terminal(
        self,
        schedule_id: UUID,
        status: IntegrationEventStatus,
        **details,
    ) -> None:
        self._event_publisher.publish(
            integration_id=schedule_id,
            integration_type=IntegrationType.SCHEDULER,
            status=status,
            details={
                "schedule_id": str(schedule_id),
                **details,
            },
        )
