
"""Tests for the autonomous agent orchestration service."""

import asyncio
from uuid import uuid4

import pytest

from seven.core.agents.autonomous_agent import AutonomousAgent
from seven.core.agents.exceptions import AgentTaskError
from seven.core.agents.interfaces import Executor, Planner
from seven.core.agents.models import (
    AgentPlan,
    AgentResult,
    AgentStep,
    AgentTask,
)
from seven.core.agents.state import AgentStatus


class StubPlanner(Planner):
    def __init__(self, plan=None, error=None):
        self.plan_result = plan
        self.error = error
        self.calls = []

    async def plan(self, task):
        self.calls.append(task)
        if self.error is not None:
            raise self.error
        return self.plan_result


class StubExecutor(Executor):
    def __init__(self, outputs=None, error=None):
        self.outputs = outputs or {}
        self.error = error
        self.calls = []

    async def execute(self, task, step, context):
        self.calls.append((task, step, dict(context)))
        if self.error is not None:
            raise self.error
        return self.outputs.get(step.step_id, f"Output: {step.instruction}")


class BlockingPlanner(Planner):
    def __init__(self, plan):
        self.plan_result = plan
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def plan(self, task):
        self.started.set()
        await self.release.wait()
        return self.plan_result


def create_task():
    return AgentTask(goal="Complete a sample task.")


def create_plan(task, steps=None):
    if steps is None:
        steps = (
            AgentStep(instruction="First step", position=0),
            AgentStep(instruction="Second step", position=1),
        )

    return AgentPlan(task_id=task.task_id, steps=steps)


@pytest.mark.asyncio
async def test_run_completes_all_steps():
    task = create_task()
    plan = create_plan(task)
    planner = StubPlanner(plan=plan)
    executor = StubExecutor()
    agent = AutonomousAgent(planner, executor)

    result = await agent.run(task)

    assert isinstance(result, AgentResult)
    assert result.success is True
    assert len(result.completed_step_ids) == 2
    assert result.output == "Output: Second step"
    assert len(planner.calls) == 1
    assert len(executor.calls) == 2

    state = agent.get_state(task.task_id)
    assert state is not None
    assert state.status is AgentStatus.COMPLETED
    assert state.is_terminal is True
    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_run_passes_previous_outputs_as_context():
    task = create_task()
    plan = create_plan(task)
    first_step, second_step = plan.steps

    executor = StubExecutor(
        outputs={
            first_step.step_id: "First output",
            second_step.step_id: "Second output",
        }
    )
    agent = AutonomousAgent(StubPlanner(plan=plan), executor)

    await agent.run(task)

    second_call_context = executor.calls[1][2]

    assert second_call_context == {
        first_step.step_id: "First output",
    }


@pytest.mark.asyncio
async def test_run_rejects_plan_for_different_task():
    task = create_task()
    other_task = create_task()
    planner = StubPlanner(plan=create_plan(other_task))
    agent = AutonomousAgent(planner, StubExecutor())

    result = await agent.run(task)

    assert result.success is False
    assert "different task" in result.error
    assert agent.get_state(task.task_id).status is AgentStatus.FAILED


@pytest.mark.asyncio
async def test_run_returns_failure_when_planning_fails():
    task = create_task()
    planner = StubPlanner(error=RuntimeError("Planning unavailable"))
    agent = AutonomousAgent(planner, StubExecutor())

    result = await agent.run(task)

    assert result.success is False
    assert "Task planning failed" in result.error
    assert result.completed_step_ids == ()
    assert agent.get_state(task.task_id).status is AgentStatus.FAILED


@pytest.mark.asyncio
async def test_run_returns_failure_when_step_execution_fails():
    task = create_task()
    plan = create_plan(task)
    first_step = plan.steps[0]
    executor = StubExecutor(
        outputs={},
        error=RuntimeError("Execution unavailable"),
    )
    agent = AutonomousAgent(StubPlanner(plan=plan), executor)

    result = await agent.run(task)

    assert result.success is False
    assert "Task execution failed" in result.error
    assert result.failed_step_id == first_step.step_id
    assert result.completed_step_ids == ()
    assert agent.get_state(task.task_id).status is AgentStatus.FAILED


@pytest.mark.asyncio
async def test_run_rejects_duplicate_task_id():
    task = create_task()
    plan = create_plan(task)
    agent = AutonomousAgent(StubPlanner(plan=plan), StubExecutor())

    await agent.run(task)

    with pytest.raises(AgentTaskError):
        await agent.run(task)


def test_constructor_validates_dependencies():
    with pytest.raises(TypeError):
        AutonomousAgent(object(), StubExecutor())

    with pytest.raises(TypeError):
        AutonomousAgent(StubPlanner(), object())


def test_get_state_returns_none_for_unknown_task():
    agent = AutonomousAgent(StubPlanner(), StubExecutor())

    assert agent.get_state(uuid4()) is None


def test_active_count_starts_at_zero():
    agent = AutonomousAgent(StubPlanner(), StubExecutor())

    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_run_rejects_tasks_when_active_limit_is_reached():
    task = create_task()
    planner = BlockingPlanner(create_plan(task))
    agent = AutonomousAgent(
        planner,
        StubExecutor(),
        max_active_tasks=1,
    )

    running_task = asyncio.create_task(agent.run(task))

    try:
        await planner.started.wait()

        assert agent.active_count == 1

        with pytest.raises(AgentTaskError):
            await agent.run(create_task())
    finally:
        planner.release.set()
        await running_task

    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_run_rejects_step_output_exceeding_limit():
    task = create_task()
    plan = create_plan(task)
    first_step = plan.steps[0]

    executor = StubExecutor(
        outputs={first_step.step_id: "X" * 20},
    )
    agent = AutonomousAgent(
        StubPlanner(plan=plan),
        executor,
        max_step_output_chars=10,
    )

    result = await agent.run(task)

    assert result.success is False
    assert result.error
    assert agent.get_state(task.task_id).status is AgentStatus.FAILED
    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_run_rejects_total_output_exceeding_limit():
    task = create_task()
    plan = create_plan(task)
    first_step, second_step = plan.steps

    executor = StubExecutor(
        outputs={
            first_step.step_id: "1234",
            second_step.step_id: "5678",
        }
    )
    agent = AutonomousAgent(
        StubPlanner(plan=plan),
        executor,
        max_step_output_chars=10,
        max_total_output_chars=7,
    )

    result = await agent.run(task)

    assert result.success is False
    assert result.error
    assert result.completed_step_ids == (first_step.step_id,)
    assert agent.get_state(task.task_id).status is AgentStatus.FAILED
    assert agent.active_count == 0


@pytest.mark.asyncio
async def test_run_rejects_non_string_step_output():
    task = create_task()
    plan = create_plan(task)
    first_step = plan.steps[0]

    executor = StubExecutor(
        outputs={first_step.step_id: 123},
    )
    agent = AutonomousAgent(StubPlanner(plan=plan), executor)

    result = await agent.run(task)

    assert result.success is False
    assert result.error
    assert agent.get_state(task.task_id).status is AgentStatus.FAILED


@pytest.mark.asyncio
async def test_state_history_prunes_old_terminal_states():
    first_task = create_task()
    second_task = create_task()

    agent = AutonomousAgent(
        StubPlanner(plan=create_plan(first_task)),
        StubExecutor(),
        max_active_tasks=1,
        max_state_history=1,
    )

    await agent.run(first_task)
    assert agent.get_state(first_task.task_id) is not None

    await agent.run(second_task)

    assert agent.get_state(first_task.task_id) is None
    assert agent.get_state(second_task.task_id) is not None


@pytest.mark.asyncio
async def test_failure_error_is_truncated():
    task = create_task()
    planner = StubPlanner(
        error=RuntimeError("A" * 100),
    )
    agent = AutonomousAgent(
        planner,
        StubExecutor(),
        max_error_chars=12,
    )

    result = await agent.run(task)

    assert result.success is False
    assert len(result.error) <= 12


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        ("max_active_tasks", 0),
        ("max_active_tasks", -1),
        ("max_active_tasks", True),
        ("max_state_history", 0),
        ("max_state_history", False),
        ("max_step_output_chars", 0),
        ("max_step_output_chars", True),
        ("max_total_output_chars", 0),
        ("max_total_output_chars", False),
        ("max_error_chars", 0),
        ("max_error_chars", True),
    ],
)
def test_constructor_rejects_invalid_limits(argument, value):
    kwargs = {argument: value}

    with pytest.raises(ValueError):
        AutonomousAgent(
            StubPlanner(),
            StubExecutor(),
            **kwargs,
        )


def test_constructor_rejects_history_smaller_than_active_limit():
    with pytest.raises(ValueError):
        AutonomousAgent(
            StubPlanner(),
            StubExecutor(),
            max_active_tasks=5,
            max_state_history=4,
        )


def test_get_state_rejects_non_uuid_task_id():
    agent = AutonomousAgent(StubPlanner(), StubExecutor())

    with pytest.raises(TypeError):
        agent.get_state("invalid-task-id")
