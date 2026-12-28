"""Discover locally installed models from an Ollama server."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlsplit

import httpx

from seven.core.ai.discovery.models import (
    DiscoveredModel,
    ProviderDiscoveryResult,
)


class OllamaModelDiscovery:
    """Retrieve installed models without modifying the active runtime."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        timeout: float = 10.0,
        client_factory: Callable[..., httpx.AsyncClient] | None = None,
    ) -> None:
        if not isinstance(base_url, str) or not base_url.strip():
            raise ValueError("Ollama base URL cannot be empty.")

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
        ):
            raise ValueError("Timeout must be greater than zero.")

        normalized_url = base_url.strip().rstrip("/")
        parsed_url = urlsplit(normalized_url)

        if (
            parsed_url.scheme not in {"http", "https"}
            or not parsed_url.netloc
        ):
            raise ValueError("Invalid Ollama base URL.")

        self._base_url = normalized_url
        self._timeout = float(timeout)
        self._client_factory = client_factory or httpx.AsyncClient

    async def discover(self) -> ProviderDiscoveryResult:
        """Retrieve installed models from the Ollama tags endpoint."""
        try:
            async with self._client_factory(
                base_url=self._base_url,
                timeout=httpx.Timeout(self._timeout),
            ) as client:
                response = await client.get("/api/tags")
                response.raise_for_status()
                payload = response.json()

            if not isinstance(payload, dict):
                raise ValueError("Invalid Ollama response.")

            raw_models = payload.get("models")

            if not isinstance(raw_models, list):
                raise ValueError("Ollama response has no valid model list.")

            models: list[DiscoveredModel] = []

            for item in raw_models:
                if not isinstance(item, dict):
                    continue

                model_name = item.get("name")

                if not isinstance(model_name, str) or not model_name.strip():
                    continue

                normalized_name = model_name.strip()

                models.append(
                    DiscoveredModel(
                        id=normalized_name,
                        name=normalized_name,
                        provider="ollama",
                        source="local",
                    )
                )

            return ProviderDiscoveryResult(
                provider="ollama",
                source="local",
                status="available",
                models=tuple(models),
            )

        except httpx.TimeoutException:
            error = "Connection to Ollama timed out."

        except httpx.ConnectError:
            error = "Could not connect to Ollama. Make sure it is running."

        except httpx.HTTPStatusError as exc:
            error = f"Ollama returned HTTP {exc.response.status_code}."

        except (httpx.TransportError, ValueError):
            error = "Ollama discovery failed due to an invalid response or network error."

        except Exception:
            error = "An unexpected error occurred during Ollama discovery."

        return ProviderDiscoveryResult(
            provider="ollama",
            source="local",
            status="unavailable",
            error=error,
        )