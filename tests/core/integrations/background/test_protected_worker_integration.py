
"""Integration tests for protected background worker execution."""

import asyncio

import pytest

from seven.core.agents.safety import (
    PermissionLevel,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.interfaces import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.integrations.background.models import (
    BackgroundTask,
    BackgroundTaskStatus,
)
from seven.core.integrations.background.protected_executor import (
    ProtectedBackgroundTaskEngine,
)
from seven.core.integrations.background.queue import BackgroundTaskQueue
from seven.core.integrations.background.worker import BackgroundWorkerPool


class CountingTool(Tool):
    """A tool that records executions."""

    def __init__(self) -> None:
        self.execution_count = 0

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="background.worker.echo",
            description="Return a worker test message.",
            parameters={
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                },
                "required": ["message"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        self.execution_count += 1

        return ToolResult(
            call_id=call.call_id,
            tool_name=self.definition.name,
            success=True,
            output=call.arguments["message"],
        )


def create_worker_pool(
    permission_level: PermissionLevel,
) -> tuple[BackgroundWorkerPool, CountingTool]:
    tool = CountingTool()

    registry = ToolRegistry()
    registry.register(tool)

    execution_engine = ToolExecutionEngine(registry)

    policy_engine = SafetyPolicyEngine(
        permissions=ToolPermissionSet(
            permissions=(
                ToolPermission(
                    tool_name="background.worker.echo",
                    level=permission_level,
                ),
            ),
        ),
    )

    authorizer = ToolAuthorizer(policy_engine)

    protected_executor = ProtectedBackgroundTaskEngine(
        tool_execution_engine=execution_engine,
        tool_authorizer=authorizer,
    )

    pool = BackgroundWorkerPool(
        task_queue=BackgroundTaskQueue(),
        executor=protected_executor,
        worker_count=1,
    )

    return pool, tool


def create_task() -> BackgroundTask:
    return BackgroundTask(
        name="Protected worker integration",
        action="background.worker.echo",
        parameters={"message": "Worker execution completed."},
    )


@pytest.mark.asyncio
async def test_worker_pool_executes_allowed_protected_task() -> None:
    pool, tool = create_worker_pool(PermissionLevel.ALLOWED)
    results = []
    completed = asyncio.Event()

    def handle_result(result) -> None:
        results.append(result)
        completed.set()

    pool._result_handler = handle_result

    task = create_task()

    await pool.start()
    await pool.submit(task)

    await asyncio.wait_for(completed.wait(), timeout=2)
    await pool.stop()

    assert len(results) == 1
    assert results[0].task_id == task.task_id
    assert results[0].status is BackgroundTaskStatus.COMPLETED
    assert results[0].output == "Worker execution completed."
    assert tool.execution_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "permission_level",
    [
        PermissionLevel.DENIED,
        PermissionLevel.REQUIRES_APPROVAL,
    ],
)
async def test_worker_pool_never_executes_unapproved_task(
    permission_level: PermissionLevel,
) -> None:
    pool, tool = create_worker_pool(permission_level)
    results = []
    completed = asyncio.Event()

    def handle_result(result) -> None:
        results.append(result)
        completed.set()

    pool._result_handler = handle_result

    task = create_task()

    await pool.start()
    await pool.submit(task)

    await asyncio.wait_for(completed.wait(), timeout=2)
    await pool.stop()

    assert len(results) == 1
    assert results[0].task_id == task.task_id
    assert results[0].status is BackgroundTaskStatus.FAILED
    assert results[0].error is not None
    assert tool.execution_count == 0
