
"""Application integration tools for autonomous agents."""

from seven.core.agents.tools.interfaces.tool import Tool
from seven.core.agents.tools.models import (
    ToolCall,
    ToolDefinition,
    ToolResult,
)
from seven.core.integrations.applications.models import Application
from seven.core.integrations.applications.service import ApplicationService


class DiscoverApplicationsTool(Tool):
    """Discover applications available through the application service."""

    def __init__(self, service: ApplicationService) -> None:
        if not isinstance(service, ApplicationService):
            raise TypeError("service must be an ApplicationService instance.")

        self._service = service

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="discover_applications",
            description="Discover applications available on the system.",
            parameters={
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        if not isinstance(call, ToolCall):
            raise TypeError("call must be a ToolCall instance.")

        applications = self._service.discover()

        output = [
            {
                "name": application.name,
                "executable": str(application.executable),
                "arguments": list(application.arguments),
                "description": application.description,
            }
            for application in applications
        ]

        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output=output,
        )


class LaunchApplicationTool(Tool):
    """Launch an application discovered through the application service."""

    def __init__(self, service: ApplicationService) -> None:
        if not isinstance(service, ApplicationService):
            raise TypeError("service must be an ApplicationService instance.")

        self._service = service

    @property
    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name="launch_application",
            description=(
                "Launch an application by its exact discovered application name."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "application_name": {
                        "type": "string",
                        "description": "Exact name of the application to launch.",
                    },
                },
                "required": ["application_name"],
                "additionalProperties": False,
            },
            requires_confirmation=True,
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        if not isinstance(call, ToolCall):
            raise TypeError("call must be a ToolCall instance.")

        application_name = call.arguments.get("application_name")

        if not isinstance(application_name, str) or not application_name.strip():
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                success=False,
                error="application_name must be a non-empty string.",
            )

        requested_name = application_name.strip().casefold()

        applications = self._service.discover()

        matches = [
            application
            for application in applications
            if application.name.casefold() == requested_name
        ]

        if not matches:
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                success=False,
                error=f"Application not found: {application_name.strip()}",
            )

        if len(matches) > 1:
            return ToolResult(
                call_id=call.call_id,
                tool_name=call.tool_name,
                success=False,
                error=(
                    f"Multiple applications match the name: "
                    f"{application_name.strip()}"
                ),
            )

        application: Application = matches[0]
        process_id = self._service.launch(application)

        return ToolResult(
            call_id=call.call_id,
            tool_name=call.tool_name,
            success=True,
            output={
                "application_name": application.name,
                "process_id": process_id,
                "executable": str(application.executable),
            },
        )
