
"""Tests for workflow lifecycle event publishing."""

import asyncio

import pytest

from seven.core.events.event_bus import EventBus
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEvent,
    IntegrationEventStatus,
    IntegrationType,
)
from seven.core.integrations.workflows.event_engine import (
    EventPublishingWorkflowEngine,
)
from seven.core.integrations.workflows.models import (
    Workflow,
    WorkflowStatus,
    WorkflowStep,
)
from seven.core.integrations.workflows.validation import (
    DefaultWorkflowValidator,
)


class SuccessfulActionHandler:
    async def execute(self, action, parameters):
        return "completed"


class FailingActionHandler:
    async def execute(self, action, parameters):
        raise RuntimeError("Workflow action failed")


class SlowActionHandler:
    async def execute(self, action, parameters):
        await asyncio.sleep(10)


def create_workflow(name="Test workflow"):
    return Workflow(
        name=name,
        steps=(
            WorkflowStep(
                name="Test step",
                action="test",
                parameters={},
            ),
        ),
    )


def create_engine(bus, handler):
    return EventPublishingWorkflowEngine(
        action_handler=handler,
        validator=DefaultWorkflowValidator(),
        event_publisher=IntegrationEventPublisher(bus),
    )


@pytest.mark.asyncio
async def test_publishes_started_and_completed_events():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    engine = create_engine(bus, SuccessfulActionHandler())
    workflow = create_workflow()

    result = await engine.execute(workflow)

    assert result.status == WorkflowStatus.COMPLETED
    assert [event.status for event in received] == [
        IntegrationEventStatus.STARTED,
        IntegrationEventStatus.COMPLETED,
    ]
    assert all(
        event.integration_id == workflow.workflow_id
        for event in received
    )
    assert all(
        event.integration_type == IntegrationType.WORKFLOW
        for event in received
    )


@pytest.mark.asyncio
async def test_publishes_failed_event():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    engine = create_engine(bus, FailingActionHandler())
    workflow = create_workflow("Failing workflow")

    result = await engine.execute(workflow)

    assert result.status == WorkflowStatus.FAILED
    assert [event.status for event in received] == [
        IntegrationEventStatus.STARTED,
        IntegrationEventStatus.FAILED,
    ]
    assert received[-1].details["error"] is not None


@pytest.mark.asyncio
async def test_publishes_cancelled_event():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    engine = create_engine(bus, SlowActionHandler())
    workflow = create_workflow("Cancelled workflow")

    cancellation = asyncio.Event()
    cancellation.set()

    result = await engine.execute(
        workflow,
        cancellation_event=cancellation,
    )

    assert result.status == WorkflowStatus.CANCELLED
    assert [event.status for event in received] == [
        IntegrationEventStatus.STARTED,
        IntegrationEventStatus.CANCELLED,
    ]
