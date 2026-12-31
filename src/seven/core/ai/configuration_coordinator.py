
"""Coordinate transactional AI configuration updates."""

from __future__ import annotations

import asyncio
from copy import deepcopy
from typing import Any


from seven.core.ai.discovery.ollama_discovery import OllamaModelDiscovery
from seven.core.ai.engine import AIEngine
from seven.core.ai.exceptions import AIConfigurationError
from seven.core.ai.interfaces import AIProvider
from seven.core.ai.providers.adapter_registry import (
    ProviderAdapterRegistry,
    create_default_provider_adapter_registry,
)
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
        provider_adapter_registry: ProviderAdapterRegistry | None = None,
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
        if provider_adapter_registry is not None and not isinstance(
            provider_adapter_registry,
            ProviderAdapterRegistry,
        ):
            raise TypeError(
                "provider_adapter_registry must be a ProviderAdapterRegistry."
            )

        self._config_manager = config_manager
        self._engine = engine
        self._request_factory = request_factory
        self._local_runtime_factory = local_runtime_factory
        self._credential_store = credential_store
        self._provider_adapter_registry = (
            provider_adapter_registry
            or create_default_provider_adapter_registry()
        )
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

    def get_model_capabilities(self):
        """Report capabilities for the active model after configuration commits."""
        config = self._config_manager.config.ai
        model = config.local_model if config.mode == "local" else config.model
        return self._engine.capabilities_for_model(model)

    async def test_connection(
        self, updates: dict[str, Any], api_key: str | None = None
    ) -> None:
        """Probe draft settings without writing credentials or changing providers."""
        config = AIConfig.model_validate(
            self._config_manager.validate_ai_updates(updates)
        )
        if config.mode == "local" and config.local_runtime == "ollama":
            discovery = OllamaModelDiscovery(
                base_url=config.local_base_url or "http://localhost:11434",
                timeout=min(config.local_request_timeout, 10),
            )
            result = await discovery.check_health()
            if result.status != "available":
                raise AIConfigurationError(
                    "Ollama is unavailable. Check the local endpoint and server."
                )
            return

        if config.mode == "local":
            runtime = self._local_runtime_factory.create_runtime(config)
            try:
                probe = getattr(runtime, "validate_connection", None)
                if probe is None:
                    raise AIConfigurationError("This runtime does not support connection testing.")
                await probe()
            finally:
                await runtime.close()
            return

        saved = self._config_manager.config.ai
        if api_key:
            key = CredentialStore.normalize_api_key(api_key)
        elif config.provider != saved.provider or config.api_base_url != saved.api_base_url:
            raise AIConfigurationError(
                "Enter an API key to test a different provider or endpoint."
            )
        else:
            key = self._resolve_api_key(saved, saved.provider)
        provider = self._provider_adapter_registry.build(config, key)
        try:
            probe = getattr(provider, "validate_connection", None)
            if probe is None:
                raise AIConfigurationError("This provider does not support connection testing.")
            await probe()
        finally:
            await provider.close()

    async def delete_api_key(self) -> None:
        """Forget the saved cloud provider key and return to local mode."""
        await self.update_settings({"mode": "local"}, _delete_key=True)

    async def update_settings(
        self,
        updates: dict[str, Any],
        api_key: str | None = None,
        *,
        _delete_key: bool = False,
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
            except Exception:
                raise AIConfigurationError("Invalid AI settings.") from None

            if api_key is not None:
                try:
                    api_key = CredentialStore.normalize_api_key(api_key)
                except ValueError as exc:
                    raise AIConfigurationError(str(exc)) from None
                if self._credential_store is None:
                    raise AIConfigurationError(
                        "Credential storage is unavailable."
                    )

            provider_name = ai_config.provider.strip().casefold()
            mode = ai_config.mode.strip().casefold()

            saved = self._config_manager.config.ai
            if _delete_key and (api_key is not None or provider_name != saved.provider or mode != "local"):
                raise AIConfigurationError("Invalid credential deletion request.")
            if mode == "api" and api_key is None and (
                provider_name != saved.provider or ai_config.api_base_url != saved.api_base_url
            ):
                raise AIConfigurationError("Enter an API key for the new provider or endpoint.")

            previous_key = None
            key_changed = False
            retired = None
            registry = self._engine.provider_registry
            previous_provider = self._engine.provider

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

            if _delete_key and self._credential_store is not None:
                try:
                    previous_key = self._credential_store.get_api_key(provider_name)
                    if previous_key is not None:
                        self._credential_store.delete_api_key(provider_name)
                        key_changed = True
                except Exception:
                    raise AIConfigurationError("Failed to delete provider credentials.") from None

            new_provider = None
            previous_yaml = None

            try:
                if key_changed or _delete_key:
                    ai_config = ai_config.model_copy(update={"api_key": None})
                new_provider = self._build_provider(ai_config)
                self._engine._validate_provider(new_provider)

                previous_request_config = self._request_factory.config

                previous_yaml = (
                    self._config_manager.config_path.read_bytes()
                )

                self._config_manager.save_ai_configuration(
                    normalized_updates, remove_legacy_api_key=key_changed or _delete_key
                )

                candidate = self._config_manager.prepare_reload()
                committed_config = candidate.config.ai

                if not isinstance(committed_config, AIConfig):
                    raise AIConfigurationError(
                        "Saved AI configuration is invalid."
                    )

                def commit_configuration() -> None:
                    nonlocal retired
                    if _delete_key and registry is not None and registry.has_provider(provider_name):
                        registered_provider = registry.get(provider_name)
                        if registered_provider is not new_provider:
                            retired = registry.unregister(provider_name)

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
                if retired is not None and registry is not None:
                    registry.register(retired)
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

            if (_delete_key or key_changed) and previous_provider.name == provider_name:
                if previous_provider is not retired:
                    await self._close_retired_provider(previous_provider)
            if retired is not None:
                await self._close_retired_provider(retired)
            return new_provider

    @staticmethod
    async def _close_retired_provider(provider: AIProvider) -> None:
        try:
            await provider.close()
        except Exception:
            # The provider is detached. Engine shutdown can retry cleanup.
            pass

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

        try:
            return self._provider_adapter_registry.build(config, api_key)
        except (TypeError, ValueError) as exc:
            raise AIConfigurationError(
                f"Invalid configuration for provider '{provider_name}': {exc}"
            ) from exc
