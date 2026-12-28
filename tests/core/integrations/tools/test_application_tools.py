
from pathlib import Path

import pytest

from seven.core.agents.tools.models import ToolCall
from seven.core.integrations.applications.models import Application
from seven.core.integrations.applications.policy import (
    ApplicationAccessPolicy,
)
from seven.core.integrations.applications.service import ApplicationService
from seven.core.integrations.tools.applications import (
    DiscoverApplicationsTool,
    LaunchApplicationTool,
)


class FakeApplicationDiscovery:
    def __init__(self, applications: tuple[Application, ...]) -> None:
        self._applications = applications

    def discover(self) -> tuple[Application, ...]:
        return self._applications


class FakeApplicationLauncher:
    def __init__(self, process_id: int = 1234) -> None:
        self.process_id = process_id
        self.launched: list[Application] = []

    def launch(self, application: Application) -> int:
        self.launched.append(application)
        return self.process_id


@pytest.fixture
def application_setup(tmp_path: Path):
    executable = tmp_path / "demo.exe"
    executable.write_text("application", encoding="utf-8")

    application = Application(
        name="Demo Application",
        executable=executable,
        description="Test application",
    )

    discovery = FakeApplicationDiscovery((application,))
    launcher = FakeApplicationLauncher()

    policy = ApplicationAccessPolicy(
        allowed_executables=(executable,),
    )

    service = ApplicationService(
        discovery=discovery,
        launcher=launcher,
        access_policy=policy,
    )
    service.start()

    return service, launcher, application


@pytest.mark.asyncio
async def test_discover_applications_returns_discovered_apps(
    application_setup,
):
    service, _, application = application_setup
    tool = DiscoverApplicationsTool(service)

    call = ToolCall(
        tool_name="discover_applications",
        arguments={},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output == [
        {
            "name": application.name,
            "executable": str(application.executable),
            "arguments": [],
            "description": application.description,
        }
    ]


@pytest.mark.asyncio
async def test_launch_application_launches_matching_app(
    application_setup,
):
    service, launcher, application = application_setup
    tool = LaunchApplicationTool(service)

    call = ToolCall(
        tool_name="launch_application",
        arguments={"application_name": application.name},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert result.output["application_name"] == application.name
    assert result.output["process_id"] == 1234
    assert launcher.launched == [application]


@pytest.mark.asyncio
async def test_launch_application_matches_name_case_insensitively(
    application_setup,
):
    service, launcher, application = application_setup
    tool = LaunchApplicationTool(service)

    call = ToolCall(
        tool_name="launch_application",
        arguments={"application_name": "demo application"},
    )

    result = await tool.execute(call)

    assert result.success is True
    assert launcher.launched == [application]


@pytest.mark.asyncio
async def test_launch_application_rejects_unknown_name(
    application_setup,
):
    service, launcher, _ = application_setup
    tool = LaunchApplicationTool(service)

    call = ToolCall(
        tool_name="launch_application",
        arguments={"application_name": "Unknown Application"},
    )

    result = await tool.execute(call)

    assert result.success is False
    assert "Application not found" in result.error
    assert launcher.launched == []


@pytest.mark.asyncio
async def test_launch_application_rejects_empty_name(
    application_setup,
):
    service, launcher, _ = application_setup
    tool = LaunchApplicationTool(service)

    call = ToolCall(
        tool_name="launch_application",
        arguments={"application_name": "  "},
    )

    result = await tool.execute(call)

    assert result.success is False
    assert "non-empty string" in result.error
    assert launcher.launched == []


def test_launch_application_requires_confirmation(application_setup):
    service, _, _ = application_setup
    tool = LaunchApplicationTool(service)

    assert tool.definition.requires_confirmation is True


def test_discover_applications_does_not_require_confirmation(
    application_setup,
):
    service, _, _ = application_setup
    tool = DiscoverApplicationsTool(service)

    assert tool.definition.requires_confirmation is False
