"""Domain events for system integration lifecycle."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import UUID

from seven.core.events.event import Event


class IntegrationType(str, Enum):
    """Supported integration categories."""

    WORKFLOW = "workflow"
    SCHEDULER = "scheduler"
    BACKGROUND = "background"


class IntegrationEventStatus(str, Enum):
    """Lifecycle states reported by integration events."""

    SUBMITTED = "submitted"
    STARTED = "started"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationEvent(Event):
    """Represent a lifecycle event from an integration component."""

    integration_id: UUID
    integration_type: IntegrationType
    status: IntegrationEventStatus
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.integration_id, UUID):
            raise TypeError("integration_id must be a UUID.")

        if not isinstance(self.integration_type, IntegrationType):
            raise TypeError("integration_type must be an IntegrationType.")

        if not isinstance(self.status, IntegrationEventStatus):
            raise TypeError("status must be an IntegrationEventStatus.")

        if not isinstance(self.details, dict):
            raise TypeError("details must be a dictionary.")

        object.__setattr__(self, "details", dict(self.details))


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationTaskSubmitted(IntegrationEvent):
    """Indicate that an integration task was submitted."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationTaskStarted(IntegrationEvent):
    """Indicate that an integration task started."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationTaskCompleted(IntegrationEvent):
    """Indicate that an integration task completed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationTaskFailed(IntegrationEvent):
    """Indicate that an integration task failed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationTaskCancelled(IntegrationEvent):
    """Indicate that an integration task was cancelled."""