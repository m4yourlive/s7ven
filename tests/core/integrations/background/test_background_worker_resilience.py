
import asyncio

import pytest

from seven.core.integrations.background.exceptions import (
    BackgroundTaskError,
)
from seven.core.integrations.background.executor import (
    BackgroundTaskEngine,
)
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskStatus,
)
from seven.core.integrations.background.queue import (
    BackgroundTaskQueue,
)
from seven.core.integrations.background.worker import (
    BackgroundWorkerPool,
)

def create_task(name: str = "Test Task") -> BackgroundTask:
    return BackgroundTask(name=name, action="test.action")

@pytest.mark.asyncio
async def test_worker_survives_unexpected_executor_exception() -> None:
    results = []
    completed = asyncio.Event()
    pool = BackgroundWorkerPool(
        BackgroundTaskQueue(),
        BackgroundTaskEngine(lambda action, parameters: "ok"),
        worker_count=1,
        result_handler=lambda result: (
            results.append(result),
            completed.set() if len(results) == 2 else None,
        ),
    )

    original_execute = pool._executor.execute
    calls = 0

    async def execute(task):
        nonlocal calls
        calls += 1

        if calls == 1:
            raise RuntimeError("Unexpected executor failure")

        return await original_execute(task)

    pool._executor.execute = execute

    await pool.start()
    await pool.submit(create_task("First"))
    await pool.submit(create_task("Second"))

    await asyncio.wait_for(completed.wait(), timeout=2)
    await pool.stop()

    assert [result.status for result in results] == [
        BackgroundTaskStatus.FAILED,
        BackgroundTaskStatus.COMPLETED,
    ]
    assert results[0].error == "Unexpected executor failure"

@pytest.mark.asyncio
async def test_worker_survives_result_handler_exception() -> None:
    results = []
    completed = asyncio.Event()
    calls = 0

    def handle_result(result):
        nonlocal calls
        calls += 1
        results.append(result)

        if calls == 1:
            raise RuntimeError("Callback failure")

        completed.set()

    pool = BackgroundWorkerPool(
        BackgroundTaskQueue(),
        BackgroundTaskEngine(lambda action, parameters: "ok"),
        worker_count=1,
        result_handler=handle_result,
    )

    await pool.start()
    await pool.submit(create_task("First"))
    await pool.submit(create_task("Second"))

    await asyncio.wait_for(completed.wait(), timeout=2)
    await pool.stop()

    assert len(results) == 2
    assert all(
        result.status is BackgroundTaskStatus.COMPLETED
        for result in results
    )

@pytest.mark.asyncio
async def test_submission_is_rejected_after_shutdown_begins() -> None:
    started = asyncio.Event()
    release = asyncio.Event()

    async def handler(action, parameters):
        started.set()
        await release.wait()
        return "completed"

    pool = BackgroundWorkerPool(
        BackgroundTaskQueue(),
        BackgroundTaskEngine(handler),
        worker_count=1,
    )

    await pool.start()
    await pool.submit(create_task())
    await asyncio.wait_for(started.wait(), timeout=2)

    shutdown = asyncio.create_task(pool.stop())
    await asyncio.sleep(0)

    with pytest.raises(BackgroundTaskError):
        await pool.submit(create_task("Late submission"))

    release.set()
    await asyncio.wait_for(shutdown, timeout=2)

    assert not pool.is_running

@pytest.mark.asyncio
async def test_wait_until_idle_waits_for_result_handler() -> None:
    callback_started = asyncio.Event()
    release_callback = asyncio.Event()

    async def handle_result(result):
        callback_started.set()
        await release_callback.wait()

    pool = BackgroundWorkerPool(
        BackgroundTaskQueue(),
        BackgroundTaskEngine(lambda action, parameters: "ok"),
        result_handler=handle_result,
    )

    await pool.start()
    await pool.submit(create_task())

    idle_waiter = asyncio.create_task(pool.wait_until_idle())
    await asyncio.wait_for(callback_started.wait(), timeout=2)

    assert not idle_waiter.done()

    release_callback.set()
    await asyncio.wait_for(idle_waiter, timeout=2)
    await pool.stop()