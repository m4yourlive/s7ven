
"""Tests for background task submission events."""

from unittest.mock import AsyncMock

import pytest

from seven.core.agents.tools.models import ToolCall
from seven.core.events.event_bus import EventBus
from seven.core.integrations.background.executor import BackgroundTaskEngine
from seven.core.integrations.background.models import BackgroundTaskStatus
from seven.core.integrations.background.progress import (
    BackgroundTaskProgressTracker,
)
from seven.core.integrations.background.queue import BackgroundTaskQueue
from seven.core.integrations.background.worker import BackgroundWorkerPool
from seven.core.integrations.event_publisher import IntegrationEventPublisher
from seven.core.integrations.events import (
    IntegrationEvent,
    IntegrationEventStatus,
    IntegrationType,
)
from seven.core.integrations.tools.background import SubmitBackgroundTaskTool


def create_tool(bus):
    queue = BackgroundTaskQueue()
    executor = BackgroundTaskEngine(
        lambda action, parameters: None,
    )
    worker_pool = BackgroundWorkerPool(
        task_queue=queue,
        executor=executor,
    )
    worker_pool.submit = AsyncMock(
        side_effect=lambda task: task.task_id,
    )

    tracker = BackgroundTaskProgressTracker()

    tool = SubmitBackgroundTaskTool(
        worker_pool=worker_pool,
        progress_tracker=tracker,
        event_publisher=IntegrationEventPublisher(bus),
    )

    return tool, worker_pool, tracker


@pytest.mark.asyncio
async def test_submission_publishes_submitted_event():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    tool, worker_pool, tracker = create_tool(bus)

    call = ToolCall(
        tool_name="submit_background_task",
        arguments={
            "name": "Test task",
            "action": "test_action",
            "parameters": {"value": 42},
            "priority": 2,
        },
    )

    result = await tool.execute(call)

    task_id = worker_pool.submit.await_args.args[0].task_id

    assert result.success is True
    assert result.output["task_id"] == str(task_id)
    assert result.output["status"] == BackgroundTaskStatus.PENDING.value

    assert len(received) == 1
    assert received[0].status == IntegrationEventStatus.SUBMITTED
    assert received[0].integration_id == task_id
    assert received[0].integration_type == IntegrationType.BACKGROUND
    assert received[0].details["action"] == "test_action"

    assert await tracker.get(task_id) is not None


@pytest.mark.asyncio
async def test_submission_without_publisher_remains_supported():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    tool, worker_pool, tracker = create_tool(bus)
    tool._event_publisher = None

    call = ToolCall(
        tool_name="submit_background_task",
        arguments={
            "name": "Legacy task",
            "action": "legacy_action",
        },
    )

    result = await tool.execute(call)

    assert result.success is True
    assert received == []


@pytest.mark.asyncio
async def test_failed_submission_does_not_publish_event():
    bus = EventBus()
    received = []
    bus.subscribe(IntegrationEvent, received.append)

    tool, worker_pool, tracker = create_tool(bus)
    worker_pool.submit.side_effect = RuntimeError("Queue unavailable")

    call = ToolCall(
        tool_name="submit_background_task",
        arguments={
            "name": "Rejected task",
            "action": "test_action",
        },
    )

    with pytest.raises(RuntimeError, match="Queue unavailable"):
        await tool.execute(call)

    assert received == []
