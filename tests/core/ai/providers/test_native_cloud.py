"""Offline HTTP contracts for the default cloud adapter registry."""

from unittest.mock import AsyncMock

import httpx
import pytest

from seven.core.ai.exceptions import AIAuthenticationError, AIRateLimitError
from seven.core.ai.models import AIMessage, GenerationRequest, MessageRole
from seven.core.ai.providers.adapter_registry import (
    create_default_provider_adapter_registry,
)
from seven.core.ai.providers.openai_compatible_provider import OpenAICompatibleProvider
from seven.core.config.config_schema import AIConfig


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "model_path", "chat_path", "metadata", "completion"),
    [
        (
            "gemini",
            "/v1beta/models/demo",
            "/v1beta/models/demo:generateContent",
            {"name": "models/demo"},
            {"candidates": [{"content": {"parts": [{"text": "Hello"}]}}]},
        ),
        (
            "grok",
            "/v1/models/demo",
            "/v1/responses",
            {"id": "demo"},
            {
                "status": "completed",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": "Hello"}],
                    },
                ],
            },
        ),
    ],
)
async def test_native_protocol_and_retry(
    monkeypatch, name, model_path, chat_path, metadata, completion
):
    counts = {"GET": 0, "POST": 0}

    def handle(request):
        counts[request.method] += 1
        if name == "gemini":
            assert request.headers["x-goog-api-key"] == "offline-key"
        else:
            assert request.headers["authorization"] == "Bearer offline-key"
        if request.method == "GET":
            assert request.url.path == model_path
            if counts["GET"] == 1:
                return httpx.Response(503)
            if counts["GET"] == 3:
                return httpx.Response(403, text="offline-key")
            return httpx.Response(200, json=metadata)
        assert request.url.path == chat_path
        if counts["POST"] > 1:
            return httpx.Response(429)
        return httpx.Response(200, json=completion)

    client_type = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_type(transport=httpx.MockTransport(handle), **kwargs),
    )
    provider = create_default_provider_adapter_registry().build(
        AIConfig(provider=name, model="demo"), "offline-key"
    )
    try:
        await provider.validate_connection()
        with pytest.raises(AIAuthenticationError) as exc:
            await provider.validate_connection()
        assert "offline-key" not in str(exc.value)
        request = GenerationRequest((AIMessage(MessageRole.USER, "Hi"),), "demo")
        assert (await provider.generate(request)).content == "Hello"
        with pytest.raises(AIRateLimitError):
            await provider.generate(request)
        assert counts == {"GET": 3, "POST": 2}
    finally:
        await provider.close()
    assert provider.is_closed


@pytest.mark.asyncio
async def test_openai_probe_and_custom_gateway_compatibility():
    registry = create_default_provider_adapter_registry()
    provider = registry.build(AIConfig(provider="openai", model="demo"), "offline-key")
    gateway = registry.build(
        AIConfig(
            provider="gemini", model="demo", api_base_url="https://example.test/v1"
        ),
        "offline-key",
    )
    try:
        assert isinstance(gateway, OpenAICompatibleProvider)
        provider._client.models.retrieve = AsyncMock()
        await provider.validate_connection()
        provider._client.models.retrieve.assert_awaited_once_with("demo")
    finally:
        await provider.close()
        await gateway.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "path", "event"),
    [
        (
            "gemini",
            "/v1beta/models/demo:streamGenerateContent",
            '{"candidates":[{"content":{"parts":[{"text":"Hi"}]}}]}',
        ),
        ("grok", "/v1/responses", '{"type":"response.output_text.delta","delta":"Hi"}'),
    ],
)
async def test_native_stream(monkeypatch, name, path, event):
    def handle(request):
        assert request.url.path == path
        if name == "gemini":
            assert request.url.params["alt"] == "sse"
        else:
            assert b'"stream":true' in request.content
        return httpx.Response(200, text=f"data: {event}\n\ndata: [DONE]\n\n")

    client_type = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: client_type(transport=httpx.MockTransport(handle), **kwargs),
    )
    provider = create_default_provider_adapter_registry().build(
        AIConfig(provider=name, model="demo"), "offline-key"
    )
    try:
        request = GenerationRequest((AIMessage(MessageRole.USER, "Hi"),), "demo")
        assert [chunk async for chunk in provider.stream(request)] == ["Hi"]
    finally:
        await provider.close()
