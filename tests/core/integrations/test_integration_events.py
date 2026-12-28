from uuid import uuid4

import pytest

from seven.core.events.event_bus import EventBus
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEvent,
    IntegrationEventStatus,
    IntegrationTaskCompleted,
    IntegrationTaskFailed,
    IntegrationTaskStarted,
    IntegrationTaskSubmitted,
    IntegrationType,
)

def create_publisher():
    bus = EventBus()
    publisher = IntegrationEventPublisher(bus)
    return bus, publisher

def test_publisher_dispatches_submitted_event():
    bus, publisher = create_publisher()
    received = []

    bus.subscribe(IntegrationTaskSubmitted, received.append)

    task_id = uuid4()
    count = publisher.publish(
        task_id,
        IntegrationType.BACKGROUND,
        IntegrationEventStatus.SUBMITTED,
        {"name": "Generate report"},
    )

    assert count == 1
    assert len(received) == 1
    assert received[0].integration_id == task_id
    assert received[0].integration_type is IntegrationType.BACKGROUND
    assert received[0].details["name"] == "Generate report"

def test_base_event_subscription_receives_specific_events():
    bus, publisher = create_publisher()
    received = []

    bus.subscribe(IntegrationEvent, received.append)

    publisher.publish(
        uuid4(),
        IntegrationType.WORKFLOW,
        IntegrationEventStatus.STARTED,
    )

    assert len(received) == 1
    assert isinstance(received[0], IntegrationTaskStarted)

@pytest.mark.parametrize(
    ("status", "expected_type"),
    [
        (IntegrationEventStatus.SUBMITTED, IntegrationTaskSubmitted),
        (IntegrationEventStatus.STARTED, IntegrationTaskStarted),
        (IntegrationEventStatus.COMPLETED, IntegrationTaskCompleted),
        (IntegrationEventStatus.FAILED, IntegrationTaskFailed),
    ],
)
def test_publisher_maps_status_to_event_type(status, expected_type):
    bus, publisher = create_publisher()
    received = []

    bus.subscribe(IntegrationEvent, received.append)

    publisher.publish(
        uuid4(),
        IntegrationType.SCHEDULER,
        status,
    )

    assert len(received) == 1
    assert isinstance(received[0], expected_type)

def test_publisher_returns_zero_without_subscribers():
    _, publisher = create_publisher()

    count = publisher.publish(
        uuid4(),
        IntegrationType.BACKGROUND,
        IntegrationEventStatus.COMPLETED,
    )

    assert count == 0

def test_event_rejects_invalid_integration_id():
    with pytest.raises(TypeError):
        IntegrationEvent(
            integration_id="invalid",
            integration_type=IntegrationType.WORKFLOW,
            status=IntegrationEventStatus.STARTED,
        )

def test_event_copies_details_mapping():
    details = {"name": "Task"}

    from seven.core.integrations.events import IntegrationEvent

    event = IntegrationEvent(
        integration_id=uuid4(),
        integration_type=IntegrationType.BACKGROUND,
        status=IntegrationEventStatus.SUBMITTED,
        details=details,
    )

    details["name"] = "Changed"

    assert event.details["name"] == "Task" 