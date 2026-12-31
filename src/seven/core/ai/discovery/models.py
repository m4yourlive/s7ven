
"""Data models for AI provider and model discovery."""

from dataclasses import dataclass
from typing import Literal


DiscoveryStatus = Literal["available", "unavailable", "error"]


@dataclass(frozen=True, slots=True)
class DiscoveredModel:
    """Represent a model discovered from an AI provider."""

    id: str
    name: str
    provider: str
    source: Literal["local", "cloud"]
    size_bytes: int | None = None
    family: str | None = None


@dataclass(frozen=True, slots=True)
class ProviderDiscoveryResult:
    """Represent the result of discovering a provider."""

    provider: str
    source: Literal["local", "cloud"]
    status: DiscoveryStatus
    models: tuple[DiscoveredModel, ...] = ()
    error: str | None = None
