
"""Tests for scheduler lifecycle event publishing."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from seven.core.events.event_bus import EventBus
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEvent,
    IntegrationEventStatus,
    IntegrationType,
)
from seven.core.integrations.scheduler.event_manager import (
    EventPublishingSchedulerManager,
)
from seven.core.integrations.scheduler.models import (
    ScheduleType,
    ScheduledExecution,
    ScheduledTask,
    ScheduledTaskStatus,
)


class FakeStore:
    async def initialize(self):
        pass

    async def close(self):
        pass

    async def save_task(self, task):
        pass

    async def get_task(self, schedule_id):
        return None

    async def list_tasks(self):
        return ()

    async def delete_task(self, schedule_id):
        pass

    async def save_execution(self, execution):
        pass

    async def get_execution_history(self, schedule_id, limit=100):
        return ()


class SuccessfulEngine:
    async def execute(self, task, scheduled_for=None):
        return ScheduledExecution(
            schedule_id=task.schedule_id,
            scheduled_for=scheduled_for or datetime.now(UTC),
            status=ScheduledTaskStatus.COMPLETED,
        )


def create_task():
    return ScheduledTask(
        name="Test schedule",
        action="test",
        schedule_type=ScheduleType.ONCE,
        run_at=datetime.now(UTC) + timedelta(minutes=5),
    )


def create_manager(bus):
    return EventPublishingSchedulerManager(
        engine=SuccessfulEngine(),
        store=FakeStore(),
        event_publisher=IntegrationEventPublisher(bus),
    )


@pytest.mark.asyncio
async def test_register_publishes_submitted_event():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    manager = create_manager(bus)
    task = create_task()

    schedule_id = await manager.register(task)

    assert schedule_id == task.schedule_id
    assert len(received) == 1
    assert received[0].status == IntegrationEventStatus.SUBMITTED
    assert received[0].integration_id == schedule_id



@pytest.mark.asyncio
async def test_execute_publishes_started_and_completed_events():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    manager = create_manager(bus)
    task = create_task()

    await manager.start()
    schedule_id = await manager.register(task)
    received.clear()

    await manager.execute(schedule_id)

    assert [event.status for event in received] == [
        IntegrationEventStatus.STARTED,
        IntegrationEventStatus.COMPLETED,
    ]
    assert all(
        event.integration_type == IntegrationType.SCHEDULER
        for event in received
    )

    await manager.shutdown()


@pytest.mark.asyncio
async def test_execute_unknown_schedule_publishes_failed_event():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    manager = create_manager(bus)

    with pytest.raises(Exception):
        await manager.execute(uuid4())

    assert [event.status for event in received] == [
        IntegrationEventStatus.STARTED,
        IntegrationEventStatus.FAILED,
    ]
