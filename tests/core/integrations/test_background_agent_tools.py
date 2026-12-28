from uuid import uuid4

import pytest

from seven.core.agents.tools.models import ToolCall
from seven.core.integrations.background.executor import BackgroundTaskEngine
from seven.core.integrations.background.models import BackgroundTaskStatus
from seven.core.integrations.background.progress import (
    BackgroundTaskProgressTracker,
)
from seven.core.integrations.background.queue import BackgroundTaskQueue
from seven.core.integrations.background.worker import BackgroundWorkerPool
from seven.core.integrations.tools.background import (
    CancelBackgroundTaskTool,
    GetBackgroundTaskStatusTool,
    SubmitBackgroundTaskTool,
    WaitForBackgroundTasksTool,
)


def make_call(tool_name, arguments=None):
    return ToolCall(
        tool_name=tool_name,
        arguments=arguments or {},
        call_id=uuid4(),
    )


async def create_pool():
    tracker = BackgroundTaskProgressTracker()

    async def action_handler(action, parameters):
        return {"action": action, "parameters": parameters}

    async def result_handler(result):
        progress = await tracker.get(result.task_id)

        if progress is None:
            return

        if progress.status in {
            BackgroundTaskStatus.COMPLETED,
            BackgroundTaskStatus.FAILED,
            BackgroundTaskStatus.CANCELLED,
        }:
            return

        await tracker.update_status(
            result.task_id,
            result.status,
            result.error,
        )

    pool = BackgroundWorkerPool(
        task_queue=BackgroundTaskQueue(),
        executor=BackgroundTaskEngine(action_handler),
        worker_count=1,
        result_handler=result_handler,
    )

    return pool, tracker


@pytest.mark.asyncio
async def test_submit_background_task():
    pool, tracker = await create_pool()
    tool = SubmitBackgroundTaskTool(pool, tracker)

    call = make_call(
        "submit_background_task",
        {
            "name": "Generate report",
            "action": "generate_report",
            "parameters": {"format": "pdf"},
            "priority": 2,
        },
    )

    result = await tool.execute(call)

    task_id = result.output["task_id"]

    assert result.success is True
    assert result.output["status"] == "pending"
    assert await tracker.get(__import__("uuid").UUID(task_id)) is not None
    assert tool.definition.requires_confirmation is True


@pytest.mark.asyncio
async def test_get_background_task_status():
    pool, tracker = await create_pool()
    tool = GetBackgroundTaskStatusTool(pool, tracker)

    task_id = uuid4()
    await tracker.register(task_id)

    call = make_call(
        "get_background_task_status",
        {"task_id": str(task_id)},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output["task_id"] == str(task_id)
    assert result.output["status"] == "pending"
    assert result.output["percentage"] == 0.0


@pytest.mark.asyncio
async def test_get_unknown_task_status():
    pool, tracker = await create_pool()
    tool = GetBackgroundTaskStatusTool(pool, tracker)

    call = make_call(
        "get_background_task_status",
        {"task_id": str(uuid4())},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output is None


@pytest.mark.asyncio
async def test_cancel_queued_background_task():
    pool, tracker = await create_pool()

    submit_tool = SubmitBackgroundTaskTool(pool, tracker)
    cancel_tool = CancelBackgroundTaskTool(pool, tracker)

    submitted = await submit_tool.execute(
        make_call(
            "submit_background_task",
            {
                "name": "Queued task",
                "action": "run_task",
            },
        )
    )

    task_id = submitted.output["task_id"]

    result = await cancel_tool.execute(
        make_call(
            "cancel_background_task",
            {"task_id": task_id},
        )
    )

    assert result.success is True
    assert result.output["cancelled"] is True

    progress = await tracker.get(__import__("uuid").UUID(task_id))
    assert progress.status is BackgroundTaskStatus.CANCELLED
    assert cancel_tool.definition.requires_confirmation is True


@pytest.mark.asyncio
async def test_cancel_unknown_task():
    pool, tracker = await create_pool()
    tool = CancelBackgroundTaskTool(pool, tracker)

    result = await tool.execute(
        make_call(
            "cancel_background_task",
            {"task_id": str(uuid4())},
        )
    )

    assert result.success is True
    assert result.output["cancelled"] is False


@pytest.mark.asyncio
async def test_wait_for_background_tasks():
    pool, tracker = await create_pool()
    await pool.start()

    submit_tool = SubmitBackgroundTaskTool(pool, tracker)
    wait_tool = WaitForBackgroundTasksTool(pool, tracker)

    await submit_tool.execute(
        make_call(
            "submit_background_task",
            {
                "name": "Quick task",
                "action": "run_task",
            },
        )
    )

    try:
        result = await wait_tool.execute(
            make_call("wait_for_background_tasks")
        )

        assert result.success is True
        assert result.output == {
            "idle": True,
            "active_tasks": 0,
        }
    finally:
        await pool.stop()

    assert wait_tool.definition.requires_confirmation is False


@pytest.mark.asyncio
async def test_invalid_task_id_is_rejected():
    pool, tracker = await create_pool()
    tool = GetBackgroundTaskStatusTool(pool, tracker)

    with pytest.raises(ValueError):
        await tool.execute(
            make_call(
                "get_background_task_status",
                {"task_id": "invalid"},
            )
        )