
"""Tests for integration event contracts."""

from uuid import uuid4

import pytest

from seven.core.events.event_bus import EventBus
from seven.core.integrations.event_publisher import IntegrationEventPublisher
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


@pytest.mark.parametrize(
    ("status", "expected_type"),
    [
        (IntegrationEventStatus.SUBMITTED, IntegrationTaskSubmitted),
        (IntegrationEventStatus.STARTED, IntegrationTaskStarted),
        (IntegrationEventStatus.COMPLETED, IntegrationTaskCompleted),
        (IntegrationEventStatus.FAILED, IntegrationTaskFailed),
        (IntegrationEventStatus.CANCELLED, IntegrationTaskCancelled),
    ],
)
def test_publisher_creates_correct_event_type(status, expected_type):
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    publisher = IntegrationEventPublisher(bus)
    integration_id = uuid4()

    publisher.publish(
        integration_id=integration_id,
        integration_type=IntegrationType.BACKGROUND,
        status=status,
    )

    assert len(received) == 1
    assert isinstance(received[0], expected_type)
    assert received[0].integration_id == integration_id
    assert received[0].status == status


def test_publisher_rejects_invalid_status():
    publisher = IntegrationEventPublisher(EventBus())

    with pytest.raises(TypeError):
        publisher.publish(
            integration_id=uuid4(),
            integration_type=IntegrationType.BACKGROUND,
            status="completed",
        )


def test_publisher_rejects_invalid_integration_id():
    publisher = IntegrationEventPublisher(EventBus())

    with pytest.raises(TypeError):
        publisher.publish(
            integration_id="invalid-id",
            integration_type=IntegrationType.BACKGROUND,
            status=IntegrationEventStatus.STARTED,
        )


def test_publisher_rejects_invalid_integration_type():
    publisher = IntegrationEventPublisher(EventBus())

    with pytest.raises(TypeError):
        publisher.publish(
            integration_id=uuid4(),
            integration_type="background",
            status=IntegrationEventStatus.STARTED,
        )


def test_event_details_are_copied():
    details = {"task_name": "Original"}
    event = IntegrationTaskSubmitted(
        integration_id=uuid4(),
        integration_type=IntegrationType.BACKGROUND,
        status=IntegrationEventStatus.SUBMITTED,
        details=details,
    )

    details["task_name"] = "Modified"

    assert event.details["task_name"] == "Original"
