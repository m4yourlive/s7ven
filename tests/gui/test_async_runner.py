
"""Tests for the persistent GUI asyncio runner."""

import asyncio
import threading

import pytest

from seven.gui.async_runner import AsyncLoopRunner


@pytest.fixture
def runner():
    instance = AsyncLoopRunner()
    instance.start()

    yield instance

    instance.stop()


def test_runner_starts_and_stops(runner: AsyncLoopRunner) -> None:
    assert runner.is_running

    runner.stop()

    assert not runner.is_running


def test_runner_executes_coroutine(runner: AsyncLoopRunner) -> None:
    async def operation() -> str:
        return "completed"

    assert runner.run(operation()) == "completed"


def test_runner_reuses_same_event_loop(
    runner: AsyncLoopRunner,
) -> None:
    async def get_loop_id() -> int:
        return id(asyncio.get_running_loop())

    first = runner.run(get_loop_id())
    second = runner.run(get_loop_id())

    assert first == second


def test_runner_uses_dedicated_thread(
    runner: AsyncLoopRunner,
) -> None:
    async def get_thread_id() -> int:
        return threading.get_ident()

    assert runner.run(get_thread_id()) != threading.get_ident()


def test_runner_propagates_coroutine_errors(
    runner: AsyncLoopRunner,
) -> None:
    async def operation() -> None:
        raise ValueError("operation failed")

    with pytest.raises(ValueError, match="operation failed"):
        runner.run(operation())


def test_runner_rejects_non_awaitable(
    runner: AsyncLoopRunner,
) -> None:
    with pytest.raises(TypeError):
        runner.run("not a coroutine")


def test_runner_cannot_restart_after_stop() -> None:
    runner = AsyncLoopRunner()
    runner.start()
    runner.stop()

    with pytest.raises(RuntimeError, match="closed"):
        runner.start()
