"""Configuration requirements for AI provider adapters."""

from __future__ import annotations

from dataclasses import dataclass

from seven.core.config.config_schema import AIConfig


@dataclass(frozen=True, slots=True)
class ProviderConfigurationRequirements:
    """Declare configuration requirements for a provider adapter."""

    requires_api_key: bool = True
    requires_base_url: bool = False

    def validate(
        self,
        config: AIConfig,
        api_key: str,
    ) -> None:
        """Validate configuration before constructing an adapter."""
        if not isinstance(config, AIConfig):
            raise TypeError("config must be an AIConfig instance.")

        if not isinstance(api_key, str):
            raise TypeError("API key must be a string.")

        if self.requires_api_key and not api_key.strip():
            raise ValueError("API key cannot be empty.")

        if self.requires_base_url and not config.api_base_url:
            raise ValueError(
                f"API base URL is missing for provider "
                f"'{config.provider}'."
            )