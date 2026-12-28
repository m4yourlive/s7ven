
"""Coordinate transactional AI configuration updates."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from typing import Any

import yaml

from seven.core.ai.engine import AIEngine
from seven.core.ai.exceptions import AIConfigurationError
from seven.core.ai.interfaces import AIProvider
from seven.core.ai.providers.openai_compatible_provider import (
    OpenAICompatibleProvider,
)
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.ai.request_factory import GenerationRequestFactory
from seven.core.ai.runtimes import LocalRuntimeFactory
from seven.core.config.config_manager import ConfigurationManager
from seven.core.config.config_schema import AIConfig
from seven.core.config.credential_store import CredentialStore


class AIConfigurationCoordinator:
    """Coordinate configuration reloads and provider replacement."""

    def __init__(
        self,
        config_manager: ConfigurationManager,
        engine: AIEngine,
        request_factory: GenerationRequestFactory,
        local_runtime_factory: LocalRuntimeFactory,
        credential_store: CredentialStore | None = None,
    ) -> None:
        if not isinstance(config_manager, ConfigurationManager):
            raise TypeError(
                "config_manager must be a ConfigurationManager."
            )
        if not isinstance(engine, AIEngine):
            raise TypeError("engine must be an AIEngine.")
        if not isinstance(request_factory, GenerationRequestFactory):
            raise TypeError(
                "request_factory must be a GenerationRequestFactory."
            )
        if not isinstance(local_runtime_factory, LocalRuntimeFactory):
            raise TypeError(
                "local_runtime_factory must be a LocalRuntimeFactory."
            )
        if credential_store is not None and not isinstance(
            credential_store,
            CredentialStore,
        ):
            raise TypeError(
                "credential_store must be a CredentialStore."
            )

        self._config_manager = config_manager
        self._engine = engine
        self._request_factory = request_factory
        self._local_runtime_factory = local_runtime_factory
        self._credential_store = credential_store
        self._lock = asyncio.Lock()

    @property
    def config_manager(self) -> ConfigurationManager:
        return self._config_manager

    @property
    def engine(self) -> AIEngine:
        return self._engine

    @property
    def request_factory(self) -> GenerationRequestFactory:
        return self._request_factory

    @property
    def active_provider(self) -> AIProvider:
        return self._engine.provider

    async def reload(self) -> AIProvider:
        """Prepare and activate configuration from disk."""

        async with self._lock:
            if self._engine.is_closed:
                raise AIConfigurationError(
                    "Cannot reload AI configuration: AI engine is closed."
                )

            candidate = self._config_manager.prepare_reload()
            ai_config = candidate.config.ai

            if not isinstance(ai_config, AIConfig):
                raise AIConfigurationError(
                    "Loaded AI configuration has an invalid type."
                )

            new_provider = self._build_provider(ai_config)

            try:
                self._engine._validate_provider(new_provider)
                previous_request_config = self._request_factory.config

                def commit_configuration() -> None:
                    self._request_factory.update_config(ai_config)
                    try:
                        self._config_manager.commit_candidate(candidate)
                    except BaseException:
                        self._request_factory.update_config(
                            previous_request_config
                        )
                        raise

                await self._engine.switch_provider_instance(
                    new_provider,
                    on_switch=commit_configuration,
                )

            except BaseException:
                if new_provider is not self._engine.provider:
                    try:
                        await new_provider.close()
                    except Exception:
                        pass
                raise

            return new_provider

    async def update_settings(
        self,
        updates: dict[str, Any],
        api_key: str | None = None,
    ) -> AIProvider:
        """Validate, persist, and activate updated AI settings."""

        if not isinstance(updates, dict):
            raise TypeError("updates must be a dictionary.")

        if "api_key" in updates:
            raise ValueError(
                "API keys must be passed through the api_key argument."
            )

        async with self._lock:
            if self._engine.is_closed:
                raise AIConfigurationError(
                    "Cannot update AI settings: AI engine is closed."
                )

            normalized_updates = deepcopy(updates)

            try:
                validated_data = self._config_manager.validate_ai_updates(
                    normalized_updates
                )
                ai_config = AIConfig.model_validate(validated_data)
            except Exception as exc:
                raise AIConfigurationError(
                    f"Invalid AI settings: {exc}"
                ) from exc

            if api_key is not None:
                if not isinstance(api_key, str) or not api_key.strip():
                    raise AIConfigurationError(
                        "API key cannot be empty."
                    )
                if self._credential_store is None:
                    raise AIConfigurationError(
                        "Credential storage is unavailable."
                    )

            provider_name = ai_config.provider.strip().casefold()
            mode = ai_config.mode.strip().casefold()

            previous_key = None
            key_changed = False

            if api_key is not None and mode == "api":
                try:
                    previous_key = (
                        self._credential_store.get_api_key(provider_name)
                    )
                    self._credential_store.set_api_key(
                        provider_name,
                        api_key.strip(),
                    )
                    key_changed = True
                except Exception:
                    raise AIConfigurationError(
                        "Failed to save provider credentials."
                    ) from None

            new_provider = None
            previous_yaml = None

            try:
                new_provider = self._build_provider(ai_config)
                self._engine._validate_provider(new_provider)

                previous_request_config = self._request_factory.config

                previous_yaml = (
                    self._config_manager.config_path.read_bytes()
                )

                self._config_manager.save_ai_configuration(
                    normalized_updates
                )

                candidate = self._config_manager.prepare_reload()
                committed_config = candidate.config.ai

                if not isinstance(committed_config, AIConfig):
                    raise AIConfigurationError(
                        "Saved AI configuration is invalid."
                    )

                def commit_configuration() -> None:
                    self._request_factory.update_config(committed_config)
                    try:
                        self._config_manager.commit_candidate(candidate)
                    except BaseException:
                        self._request_factory.update_config(
                            previous_request_config
                        )
                        raise

                await self._engine.switch_provider_instance(
                    new_provider,
                    on_switch=commit_configuration,
                )

            except BaseException:
                if previous_yaml is not None:
                    try:
                        temporary_path = (
                            self._config_manager.config_path.with_name(
                                f".{self._config_manager.config_path.name}.rollback"
                            )
                        )
                        temporary_path.write_bytes(previous_yaml)
                        temporary_path.replace(
                            self._config_manager.config_path
                        )
                    except OSError:
                        pass

                if key_changed and self._credential_store is not None:
                    try:
                        if previous_key is None:
                            self._credential_store.delete_api_key(
                                provider_name
                            )
                        else:
                            self._credential_store.set_api_key(
                                provider_name,
                                previous_key,
                            )
                    except Exception:
                        pass

                if (
                    new_provider is not None
                    and new_provider is not self._engine.provider
                ):
                    try:
                        await new_provider.close()
                    except Exception:
                        pass

                raise

            return new_provider

    def _resolve_api_key(
        self,
        config: AIConfig,
        provider_name: str,
    ) -> str:
        """Resolve credentials from configuration or secure storage."""

        if config.api_key is not None:
            api_key = config.api_key.get_secret_value().strip()
            if api_key:
                return api_key

        if self._credential_store is not None:
            try:
                stored_key = self._credential_store.get_api_key(
                    provider_name
                )
            except Exception:
                raise AIConfigurationError(
                    f"Could not access credentials for '{provider_name}'."
                ) from None

            if stored_key and stored_key.strip():
                return stored_key.strip()

        raise AIConfigurationError(
            f"API key is missing for provider '{provider_name}'."
        )

    def _build_provider(self, config: AIConfig) -> AIProvider:
        """Build a provider from validated AI configuration."""

        mode = config.mode.strip().casefold()

        if mode == "local":
            try:
                return self._local_runtime_factory.create_provider(
                    config=config,
                    provider_name="local",
                )
            except (TypeError, ValueError) as exc:
                raise AIConfigurationError(
                    f"Invalid local AI configuration: {exc}"
                ) from exc

        if mode != "api":
            raise AIConfigurationError(
                f"Unsupported AI mode: {mode!r}."
            )

        provider_name = config.provider.strip().casefold()
        api_key = self._resolve_api_key(config, provider_name)

        if provider_name == "openai":
            try:
                return OpenAIProvider(
                    api_key=api_key,
                    model=config.model,
                    base_url=config.api_base_url,
                    timeout=config.request_timeout,
                )
            except (TypeError, ValueError) as exc:
                raise AIConfigurationError(
                    f"Invalid OpenAI configuration: {exc}"
                ) from exc

        if not config.api_base_url:
            raise AIConfigurationError(
                f"API base URL is missing for provider "
                f"'{provider_name}'."
            )

        try:
            return OpenAICompatibleProvider(
                api_key=api_key,
                provider_name=provider_name,
                base_url=config.api_base_url,
                model=config.model,
                timeout=config.request_timeout,
            )
        except (TypeError, ValueError) as exc:
            raise AIConfigurationError(
                f"Invalid configuration for provider "
                f"'{provider_name}': {exc}"
            ) from exc
