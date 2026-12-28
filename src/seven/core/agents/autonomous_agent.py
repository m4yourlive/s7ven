
"""Core orchestration service for the S7VEN autonomous agent."""

import asyncio
from collections.abc import Mapping
from uuid import UUID

from seven.core.agents.events import (
    AgentPlanCreated,
    AgentPlanningStarted,
    AgentStepCompleted,
    AgentStepStarted,
    AgentTaskCancelled,
    AgentTaskCompleted,
    AgentTaskFailed,
    AgentTaskStarted,
)
from seven.core.agents.exceptions import (
    AgentExecutionError,
    AgentPlanningError,
    AgentTaskError,
)
from seven.core.agents.interfaces import Executor, Planner
from seven.core.agents.models import AgentResult, AgentTask
from seven.core.agents.state import AgentState, AgentStatus
from seven.core.events import Event, EventBus


class AutonomousAgent:
    """Orchestrate autonomous tasks and publish lifecycle events."""

    def __init__(
        self,
        planner: Planner,
        executor: Executor,
        event_bus: EventBus | None = None,
        *,
        max_active_tasks: int = 10,
        max_state_history: int = 1000,
        max_step_output_chars: int = 100_000,
        max_total_output_chars: int = 500_000,
        max_error_chars: int = 2_000,
    ) -> None:
        if not isinstance(planner, Planner):
            raise TypeError("planner must implement the Planner interface.")
        if not isinstance(executor, Executor):
            raise TypeError("executor must implement the Executor interface.")
        if event_bus is not None and not isinstance(event_bus, EventBus):
            raise TypeError("event_bus must be an EventBus instance or None.")

        limits = {
            "max_active_tasks": max_active_tasks,
            "max_state_history": max_state_history,
            "max_step_output_chars": max_step_output_chars,
            "max_total_output_chars": max_total_output_chars,
            "max_error_chars": max_error_chars,
        }

        for name, value in limits.items():
            if (
                not isinstance(value, int)
                or isinstance(value, bool)
                or value <= 0
            ):
                raise ValueError(f"{name} must be a positive integer.")

        if max_state_history < max_active_tasks:
            raise ValueError(
                "max_state_history must be greater than or equal "
                "to max_active_tasks."
            )

        self._planner = planner
        self._executor = executor
        self._event_bus = event_bus

        self._max_active_tasks = max_active_tasks
        self._max_state_history = max_state_history
        self._max_step_output_chars = max_step_output_chars
        self._max_total_output_chars = max_total_output_chars
        self._max_error_chars = max_error_chars

        self._states: dict[UUID, AgentState] = {}
        self._active_tasks: dict[UUID, asyncio.Task[AgentResult]] = {}
        self._lock = asyncio.Lock()

    @property
    def planner(self) -> Planner:
        return self._planner

    @property
    def executor(self) -> Executor:
        return self._executor

    @property
    def event_bus(self) -> EventBus | None:
        return self._event_bus

    @property
    def active_count(self) -> int:
        return len(self._active_tasks)

    def get_state(self, task_id: UUID) -> AgentState | None:
        if not isinstance(task_id, UUID):
            raise TypeError("task_id must be a UUID.")

        return self._states.get(task_id)

    def _publish(self, event: Event) -> None:
        """Publish lifecycle events without breaking task execution."""
        if self._event_bus is None:
            return

        try:
            self._event_bus.publish(event)
        except Exception:
            # Event delivery must not control the execution lifecycle.
            return

    def _prune_state_history(self) -> None:
        """Remove the oldest terminal states when history is full."""
        while len(self._states) >= self._max_state_history:
            removable_id = next(
                (
                    task_id
                    for task_id, state in self._states.items()
                    if state.is_terminal
                ),
                None,
            )

            if removable_id is None:
                raise AgentTaskError(
                    "Agent state history is full and cannot be pruned."
                )

            del self._states[removable_id]

    async def run(self, task: AgentTask) -> AgentResult:
        if not isinstance(task, AgentTask):
            raise TypeError("task must be an AgentTask instance.")

        async with self._lock:
            if task.task_id in self._states:
                raise AgentTaskError(
                    f"Task '{task.task_id}' has already been submitted."
                )

            if len(self._active_tasks) >= self._max_active_tasks:
                raise AgentTaskError(
                    "Maximum number of active agent tasks reached."
                )

            self._prune_state_history()

            state = AgentState(task_id=task.task_id)
            self._states[task.task_id] = state

            current_task = asyncio.current_task()
            if current_task is None:
                del self._states[task.task_id]
                raise RuntimeError(
                    "Agent execution requires an active asyncio task."
                )

            self._active_tasks[task.task_id] = current_task

        self._publish(AgentTaskStarted(task_id=task.task_id))

        try:
            return await self._execute_task(task, state)
        finally:
            async with self._lock:
                self._active_tasks.pop(task.task_id, None)

    async def cancel(self, task_id: UUID) -> bool:
        if not isinstance(task_id, UUID):
            raise TypeError("task_id must be a UUID.")

        async with self._lock:
            running_task = self._active_tasks.get(task_id)
            state = self._states.get(task_id)

            if running_task is None or state is None:
                return False

            if running_task.done() or state.is_terminal:
                return False

            running_task.cancel()
            return True

    async def _execute_task(
        self,
        task: AgentTask,
        state: AgentState,
    ) -> AgentResult:
        try:
            state.transition(AgentStatus.PLANNING)
            self._publish(
                AgentPlanningStarted(task_id=task.task_id)
            )

            plan = await self._planner.plan(task)

            if plan.task_id != task.task_id:
                raise AgentPlanningError(
                    "The planner returned a plan for a different task."
                )

            state.set_plan(plan)
            self._publish(
                AgentPlanCreated(
                    task_id=task.task_id,
                    plan=plan,
                )
            )

            state.transition(AgentStatus.RUNNING)

        except asyncio.CancelledError:
            state.cancel()
            self._publish(
                AgentTaskCancelled(task_id=task.task_id)
            )
            raise

        except Exception as error:
            result = self._build_failure_result(
                task=task,
                state=state,
                error=AgentPlanningError(
                    f"Task planning failed: {error}"
                ),
            )
            state.result = result
            state.error = result.error
            state.transition(AgentStatus.FAILED)

            self._publish(
                AgentTaskFailed(
                    task_id=task.task_id,
                    result=result,
                )
            )
            return result

        outputs: dict[UUID, str] = {}
        completed_step_ids: list[UUID] = []
        current_step_id: UUID | None = None
        total_output_chars = 0

        try:
            for step in sorted(
                plan.steps,
                key=lambda item: item.position,
            ):
                current_step_id = step.step_id
                state.start_step(step.step_id)

                self._publish(
                    AgentStepStarted(
                        task_id=task.task_id,
                        step=step,
                    )
                )

                step_output = await self._executor.execute(
                    task,
                    step,
                    outputs,
                )

                if not isinstance(step_output, str):
                    raise AgentExecutionError(
                        "Executor output must be a string."
                    )

                output_size = len(step_output)

                if output_size > self._max_step_output_chars:
                    raise AgentExecutionError(
                        "Executor output exceeds the per-step limit."
                    )

                total_output_chars += output_size

                if total_output_chars > self._max_total_output_chars:
                    raise AgentExecutionError(
                        "Task output exceeds the total output limit."
                    )

                outputs[step.step_id] = step_output
                completed_step_ids.append(step.step_id)
                state.complete_step(step.step_id)

                self._publish(
                    AgentStepCompleted(
                        task_id=task.task_id,
                        step=step,
                        output=step_output,
                    )
                )

            final_output = (
                outputs[completed_step_ids[-1]]
                if completed_step_ids
                else ""
            )

            result = AgentResult(
                task_id=task.task_id,
                success=True,
                output=final_output,
                completed_step_ids=tuple(completed_step_ids),
                metadata={
                    "step_count": len(plan.steps),
                    "outputs": dict(outputs),
                },
            )

            state.finish(result)

            self._publish(
                AgentTaskCompleted(
                    task_id=task.task_id,
                    result=result,
                )
            )

            return result

        except asyncio.CancelledError:
            state.cancel()
            self._publish(
                AgentTaskCancelled(task_id=task.task_id)
            )
            raise

        except Exception as error:
            result = self._build_failure_result(
                task=task,
                state=state,
                error=AgentExecutionError(
                    f"Task execution failed: {error}"
                ),
                completed_step_ids=completed_step_ids,
                failed_step_id=current_step_id,
                outputs=outputs,
            )

            state.finish(result)

            self._publish(
                AgentTaskFailed(
                    task_id=task.task_id,
                    result=result,
                )
            )

            return result

    def _build_failure_result(
        self,
        task: AgentTask,
        state: AgentState,
        error: AgentTaskError,
        completed_step_ids: list[UUID] | None = None,
        failed_step_id: UUID | None = None,
        outputs: Mapping[UUID, str] | None = None,
    ) -> AgentResult:
        error_message = str(error)[:self._max_error_chars]

        return AgentResult(
            task_id=task.task_id,
            success=False,
            output="",
            completed_step_ids=tuple(completed_step_ids or ()),
            failed_step_id=failed_step_id,
            error=error_message,
            metadata={
                "status": state.status.value,
                "outputs": dict(outputs or {}),
            },
        )
