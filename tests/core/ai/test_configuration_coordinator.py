
"""Tests for transactional AI configuration coordination."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from seven.core.ai.configuration_coordinator import (
    AIConfigurationCoordinator,
)
from seven.core.ai.engine import AIEngine
from seven.core.ai.exceptions import AIConfigurationError
from seven.core.ai.interfaces.local_runtime import LocalModelRuntime
from seven.core.ai.models import GenerationRequest, GenerationResponse
from seven.core.ai.providers.local_ai_provider import LocalAIProvider
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.ai.request_factory import GenerationRequestFactory
from seven.core.ai.prompts import DEFAULT_PROMPTS, PromptManager
from seven.core.ai.runtimes import LocalRuntimeFactory
from seven.core.config import AppConfig, ConfigurationManager
from seven.core.config.config_schema import AIConfig
from seven.core.config import CredentialStore

class FakeLocalRuntime(LocalModelRuntime):
    """Provide a lightweight local runtime for coordinator tests."""

    @property
    def runtime_name(self) -> str:
        return "test-runtime"

    async def generate(
        self,
        generation_request: GenerationRequest,
    ) -> GenerationResponse:
        raise NotImplementedError

    async def stream(
        self,
        generation_request: GenerationRequest,
    ) -> AsyncIterator[str]:
        if False:
            yield ""

    async def close(self) -> None:
        return None


@pytest.fixture
def configuration_environment(tmp_path: Path):
    """Create an isolated configuration environment."""

    config_path = tmp_path / "app.yaml"

    config_path.write_text(
        """
ai:
  mode: api
  provider: openai
  model: gpt-4o-mini
  api_key: test-api-key
""",
        encoding="utf-8",
    )

    config_manager = ConfigurationManager(
        config_path=config_path,
        schema=AppConfig,
    )

    config_manager.load()

    runtime_factory = LocalRuntimeFactory()
    runtime_factory.register(
        "test-runtime",
        lambda config: FakeLocalRuntime(),
    )

    return {
        "config_path": config_path,
        "config_manager": config_manager,
        "runtime_factory": runtime_factory,
    }


@pytest.fixture
def coordinator_components(configuration_environment):
    """Build the coordinator and its dependencies."""

    config_manager = configuration_environment["config_manager"]
    runtime_factory = configuration_environment["runtime_factory"]

    initial_provider = OpenAIProvider(
        api_key="test-api-key",
        model="gpt-4o-mini",
    )

    engine = AIEngine(initial_provider)

    request_factory = GenerationRequestFactory(
        config=config_manager.config.ai,
        prompt_manager=PromptManager(DEFAULT_PROMPTS),
    )

    coordinator = AIConfigurationCoordinator(
        config_manager=config_manager,
        engine=engine,
        request_factory=request_factory,
        local_runtime_factory=runtime_factory,
    )

    return {
        **configuration_environment,
        "engine": engine,
        "initial_provider": initial_provider,
        "request_factory": request_factory,
        "coordinator": coordinator,
    }


def write_configuration(
    config_path: Path,
    content: str,
) -> None:
    """Replace the application configuration file."""

    config_path.write_text(
        content,
        encoding="utf-8",
    )


@pytest.mark.asyncio
async def test_reload_switches_from_api_to_local(
    coordinator_components,
):
    components = coordinator_components

    write_configuration(
        components["config_path"],
        """
ai:
  mode: local
  provider: openai
  model: gpt-4o-mini
  local_runtime: test-runtime
  local_model: test-model
""",
    )

    provider = await components["coordinator"].reload()

    assert isinstance(provider, LocalAIProvider)
    assert components["engine"].provider is provider

    assert components["config_manager"].config.ai.mode == "local"
    assert components["request_factory"].config.mode == "local"


@pytest.mark.asyncio
async def test_reload_switches_from_local_to_api(
    coordinator_components,
):
    components = coordinator_components

    write_configuration(
        components["config_path"],
        """
ai:
  mode: local
  provider: openai
  local_runtime: test-runtime
  local_model: test-model
""",
    )

    local_provider = await components["coordinator"].reload()

    assert isinstance(local_provider, LocalAIProvider)

    write_configuration(
        components["config_path"],
        """
ai:
  mode: api
  provider: openai
  model: gpt-4o-mini
  api_key: updated-api-key
""",
    )

    api_provider = await components["coordinator"].reload()

    assert isinstance(api_provider, OpenAIProvider)
    assert api_provider is components["engine"].provider
    assert api_provider is not local_provider

    assert components["config_manager"].config.ai.mode == "api"
    assert components["request_factory"].config.mode == "api"


@pytest.mark.asyncio
async def test_invalid_configuration_preserves_active_provider(
    coordinator_components,
    monkeypatch,
):
    components = coordinator_components

    original_provider = components["engine"].provider
    original_config = components["config_manager"].config.ai
    original_request_config = components["request_factory"].config

    monkeypatch.setenv("SEVEN_AI__API_KEY", "")

    write_configuration(
        components["config_path"],
        """
ai:
  mode: api
  provider: openai
  model: gpt-4o-mini
""",
    )

    with pytest.raises(AIConfigurationError):
        await components["coordinator"].reload()

    assert components["engine"].provider is original_provider
    assert components["config_manager"].config.ai == original_config
    assert components["request_factory"].config is original_request_config

@pytest.mark.asyncio
async def test_failed_candidate_commit_preserves_active_state(
    coordinator_components,
    monkeypatch,
):
    components = coordinator_components

    original_provider = components["engine"].provider
    original_config = components["config_manager"].config.ai
    original_request_config = components["request_factory"].config

    write_configuration(
        components["config_path"],
        """
ai:
  mode: local
  provider: openai
  local_runtime: test-runtime
  local_model: test-model
""",
    )

    def fail_commit(candidate):
        raise RuntimeError("Simulated configuration commit failure")

    monkeypatch.setattr(
        components["config_manager"],
        "commit_candidate",
        fail_commit,
    )

    with pytest.raises(RuntimeError, match="commit failure"):
        await components["coordinator"].reload()

    assert components["engine"].provider is original_provider
    assert components["config_manager"].config.ai == original_config
    assert components["request_factory"].config is original_request_config


@pytest.mark.asyncio
async def test_reload_rejects_closed_engine(
    coordinator_components,
):
    components = coordinator_components

    await components["engine"].close()

    with pytest.raises(AIConfigurationError, match="engine is closed"):
        await components["coordinator"].reload()


def test_coordinator_exposes_dependencies(
    coordinator_components,
):
    components = coordinator_components
    coordinator = components["coordinator"]

    assert coordinator.config_manager is components["config_manager"]
    assert coordinator.engine is components["engine"]
    assert coordinator.request_factory is components["request_factory"]
    assert coordinator.active_provider is components["initial_provider"]

@pytest.mark.asyncio
async def test_reload_uses_stored_api_key(
    coordinator_components,
    monkeypatch,
):
    components = coordinator_components
    monkeypatch.setenv("SEVEN_AI__API_KEY", "")

    write_configuration(
        components["config_path"],
        """
ai:
  mode: api
  provider: openai
  model: gpt-4o-mini
""",
    )

    store = CredentialStore()
    calls = []

    def get_api_key(provider: str) -> str:
        calls.append(provider)
        return "test-keyring-key"

    monkeypatch.setattr(store, "get_api_key", get_api_key)

    coordinator = AIConfigurationCoordinator(
        config_manager=components["config_manager"],
        engine=components["engine"],
        request_factory=components["request_factory"],
        local_runtime_factory=components["runtime_factory"],
        credential_store=store,
    )

    provider = await coordinator.reload()

    assert isinstance(provider, OpenAIProvider)
    assert components["engine"].provider is provider
    assert calls == ["openai"]


@pytest.mark.asyncio
async def test_local_reload_does_not_read_credentials(
    coordinator_components,
    monkeypatch,
):
    components = coordinator_components

    write_configuration(
        components["config_path"],
        """
ai:
  mode: local
  local_runtime: test-runtime
  local_model: test-model
""",
    )

    store = CredentialStore()

    def unexpected_read(provider: str) -> str:
        pytest.fail("Local mode must not read credentials.")

    monkeypatch.setattr(store, "get_api_key", unexpected_read)

    coordinator = AIConfigurationCoordinator(
        config_manager=components["config_manager"],
        engine=components["engine"],
        request_factory=components["request_factory"],
        local_runtime_factory=components["runtime_factory"],
        credential_store=store,
    )

    provider = await coordinator.reload()

    assert isinstance(provider, LocalAIProvider)
    assert components["engine"].provider is provider


@pytest.mark.asyncio
async def test_update_settings_persists_and_switches_provider(
    coordinator_components,
):
    components = coordinator_components

    provider = await components["coordinator"].update_settings({
        "mode": "local",
        "local_runtime": "test-runtime",
        "local_model": "updated-model",
    })

    assert isinstance(provider, LocalAIProvider)
    assert components["engine"].provider is provider

    assert components["config_manager"].config.ai.mode == "local"
    assert components["config_manager"].config.ai.local_model == (
        "updated-model"
    )
    assert components["request_factory"].config.local_model == (
        "updated-model"
    )

    saved_config = components["config_path"].read_text(
        encoding="utf-8"
    )

    assert "updated-model" in saved_config


@pytest.mark.asyncio
async def test_failed_update_settings_preserves_yaml_and_active_state(
    coordinator_components,
):
    components = coordinator_components

    original_yaml = components["config_path"].read_text(
        encoding="utf-8"
    )
    original_provider = components["engine"].provider
    original_config = components["config_manager"].config.ai
    original_request_config = components["request_factory"].config

    with pytest.raises(AIConfigurationError):
        await components["coordinator"].update_settings({
            "mode": "local",
            "local_runtime": "missing-runtime",
            "local_model": "test-model",
        })

    assert components["config_path"].read_text(
        encoding="utf-8"
    ) == original_yaml

    assert components["engine"].provider is original_provider
    assert components["config_manager"].config.ai == original_config
    assert components["request_factory"].config is original_request_config


@pytest.mark.asyncio
async def test_failed_update_settings_rolls_back_yaml_and_credentials(
    coordinator_components,
    monkeypatch,
):
    components = coordinator_components
    config_manager = components["config_manager"]

    store = CredentialStore()
    store.set_api_key("openai", "original-api-key")

    coordinator = AIConfigurationCoordinator(
        config_manager=config_manager,
        engine=components["engine"],
        request_factory=components["request_factory"],
        local_runtime_factory=components["runtime_factory"],
        credential_store=store,
    )

    original_yaml = components["config_path"].read_bytes()
    original_provider = components["engine"].provider
    original_config = config_manager.config
    original_request_config = components["request_factory"].config

    def fail_commit(candidate):
        raise RuntimeError("Simulated commit failure")

    monkeypatch.setattr(
        config_manager,
        "commit_candidate",
        fail_commit,
    )

    with pytest.raises(RuntimeError, match="commit failure"):
        await coordinator.update_settings(
            {
                "mode": "api",
                "provider": "openai",
                "model": "gpt-4o-mini",
            },
            api_key="replacement-api-key",
        )

    assert components["config_path"].read_bytes() == original_yaml
    assert store.get_api_key("openai") == "original-api-key"
    assert components["engine"].provider is original_provider
    assert config_manager.config is original_config
    assert components["request_factory"].config is original_request_config


@pytest.mark.asyncio
async def test_connection_uses_draft_without_persisting(coordinator_components, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    parts = coordinator_components
    coordinator = parts["coordinator"]
    old_yaml = parts["config_path"].read_bytes()
    probe = Mock(validate_connection=AsyncMock(), close=AsyncMock())
    build = Mock(return_value=probe)
    monkeypatch.setattr(coordinator._provider_adapter_registry, "build", build)
    try:
        await coordinator.test_connection({"provider": "gemini", "model": "demo"}, "draft-key")
        config, key = build.call_args.args
        assert (config.provider, config.model, key) == ("gemini", "demo", "draft-key")
        probe.validate_connection.assert_awaited_once()
        probe.close.assert_awaited_once()
        assert parts["config_path"].read_bytes() == old_yaml
        assert parts["engine"].provider is parts["initial_provider"]
        with pytest.raises(AIConfigurationError, match="Enter an API key"):
            await coordinator.test_connection({"api_base_url": "https://example.test/v1"})
        build.assert_called_once()
    finally:
        await parts["engine"].close()


@pytest.mark.asyncio
async def test_new_key_replaces_legacy_yaml_key(coordinator_components, monkeypatch):
    from unittest.mock import Mock

    parts = coordinator_components
    coordinator = parts["coordinator"]
    keys = {}
    store = Mock()
    store.get_api_key.side_effect = keys.get
    store.set_api_key.side_effect = keys.__setitem__
    monkeypatch.setattr(coordinator, "_credential_store", store)
    try:
        provider = await coordinator.update_settings({"provider": "gemini"}, "new-offline-key")
        assert provider.name == "gemini"
        assert keys == {"gemini": "new-offline-key"}
        assert "api_key" not in parts["config_path"].read_text()
        assert parts["config_manager"].prepare_reload().config.ai.api_key is None
    finally:
        await parts["engine"].close()


@pytest.mark.asyncio
async def test_personality_persists_and_applies_to_conversation_requests(coordinator_components):
    from seven.core.ai.models import AIMessage, MessageRole
    from seven.core.ai.prompts import SEVEN_SYSTEM_PROMPT
    from seven.gui.bridge import FrontendBridge

    parts = coordinator_components
    coordinator = parts["coordinator"]
    factory = parts["request_factory"]
    messages = (AIMessage(role=MessageRole.USER, content="Explain the plan."),)
    preferences = {
        "personality_preset": "analytical",
        "assistant_name": "  Atlas  ",
        "response_style": "concise",
        "custom_instructions": "Prefer metric units.",
    }
    try:
        assert factory.build(messages).messages[0].content == SEVEN_SYSTEM_PROMPT.content
        await coordinator.update_settings(preferences)
        config = parts["config_manager"].prepare_reload().config.ai
        assert config.assistant_name == "Atlas"
        assert config.personality_preset == "analytical"
        assert config.response_style == "concise"
        assert config.custom_instructions == "Prefer metric units."
        bridge = FrontendBridge(config_manager_provider=lambda: parts["config_manager"])
        assert bridge.get_ai_settings()["custom_instructions"] == "Prefer metric units."

        request = factory.build(messages)
        prompt = request.messages[0].content
        assert prompt.startswith(SEVEN_SYSTEM_PROMPT.content)
        assert "tool approval requirements take precedence" in prompt
        assert "distinguish evidence from inference" in prompt
        assert "Keep replies brief" in prompt
        assert '"display_name": "Atlas"' in prompt
        assert "Prefer metric units." in prompt
        assert request.messages[1:] == messages

        with pytest.raises(AIConfigurationError):
            await coordinator.update_settings({"custom_instructions": "x" * 2001})
        assert factory.build(messages).messages[0].content == prompt

        await coordinator.update_settings({
            "personality_preset": "default",
            "assistant_name": "",
            "response_style": "adaptive",
            "custom_instructions": "",
        })
        assert factory.build(messages).messages[0].content == SEVEN_SYSTEM_PROMPT.content
    finally:
        await parts["engine"].close()


@pytest.mark.asyncio
@pytest.mark.parametrize("fail_commit", [False, True])
async def test_remove_key_detaches_cloud_and_preserves_other_providers(
    coordinator_components, monkeypatch, fail_commit
):
    from unittest.mock import Mock

    from seven.core.ai.providers import ProviderRegistry

    parts = coordinator_components
    coordinator = parts["coordinator"]
    config_manager = parts["config_manager"]
    old_provider = parts["initial_provider"]
    engine = parts["engine"]
    registry = ProviderRegistry()
    registry.register(old_provider)
    monkeypatch.setattr(engine, "_provider_registry", registry)
    await coordinator.update_settings({"local_runtime": "test-runtime"})
    cloud = engine.provider
    original_yaml = parts["config_path"].read_bytes()
    keys = {"openai": "offline-key", "gemini": "other-key"}
    store = Mock()
    store.get_api_key.side_effect = keys.get
    store.set_api_key.side_effect = keys.__setitem__
    store.delete_api_key.side_effect = keys.__delitem__
    monkeypatch.setattr(coordinator, "_credential_store", store)
    if fail_commit:
        def reject(candidate):
            raise RuntimeError("commit failed")

        monkeypatch.setattr(config_manager, "commit_candidate", reject)
    try:
        if fail_commit:
            with pytest.raises(RuntimeError, match="commit failed"):
                await coordinator.delete_api_key()
            assert registry.get("openai") is cloud
            assert engine.provider is cloud
            assert keys == {"openai": "offline-key", "gemini": "other-key"}
            assert parts["config_path"].read_bytes() == original_yaml
        else:
            await coordinator.delete_api_key()
            assert isinstance(engine.provider, LocalAIProvider)
            assert cloud.is_closed
            assert not registry.has_provider("openai")
            assert config_manager.prepare_reload().config.ai.api_key is None
            assert keys == {"gemini": "other-key"}
    finally:
        await engine.close()
