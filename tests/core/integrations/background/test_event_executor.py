
"""Tests for event-publishing background task execution."""

from uuid import uuid4

import pytest

from seven.core.events.event_bus import EventBus
from seven.core.integrations.background.event_executor import (
    EventPublishingBackgroundTaskEngine,
)
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskStatus,
)
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEventStatus,
    IntegrationType,
)

@pytest.mark.asyncio
async def test_publishes_started_and_completed_events():
    bus = EventBus()
    received = []
    bus.subscribe(
        __import__(
            "seven.core.integrations.events",
            fromlist=["IntegrationEvent"],
        ).IntegrationEvent,
        received.append,
    )

    async def handler(action, parameters):
        return "completed"

    engine = EventPublishingBackgroundTaskEngine(
        handler,
        IntegrationEventPublisher(bus),
    )
    task = BackgroundTask(name="Test task", action="test")

    result = await engine.execute(task)

    assert result.status == BackgroundTaskStatus.COMPLETED
    assert [event.status for event in received] == [
        IntegrationEventStatus.STARTED,
        IntegrationEventStatus.COMPLETED,
    ]
    assert all(
        event.integration_id == task.task_id for event in received
    )
    assert all(
        event.integration_type == IntegrationType.BACKGROUND
        for event in received
    )

@pytest.mark.asyncio
async def test_publishes_failed_event():
    bus = EventBus()
    received = []

    from seven.core.integrations.events import IntegrationEvent

    bus.subscribe(IntegrationEvent, received.append)

    async def handler(action, parameters):
        raise RuntimeError("Execution failed")

    engine = EventPublishingBackgroundTaskEngine(
        handler,
        IntegrationEventPublisher(bus),
    )

    result = await engine.execute(
        BackgroundTask(name="Failing task", action="fail")
    )

    assert result.status == BackgroundTaskStatus.FAILED
    assert received[-1].status == IntegrationEventStatus.FAILED
    assert received[-1].details["error"] == "Execution failed"

@pytest.mark.asyncio
async def test_publishes_cancelled_event():
    bus = EventBus()
    received = []

    from seven.core.integrations.events import IntegrationEvent

    bus.subscribe(IntegrationEvent, received.append)

    started = __import__("asyncio").Event()

    async def handler(action, parameters):
        started.set()
        await __import__("asyncio").sleep(10)

    engine = EventPublishingBackgroundTaskEngine(
        handler,
        IntegrationEventPublisher(bus),
    )
    task = BackgroundTask(name="Cancelled task", action="wait")

    execution = __import__("asyncio").create_task(engine.execute(task))
    await started.wait()
    execution.cancel()

    with pytest.raises(__import__("asyncio").CancelledError):
        await execution

    assert received[-1].status == IntegrationEventStatus.CANCELLED
    assert received[-1].integration_id == task.task_id