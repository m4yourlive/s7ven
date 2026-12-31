
"""Tests for Ollama model discovery."""

import httpx
import pytest

from seven.core.ai.discovery.ollama_discovery import (
    OllamaModelDiscovery,
)


@pytest.mark.asyncio
async def test_discover_returns_installed_models():
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"

        return httpx.Response(
            200,
            json={
                "models": [
                    {"name": "qwen3.5:4b"},
                    {"name": "llama3.2:latest"},
                ]
            },
        )

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://localhost:11434",
    )

    discovery = OllamaModelDiscovery(
        client_factory=lambda **kwargs: client
    )

    result = await discovery.discover()

    assert result.status == "available"
    assert result.provider == "ollama"
    assert result.source == "local"
    assert [model.id for model in result.models] == [
        "qwen3.5:4b",
        "llama3.2:latest",
    ]

    await client.aclose()


@pytest.mark.asyncio
async def test_discover_returns_empty_model_list():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": []})

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://localhost:11434",
    )

    discovery = OllamaModelDiscovery(
        client_factory=lambda **kwargs: client
    )

    result = await discovery.discover()

    assert result.status == "available"
    assert result.models == ()

    await client.aclose()


@pytest.mark.asyncio
async def test_discover_handles_connection_error():
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="http://localhost:11434",
    )

    discovery = OllamaModelDiscovery(
        client_factory=lambda **kwargs: client
    )

    result = await discovery.discover()

    assert result.status == "unavailable"
    assert result.models == ()
    assert "Could not connect" in result.error

    await client.aclose()


def test_discovery_rejects_invalid_base_url():
    with pytest.raises(ValueError, match="Invalid Ollama base URL"):
        OllamaModelDiscovery(base_url="invalid-url")


def test_discovery_rejects_invalid_timeout():
    with pytest.raises(ValueError, match="Timeout"):
        OllamaModelDiscovery(timeout=0)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "status", "metadata"),
    [
        ({"models": [
            {"name": " a ", "size": 0, "details": {"family": " qwen "}},
            {"name": "a"}, {"name": "b", "size": True, "details": []},
        ]}, "available", [("a", 0, "qwen"), ("b", None, None)]),
        ({"models": {}}, "error", []),
    ],
)
async def test_discovery_health_and_metadata(payload, status, metadata):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    discovery = OllamaModelDiscovery(
        client_factory=lambda **kwargs: httpx.AsyncClient(transport=transport, **kwargs)
    )
    result = await discovery.discover()
    assert result.status == status
    assert [(m.id, m.size_bytes, m.family) for m in result.models] == metadata


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("code", "payload", "expected"),
    [(200, {"version": "0.6"}, "available"), (200, {}, "error"), (503, {}, "unavailable")],
)
async def test_health_probes_only_the_version_endpoint(code, payload, expected):
    def respond(request):
        assert request.method == "GET"
        assert request.url.path == "/api/version"
        return httpx.Response(code, json=payload)

    discovery = OllamaModelDiscovery(
        client_factory=lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(respond), **kw)
    )
    assert (await discovery.check_health()).status == expected
