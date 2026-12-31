"""Model capabilities and request gating."""

from unittest.mock import AsyncMock

import pytest

from seven.core.ai.engine import AIEngine
from seven.core.ai.exceptions import AIProviderCapabilityError
from seven.core.ai.models import (
    AIMessage,
    FunctionDefinition,
    GenerationRequest,
    MessageRole,
    ProviderCapabilities,
)
from seven.core.ai.providers.openai_provider import OpenAIProvider


def test_unimplemented_modalities_and_unknown_context_are_unadvertised():
    capabilities = ProviderCapabilities()
    assert not capabilities.supports_vision
    assert not capabilities.supports_audio
    assert not capabilities.supports_embeddings
    assert not capabilities.supports_structured_output
    assert capabilities.context_window_tokens is None
    with pytest.raises(ValueError):
        ProviderCapabilities(context_window_tokens=True)


@pytest.mark.asyncio
async def test_model_capability_gate_uses_request_model():
    provider = OpenAIProvider(api_key="offline-key", model="gpt-4o-mini")
    engine = AIEngine(provider)
    provider._client.chat.completions.create = AsyncMock()
    try:
        assert engine.capabilities_for_model("gpt-4o-mini").context_window_tokens == 128_000
        assert not engine.capabilities_for_model("gpt-3.5-turbo-0301").supports_function_calling
        request = GenerationRequest(
            messages=(AIMessage(role=MessageRole.USER, content="Hi"),),
            model="gpt-3.5-turbo-0301",
            tools=(FunctionDefinition(name="lookup", description="Look up a value"),),
        )
        with pytest.raises(AIProviderCapabilityError):
            await engine.generate(request)
        with pytest.raises(AIProviderCapabilityError):
            async for _ in engine.stream_events(request):
                pytest.fail("Unsupported model emitted an event")
        provider._client.chat.completions.create.assert_not_called()
    finally:
        await engine.close()


@pytest.mark.asyncio
async def test_custom_gateway_does_not_inherit_official_model_metadata():
    provider = OpenAIProvider(api_key="offline-key", base_url="https://example.test/v1")
    try:
        assert provider.capabilities_for_model("gpt-4o-mini").context_window_tokens is None
    finally:
        await provider.close()
