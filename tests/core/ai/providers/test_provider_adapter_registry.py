"""Tests for provider adapter factory registration and construction."""

from collections.abc import AsyncIterator

import pytest

from seven.core.ai.interfaces import AIProvider
from seven.core.ai.models import (
    GenerationRequest,
    GenerationResponse,
    ProviderCapabilities,
)
from seven.core.ai.providers.adapter_registry import (
    ProviderAdapterRegistry,
    create_default_provider_adapter_registry,
)
from seven.core.config.config_schema import AIConfig


class DummyProvider(AIProvider):
    def __init__(self, provider_name: str) -> None:
        self._name = provider_name

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities()

    async def generate(self, request: GenerationRequest) -> GenerationResponse:
        raise NotImplementedError

    async def stream(self, request: GenerationRequest) -> AsyncIterator[str]:
        if False:
            yield ""

    async def close(self) -> None:
        return None


def test_register_and_build_normalizes_provider_identifier() -> None:
    registry = ProviderAdapterRegistry()
    registry.register("  CUSTOM  ", lambda config, api_key: DummyProvider("custom"))

    provider = registry.build(
        AIConfig(provider="Custom", model="custom-model"),
        "test-api-key",
    )

    assert provider.name == "custom"
    assert registry.list_adapters() == ("custom",)


def test_duplicate_adapter_registration_is_rejected() -> None:
    registry = ProviderAdapterRegistry()
    factory = lambda config, api_key: DummyProvider("custom")
    registry.register("custom", factory)

    with pytest.raises(ValueError, match="already registered"):
        registry.register("CUSTOM", factory)


def test_fallback_adapter_handles_unknown_provider() -> None:
    registry = ProviderAdapterRegistry()
    registry.register_fallback(
        lambda config, api_key: DummyProvider(config.provider.casefold())
    )

    assert registry.supports("my-provider") is True
    provider = registry.build(
        AIConfig(provider="My-Provider", model="model-a"),
        "test-api-key",
    )
    assert provider.name == "my-provider"


def test_build_rejects_factory_returning_wrong_provider_name() -> None:
    registry = ProviderAdapterRegistry()
    registry.register("configured", lambda config, api_key: DummyProvider("other"))

    with pytest.raises(ValueError, match="does not match"):
        registry.build(
            AIConfig(provider="configured", model="model-a"),
            "test-api-key",
        )


def test_build_rejects_missing_api_key() -> None:
    registry = create_default_provider_adapter_registry()

    with pytest.raises(ValueError, match="API key cannot be empty"):
        registry.build(
            AIConfig(provider="openai", model="gpt-4o-mini"),
            " ",
        )


def test_default_registry_keeps_openai_and_compatible_fallback() -> None:
    registry = create_default_provider_adapter_registry()

    assert registry.supports("openai") is True
    assert registry.supports("gemini") is True
    assert registry.supports("grok") is True
    assert registry.supports("custom-provider") is True


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["openai", "private-gateway"])
async def test_configured_endpoint_and_provider_lifecycle(name):
    registry = create_default_provider_adapter_registry()
    endpoint = "https://gateway.example.test/custom/v1"
    provider = registry.build(
        AIConfig(provider=name, model="private-model", api_base_url=endpoint),
        "offline-test-key",
    )
    assert provider.name == name
    assert str(provider._client.base_url).rstrip("/") == endpoint
    assert not provider.is_closed
    await provider.close()
    await provider.close()
    assert provider.is_closed
