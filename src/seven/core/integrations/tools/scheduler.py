"""Scheduler tools for controlled agent integration."""

from datetime import datetime
from typing import Any, Mapping
from uuid import UUID

from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import ToolCall, ToolDefinition, ToolResult
from seven.core.integrations.scheduler.models import (
    ScheduleType,
    ScheduledTask,
)


class SchedulerTool(Tool):
    """Provide shared behavior for scheduler tools."""

    def __init__(self, manager: Any) -> None:
        if manager is None:
            raise TypeError("manager is required.")

        self._manager = manager

    @staticmethod
    def _result(
        call: ToolCall,
        output: Any = None,
    ) -> ToolResult:
        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output=output,
        )

    @staticmethod
    def _serialize_task(task: ScheduledTask | None) -> dict[str, Any] | None:
        if task is None:
            return None

        return {
            "schedule_id": str(task.schedule_id),
            "name": task.name,
            "action": task.action,
            "schedule_type": task.schedule_type.value,
            "run_at": task.run_at.isoformat(),
            "parameters": dict(task.parameters),
            "interval_seconds": task.interval_seconds,
            "max_runs": task.max_runs,
            "enabled": task.enabled,
        }


class RegisterScheduledTaskTool(SchedulerTool):
    """Register a one-time or interval scheduled task."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="register_scheduled_task",
            description="Register a new scheduled task.",
            requires_confirmation=True,
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "action": {"type": "string"},
                    "schedule_type": {
                        "type": "string",
                        "enum": ["once", "interval"],
                    },
                    "run_at": {
                        "type": "string",
                        "description": "Timezone-aware ISO 8601 datetime.",
                    },
                    "parameters": {"type": "object"},
                    "interval_seconds": {"type": "number"},
                    "max_runs": {"type": "integer"},
                    "enabled": {"type": "boolean"},
                },
                "required": [
                    "name",
                    "action",
                    "schedule_type",
                    "run_at",
                ],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        arguments = dict(call.arguments)

        try:
            run_at = datetime.fromisoformat(arguments["run_at"])
            schedule_type = ScheduleType(arguments["schedule_type"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Invalid scheduled task definition.") from exc

        task = ScheduledTask(
            name=arguments["name"],
            action=arguments["action"],
            schedule_type=schedule_type,
            run_at=run_at,
            parameters=arguments.get("parameters", {}),
            interval_seconds=arguments.get("interval_seconds"),
            max_runs=arguments.get("max_runs"),
            enabled=arguments.get("enabled", True),
        )

        schedule_id = await self._manager.register(task)
        return self._result(
            call,
            {
                "schedule_id": str(schedule_id),
                "task": self._serialize_task(task),
            },
        )


class UnregisterScheduledTaskTool(SchedulerTool):
    """Remove a scheduled task."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="unregister_scheduled_task",
            description="Remove a scheduled task permanently.",
            requires_confirmation=True,
            parameters={
                "type": "object",
                "properties": {
                    "schedule_id": {"type": "string", "format": "uuid"},
                },
                "required": ["schedule_id"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        try:
            schedule_id = UUID(str(call.arguments["schedule_id"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A valid schedule_id is required.") from exc

        removed = await self._manager.unregister(schedule_id)
        return self._result(call, {"removed": removed})


class GetScheduledTaskTool(SchedulerTool):
    """Retrieve one scheduled task."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="get_scheduled_task",
            description="Retrieve a scheduled task by its ID.",
            parameters={
                "type": "object",
                "properties": {
                    "schedule_id": {"type": "string", "format": "uuid"},
                },
                "required": ["schedule_id"],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        try:
            schedule_id = UUID(str(call.arguments["schedule_id"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("A valid schedule_id is required.") from exc

        task = await self._manager.get_task(schedule_id)
        return self._result(call, self._serialize_task(task))


class ListScheduledTasksTool(SchedulerTool):
    """List all persisted scheduled tasks."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="list_scheduled_tasks",
            description="List all persisted scheduled tasks.",
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        tasks = await self._manager.list_tasks()
        return self._result(
            call,
            [self._serialize_task(task) for task in tasks],
        )


class StartSchedulerTool(SchedulerTool):
    """Start the scheduler and restore enabled tasks."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="start_scheduler",
            description="Start the scheduler service.",
            requires_confirmation=True,
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        await self._manager.start()
        return self._result(call, {"running": self._manager.is_running})


class ShutdownSchedulerTool(SchedulerTool):
    """Stop the scheduler service."""

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="shutdown_scheduler",
            description="Stop the scheduler service.",
            requires_confirmation=True,
            parameters={
                "type": "object",
                "properties": {
                    "cancel_running": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        cancel_running = call.arguments.get("cancel_running", True)

        if not isinstance(cancel_running, bool):
            raise ValueError("cancel_running must be a boolean.")

        await self._manager.shutdown(cancel_running=cancel_running)
        return self._result(call, {"running": self._manager.is_running})