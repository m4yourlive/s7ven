
"""Tests for centralized tool authorization."""

from uuid import uuid4

import pytest

from seven.core.agents.exceptions import AgentExecutionError
from seven.core.agents.safety import (
    PermissionLevel,
    SafetyDecision,
    SafetyPolicyResult,
    ToolPermission,
    ToolPermissionSet,
)
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import (
    ToolAuthorizationDeniedError,
    ToolAuthorizationError,
    ToolAuthorizer,
)
from seven.core.agents.tools.context import ToolExecutionContext
from seven.core.agents.tools.models import ToolDefinition


def create_definition(
    name: str = "test_tool",
    requires_confirmation: bool = False,
) -> ToolDefinition:
    return ToolDefinition(
        name=name,
        description="A test tool.",
        requires_confirmation=requires_confirmation,
    )


def create_policy_engine(
    level: PermissionLevel,
) -> SafetyPolicyEngine:
    permissions = ToolPermissionSet(
        permissions=(
            ToolPermission(
                tool_name="test_tool",
                level=level,
                reason="Test policy decision.",
            ),
        )
    )
    return SafetyPolicyEngine(permissions=permissions)


def test_authorizer_initialization():
    engine = SafetyPolicyEngine()
    authorizer = ToolAuthorizer(engine)

    assert authorizer.policy_engine is engine


def test_authorizer_rejects_invalid_policy_engine():
    with pytest.raises(TypeError):
        ToolAuthorizer(object())


def test_authorizer_allows_permitted_tool():
    authorizer = ToolAuthorizer(
        create_policy_engine(PermissionLevel.ALLOWED)
    )

    result = authorizer.authorize(create_definition())

    assert isinstance(result, SafetyPolicyResult)
    assert result.decision is SafetyDecision.ALLOW
    assert result.tool_name == "test_tool"


def test_authorizer_returns_approval_requirement():
    authorizer = ToolAuthorizer(SafetyPolicyEngine())

    result = authorizer.authorize(create_definition())

    assert result.decision is SafetyDecision.REQUIRE_APPROVAL


def test_authorizer_does_not_auto_approve_confirmation_required_tool():
    authorizer = ToolAuthorizer(
        create_policy_engine(PermissionLevel.ALLOWED)
    )

    result = authorizer.authorize(
        create_definition(requires_confirmation=True)
    )

    assert result.decision is SafetyDecision.REQUIRE_APPROVAL


def test_authorizer_denies_restricted_tool():
    authorizer = ToolAuthorizer(
        create_policy_engine(PermissionLevel.DENIED)
    )

    with pytest.raises(ToolAuthorizationDeniedError) as exc_info:
        authorizer.authorize(create_definition())

    assert exc_info.value.result.decision is SafetyDecision.DENY
    assert exc_info.value.result.tool_name == "test_tool"


def test_denial_preserves_policy_reason():
    authorizer = ToolAuthorizer(
        create_policy_engine(PermissionLevel.DENIED)
    )

    with pytest.raises(ToolAuthorizationDeniedError) as exc_info:
        authorizer.authorize(create_definition())

    assert exc_info.value.result.reason == "Test policy decision."
    assert "Test policy decision." in str(exc_info.value)


def test_authorization_error_inherits_from_agent_execution_error():
    result = SafetyPolicyResult(
        decision=SafetyDecision.DENY,
        tool_name="test_tool",
        reason="Denied for testing.",
    )

    error = ToolAuthorizationDeniedError(result)

    assert isinstance(error, ToolAuthorizationError)
    assert isinstance(error, AgentExecutionError)


def test_authorization_error_rejects_invalid_result():
    with pytest.raises(TypeError):
        ToolAuthorizationError(object())


def test_authorizer_rejects_invalid_definition():
    authorizer = ToolAuthorizer(SafetyPolicyEngine())

    with pytest.raises(TypeError):
        authorizer.authorize(object())


def test_authorizer_rejects_invalid_context():
    authorizer = ToolAuthorizer(SafetyPolicyEngine())

    with pytest.raises(TypeError):
        authorizer.authorize(
            create_definition(),
            object(),
        )


def test_authorizer_passes_execution_context_to_policy():
    task_id = uuid4()
    context = ToolExecutionContext(task_id=task_id)
    authorizer = ToolAuthorizer(SafetyPolicyEngine())

    result = authorizer.authorize(
        create_definition(),
        context,
    )

    assert result.task_id == task_id


def test_authorizer_preserves_policy_engine_result():
    engine = create_policy_engine(PermissionLevel.ALLOWED)
    authorizer = ToolAuthorizer(engine)

    expected = engine.evaluate(create_definition())
    actual = authorizer.authorize(create_definition())

    assert actual == expected
