from datetime import datetime, timezone
from uuid import uuid4

import pytest

from seven.core.agents.tools.models import ToolCall
from seven.core.integrations.scheduler.models import (
    ScheduleType,
    ScheduledTask,
)
from seven.core.integrations.tools.scheduler import (
    GetScheduledTaskTool,
    ListScheduledTasksTool,
    RegisterScheduledTaskTool,
    ShutdownSchedulerTool,
    StartSchedulerTool,
    UnregisterScheduledTaskTool,
)


class FakeSchedulerManager:
    def __init__(self):
        self.tasks = {}
        self.running = False
        self.shutdown_cancel_running = None

    async def register(self, task):
        self.tasks[task.schedule_id] = task
        return task.schedule_id

    async def unregister(self, schedule_id):
        return self.tasks.pop(schedule_id, None) is not None

    async def get_task(self, schedule_id):
        return self.tasks.get(schedule_id)

    async def list_tasks(self):
        return tuple(self.tasks.values())

    async def start(self):
        self.running = True

    async def shutdown(self, cancel_running=True):
        self.shutdown_cancel_running = cancel_running
        self.running = False

    @property
    def is_running(self):
        return self.running


def make_call(tool_name, arguments=None):
    return ToolCall(
        tool_name=tool_name,
        arguments=arguments or {},
    )


@pytest.mark.asyncio
async def test_register_scheduled_task():
    manager = FakeSchedulerManager()
    tool = RegisterScheduledTaskTool(manager)

    call = make_call(
        "register_scheduled_task",
        {
            "name": "Daily report",
            "action": "generate_report",
            "schedule_type": "once",
            "run_at": "2026-12-01T09:00:00+07:00",
            "parameters": {"format": "pdf"},
        },
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.call_id == call.call_id
    assert result.output["task"]["name"] == "Daily report"
    assert result.output["task"]["schedule_type"] == "once"
    assert result.output["task"]["parameters"] == {"format": "pdf"}
    assert len(manager.tasks) == 1
    assert tool.definition.requires_confirmation is True


@pytest.mark.asyncio
async def test_register_rejects_naive_datetime():
    manager = FakeSchedulerManager()
    tool = RegisterScheduledTaskTool(manager)

    call = make_call(
        "register_scheduled_task",
        {
            "name": "Invalid task",
            "action": "run",
            "schedule_type": "once",
            "run_at": "2026-12-01T09:00:00",
        },
    )

    with pytest.raises(ValueError):
        await tool.execute(call)

    assert manager.tasks == {}


@pytest.mark.asyncio
async def test_unregister_scheduled_task():
    manager = FakeSchedulerManager()
    task = ScheduledTask(
        name="Temporary task",
        action="run",
        schedule_type=ScheduleType.ONCE,
        run_at=datetime.now(timezone.utc),
    )
    manager.tasks[task.schedule_id] = task

    tool = UnregisterScheduledTaskTool(manager)
    call = make_call(
        "unregister_scheduled_task",
        {"schedule_id": str(task.schedule_id)},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output == {"removed": True}
    assert task.schedule_id not in manager.tasks
    assert tool.definition.requires_confirmation is True


@pytest.mark.asyncio
async def test_get_scheduled_task():
    manager = FakeSchedulerManager()
    task = ScheduledTask(
        name="Report",
        action="generate_report",
        schedule_type=ScheduleType.ONCE,
        run_at=datetime.now(timezone.utc),
    )
    manager.tasks[task.schedule_id] = task

    tool = GetScheduledTaskTool(manager)
    call = make_call(
        "get_scheduled_task",
        {"schedule_id": str(task.schedule_id)},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output["schedule_id"] == str(task.schedule_id)
    assert result.output["name"] == "Report"
    assert tool.definition.requires_confirmation is False


@pytest.mark.asyncio
async def test_get_missing_scheduled_task():
    manager = FakeSchedulerManager()
    tool = GetScheduledTaskTool(manager)
    call = make_call(
        "get_scheduled_task",
        {"schedule_id": str(uuid4())},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output is None


@pytest.mark.asyncio
async def test_list_scheduled_tasks():
    manager = FakeSchedulerManager()
    task = ScheduledTask(
        name="Backup",
        action="backup",
        schedule_type=ScheduleType.ONCE,
        run_at=datetime.now(timezone.utc),
    )
    manager.tasks[task.schedule_id] = task

    tool = ListScheduledTasksTool(manager)
    call = make_call("list_scheduled_tasks")

    result = await tool.execute(call)

    assert result.success is True
    assert len(result.output) == 1
    assert result.output[0]["name"] == "Backup"


@pytest.mark.asyncio
async def test_start_scheduler():
    manager = FakeSchedulerManager()
    tool = StartSchedulerTool(manager)
    call = make_call("start_scheduler")

    result = await tool.execute(call)

    assert result.success is True
    assert result.output == {"running": True}
    assert manager.is_running is True
    assert tool.definition.requires_confirmation is True


@pytest.mark.asyncio
async def test_shutdown_scheduler():
    manager = FakeSchedulerManager()
    manager.running = True

    tool = ShutdownSchedulerTool(manager)
    call = make_call(
        "shutdown_scheduler",
        {"cancel_running": False},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output == {"running": False}
    assert manager.shutdown_cancel_running is False
    assert tool.definition.requires_confirmation is True


@pytest.mark.asyncio
async def test_shutdown_rejects_invalid_cancel_flag():
    manager = FakeSchedulerManager()
    tool = ShutdownSchedulerTool(manager)
    call = make_call(
        "shutdown_scheduler",
        {"cancel_running": "yes"},
    )

    with pytest.raises(ValueError):
        await tool.execute(call)

    assert manager.running is False