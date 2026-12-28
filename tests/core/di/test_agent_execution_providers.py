
"""Tests for autonomous agent execution dependency providers."""

from dependency_injector import providers

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.di.container import SevenContainer


def test_agent_security_dependencies_are_singletons() -> None:
    container = SevenContainer()

    policy = container.safety_policy_engine()
    authorizer = container.tool_authorizer()
    confirmation_manager = container.confirmation_manager()

    assert isinstance(policy, SafetyPolicyEngine)
    assert isinstance(authorizer, ToolAuthorizer)
    assert isinstance(confirmation_manager, ConfirmationManager)

    assert container.safety_policy_engine() is policy
    assert container.tool_authorizer() is authorizer
    assert container.confirmation_manager() is confirmation_manager

    assert authorizer.policy_engine is policy


def test_tool_execution_dependencies_are_singletons() -> None:
    container = SevenContainer()

    # Keep this test independent from logger and application configuration.
    container.event_bus.override(providers.Object(None))

    registry = container.tool_registry()
    execution_engine = container.tool_execution_engine()

    assert isinstance(registry, ToolRegistry)
    assert isinstance(execution_engine, ToolExecutionEngine)

    assert container.tool_registry() is registry
    assert container.tool_execution_engine() is execution_engine
    assert execution_engine._registry is registry


def test_reasoning_engine_uses_factory_provider() -> None:
    container = SevenContainer()

    assert isinstance(
        container.reasoning_engine,
        providers.Factory,
    )
