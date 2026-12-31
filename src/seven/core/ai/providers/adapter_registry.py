"""Registry for constructing AI provider adapters from configuration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from seven.core.ai.interfaces import AIProvider
from seven.core.ai.models import ProviderCapabilities
from seven.core.ai.providers.configuration_requirements import (
    ProviderConfigurationRequirements,
)
from seven.core.ai.providers.openai_compatible_provider import (
    OpenAICompatibleProvider,
)
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.config.config_schema import AIConfig


ProviderAdapterFactory = Callable[[AIConfig, str], AIProvider]


@dataclass(frozen=True, slots=True)
class ProviderAdapterRegistration:
    """Associate an adapter factory with configuration requirements."""

    factory: ProviderAdapterFactory
    requirements: ProviderConfigurationRequirements


class ProviderAdapterRegistry:
    """Resolve provider identifiers to factories for concrete adapters.

    This registry owns adapter construction, not live provider instances.
    ``ProviderRegistry`` remains responsible for instances managed by
    ``AIEngine``.
    """

    def __init__(self) -> None:
        self._factories: dict[str, ProviderAdapterRegistration] = {}
        self._fallback_factory: ProviderAdapterRegistration | None = None

    @staticmethod
    def _normalize_name(name: str) -> str:
        if not isinstance(name, str):
            raise TypeError("Provider name must be a string.")

        normalized = name.strip().casefold()

        if not normalized:
            raise ValueError("Provider name cannot be empty.")

        return normalized

    @staticmethod
    def _create_registration(
        factory: ProviderAdapterFactory,
        requirements: ProviderConfigurationRequirements | None,
    ) -> ProviderAdapterRegistration:
        if not callable(factory):
            raise TypeError("Provider adapter factory must be callable.")

        if requirements is None:
            requirements = ProviderConfigurationRequirements()

        if not isinstance(
            requirements,
            ProviderConfigurationRequirements,
        ):
            raise TypeError(
                "Requirements must be "
                "ProviderConfigurationRequirements."
            )

        return ProviderAdapterRegistration(
            factory=factory,
            requirements=requirements,
        )

    def register(
        self,
        provider_name: str,
        factory: ProviderAdapterFactory,
        *,
        requirements: ProviderConfigurationRequirements | None = None,
    ) -> None:
        """Register a factory for one provider identifier."""
        name = self._normalize_name(provider_name)

        registration = self._create_registration(
            factory,
            requirements,
        )

        if name in self._factories:
            raise ValueError(
                f"Provider adapter '{name}' is already registered."
            )

        self._factories[name] = registration

    def register_fallback(
        self,
        factory: ProviderAdapterFactory,
        *,
        requirements: ProviderConfigurationRequirements | None = None,
    ) -> None:
        """Register the adapter used for unknown API providers."""
        if not callable(factory):
            raise TypeError("Fallback adapter factory must be callable.")

        if self._fallback_factory is not None:
            raise ValueError(
                "A fallback provider adapter is already registered."
            )

        self._fallback_factory = self._create_registration(
            factory,
            requirements,
        )

    def supports(self, provider_name: str) -> bool:
        """Return whether a provider has an exact or fallback adapter."""
        name = self._normalize_name(provider_name)

        return (
            name in self._factories
            or self._fallback_factory is not None
        )

    def list_adapters(self) -> tuple[str, ...]:
        """Return explicitly registered provider identifiers."""
        return tuple(self._factories)

    def _resolve_registration(
        self,
        provider_name: str,
    ) -> ProviderAdapterRegistration:
        name = self._normalize_name(provider_name)

        registration = self._factories.get(
            name,
            self._fallback_factory,
        )

        if registration is None:
            raise ValueError(
                f"No provider adapter is registered for '{name}'."
            )

        return registration

    def get_requirements(
        self,
        provider_name: str,
    ) -> ProviderConfigurationRequirements:
        """Return configuration requirements for a provider."""
        return self._resolve_registration(
            provider_name,
        ).requirements

    def validate_configuration(
        self,
        config: AIConfig,
        api_key: str,
    ) -> None:
        """Validate configuration without constructing an adapter."""
        if not isinstance(config, AIConfig):
            raise TypeError("config must be an AIConfig instance.")

        requirements = self.get_requirements(config.provider)
        requirements.validate(config, api_key)

    def build(
        self,
        config: AIConfig,
        api_key: str,
    ) -> AIProvider:
        """Construct and validate the adapter selected by config."""
        if not isinstance(config, AIConfig):
            raise TypeError("config must be an AIConfig instance.")

        provider_name = self._normalize_name(config.provider)
        registration = self._resolve_registration(provider_name)

        registration.requirements.validate(config, api_key)

        provider = registration.factory(
            config,
            api_key.strip(),
        )

        if not isinstance(provider, AIProvider):
            raise TypeError(
                "Provider adapter factory must return AIProvider."
            )

        if self._normalize_name(provider.name) != provider_name:
            raise ValueError(
                "Provider adapter name does not match "
                "the configured provider."
            )

        if not isinstance(
            provider.capabilities,
            ProviderCapabilities,
        ):
            raise TypeError(
                "Provider adapter capabilities must be "
                "ProviderCapabilities."
            )

        return provider


def _build_openai(
    config: AIConfig,
    api_key: str,
) -> AIProvider:
    return OpenAIProvider(
        api_key=api_key,
        model=config.model,
        base_url=config.api_base_url,
        timeout=config.request_timeout,
    )


def _build_openai_compatible(
    config: AIConfig,
    api_key: str,
) -> AIProvider:
    if not config.api_base_url:
        raise ValueError(
            f"API base URL is missing for provider "
            f"'{config.provider}'."
        )

    return OpenAICompatibleProvider(
        api_key=api_key,
        provider_name=config.provider,
        base_url=config.api_base_url,
        model=config.model,
        timeout=config.request_timeout,
    )


def _build_native(provider_type):
    def build(config: AIConfig, api_key: str) -> AIProvider:
        if config.api_base_url:
            return _build_openai_compatible(config, api_key)
        return provider_type(api_key, config.model, config.request_timeout)
    return build


def create_default_provider_adapter_registry() -> ProviderAdapterRegistry:
    """Create the backward-compatible default API adapter registry."""
    registry = ProviderAdapterRegistry()

    registry.register(
        "openai",
        _build_openai,
        requirements=ProviderConfigurationRequirements(
            requires_api_key=True,
            requires_base_url=False,
        ),
    )

    from seven.core.ai.providers.native_cloud import GeminiProvider, GrokProvider, XAIProvider

    registry.register("gemini", _build_native(GeminiProvider))
    registry.register("grok", _build_native(GrokProvider))
    registry.register("xai", _build_native(XAIProvider))

    registry.register_fallback(
        _build_openai_compatible,
        requirements=ProviderConfigurationRequirements(
            requires_api_key=True,
            requires_base_url=True,
        ),
    )

    return registry