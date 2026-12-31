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

    async def check_health(self) -> ProviderDiscoveryResult:
        """Probe the Ollama server without loading a model."""
        try:
            async with self._client_factory(
                base_url=self._base_url, timeout=httpx.Timeout(self._timeout),
            ) as client:
                response = await client.get("/api/version")
                response.raise_for_status()
                payload = response.json()
            version = payload.get("version") if isinstance(payload, dict) else None
            if not isinstance(version, str) or not version.strip():
                raise ValueError("Invalid version")
        except httpx.HTTPError:
            return ProviderDiscoveryResult(
                "ollama", "local", "unavailable", error="Ollama health check failed."
            )
        except ValueError:
            return ProviderDiscoveryResult(
                "ollama", "local", "error", error="Invalid Ollama version response."
            )
        return ProviderDiscoveryResult("ollama", "local", "available")

    async def discover(self) -> ProviderDiscoveryResult:
        """Retrieve installed models from the Ollama tags endpoint."""
        status = "unavailable"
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

            seen: set[str] = set()
            for item in raw_models:
                if not isinstance(item, dict):
                    continue

                model_name = item.get("name")

                if not isinstance(model_name, str) or not model_name.strip():
                    continue

                normalized_name = model_name.strip()

                if normalized_name in seen:
                    continue
                seen.add(normalized_name)
                size = item.get("size")
                details = item.get("details")
                family = details.get("family") if isinstance(details, dict) else None

                models.append(
                    DiscoveredModel(
                        id=normalized_name,
                        name=normalized_name,
                        provider="ollama",
                        source="local",
                        size_bytes=size if type(size) is int and size >= 0 else None,
                        family=family.strip() or None if isinstance(family, str) else None,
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

        except ValueError:
            status = "error"
            error = "Ollama returned an invalid model list."

        except httpx.TransportError:
            error = "Ollama discovery failed due to an invalid response or network error."

        except Exception:
            error = "An unexpected error occurred during Ollama discovery."

        return ProviderDiscoveryResult(
            provider="ollama",
            source="local",
            status=status,
            error=error,
        )