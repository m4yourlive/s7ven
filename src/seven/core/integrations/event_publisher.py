
"""Publish integration lifecycle events to the core event bus."""

from typing import Any
from uuid import UUID

from seven.core.events.event_bus import EventBus
from seven.core.integrations.events import (
    IntegrationEvent,
    IntegrationEventStatus,
    IntegrationTaskCancelled,
    IntegrationTaskCompleted,
    IntegrationTaskFailed,
    IntegrationTaskStarted,
    IntegrationTaskSubmitted,
    IntegrationType,
)


_EVENT_TYPES = {
    IntegrationEventStatus.SUBMITTED: IntegrationTaskSubmitted,
    IntegrationEventStatus.STARTED: IntegrationTaskStarted,
    IntegrationEventStatus.COMPLETED: IntegrationTaskCompleted,
    IntegrationEventStatus.FAILED: IntegrationTaskFailed,
    IntegrationEventStatus.CANCELLED: IntegrationTaskCancelled,
}


class IntegrationEventPublisher:
    """Publish typed integration events through the application event bus."""

    def __init__(self, event_bus: EventBus) -> None:
        if not isinstance(event_bus, EventBus):
            raise TypeError("event_bus must be an EventBus.")

        self._event_bus = event_bus

    def publish(
        self,
        integration_id: UUID,
        integration_type: IntegrationType,
        status: IntegrationEventStatus,
        details: dict[str, Any] | None = None,
    ) -> int:
        if not isinstance(status, IntegrationEventStatus):
            raise TypeError("status must be an IntegrationEventStatus.")

        event_type = _EVENT_TYPES.get(status)
        if event_type is None:
            raise ValueError("Unsupported integration event status.")

        event: IntegrationEvent = event_type(
            integration_id=integration_id,
            integration_type=integration_type,
            status=status,
            details=details if details is not None else {},
        )

        return self._event_bus.publish(event)
