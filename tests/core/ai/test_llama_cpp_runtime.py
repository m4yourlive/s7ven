"""Offline contract tests for llama-server through the application's runtime factory."""

import json

import httpx
import pytest
from openai import AsyncOpenAI

from seven.core.ai.exceptions import AIProviderUnavailableError
from seven.core.ai.models import AIMessage, GenerationRequest, MessageRole
from seven.core.ai.providers import openai_provider
from seven.core.config.config_schema import AIConfig
from seven.core.di.container import create_local_runtime_factory


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("settings", "url"),
    [
        ({}, "http://localhost:8080/v1/chat/completions"),
        (
            {"local_base_url": "http://localhost:8181/models/v1/"},
            "http://localhost:8181/models/v1/chat/completions",
        ),
    ],
)
async def test_llama_server_chat_stream_and_close(monkeypatch, settings, url):
    def respond(request):
        assert str(request.url) == url
        assert request.method == "POST"
        body = json.loads(request.content)
        assert body["model"] == "local-model"
        assert body["messages"] == [{"role": "user", "content": "Hello"}]
        if body.get("stream"):
            chunk = {"choices": [{"index": 0, "delta": {"content": "Hello!"}}]}
            return httpx.Response(
                200,
                headers={"Content-Type": "text/event-stream"},
                text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n",
            )
        return httpx.Response(
            200,
            json={
                "model": "local-model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "Hello!"},
                    }
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(
        openai_provider,
        "AsyncOpenAI",
        lambda **kwargs: AsyncOpenAI(http_client=client, **kwargs),
    )
    config = AIConfig(
        mode="local", local_runtime="llama.cpp", local_model="local-model", **settings
    )
    provider = create_local_runtime_factory().create_provider(config)
    request = GenerationRequest(
        messages=(AIMessage(role=MessageRole.USER, content="Hello"),),
        model=config.local_model,
    )
    try:
        assert (await provider.generate(request)).content == "Hello!"
        assert [chunk async for chunk in provider.stream(request)] == ["Hello!"]
    finally:
        await provider.close()
    await provider.close()
    assert client.is_closed
    with pytest.raises(AIProviderUnavailableError):
        await provider.generate(request)
