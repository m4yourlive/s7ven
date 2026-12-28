
"""Dependency injection container for S7VEN."""

import asyncio
from pathlib import Path
from typing import Any

from dependency_injector import containers, providers

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.agents.reasoning_engine import ReasoningEngine
from seven.core.agents.safety_policy import SafetyPolicyEngine
from seven.core.agents.tool_authorizer import ToolAuthorizer
from seven.core.agents.tools.engine import ToolExecutionEngine
from seven.core.agents.tools.registry import ToolRegistry
from seven.core.ai.configuration_coordinator import (
    AIConfigurationCoordinator,
)
from seven.core.ai.context_manager import ConversationContextManager
from seven.core.ai.engine import AIEngine
from seven.core.ai.exceptions import AIConfigurationError
from seven.core.ai.interfaces import AIProvider
from seven.core.ai.pipeline import AIResponsePipeline
from seven.core.ai.prompts import DEFAULT_PROMPTS, PromptManager
from seven.core.ai.providers import ProviderRegistry
from seven.core.ai.providers.openai_compatible_provider import (
    OpenAICompatibleProvider,
)
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.ai.request_factory import GenerationRequestFactory
from seven.core.ai.runtimes import LocalRuntimeFactory, OllamaRuntime
from seven.core.config import AppConfig, ConfigurationManager, CredentialStore
from seven.core.config.config_schema import AIConfig
from seven.core.conversations import (
    ConversationService,
    MemoryConsolidator,
    MemoryService,
    MessageService,
)
from seven.core.conversations.user_data_deletion_service import (
    UserDataDeletionService,
)
from seven.core.database import (
    DatabaseConfig,
    DatabaseManager,
    DatabaseSessionManager,
)

from seven.core.database.repositories import (
    ConversationRepository,
    MemoryRepository,
    MessageRepository,
)
from seven.core.events import EventBus
from seven.core.integrations import IntegrationServiceManager
from seven.core.integrations.background import (
    BackgroundTaskQueue,
    BackgroundWorkerIntegrationService,
    BackgroundWorkerPool,
    ProtectedBackgroundTaskEngine,
)
from seven.core.integrations.event_publisher import (
    IntegrationEventPublisher,
)
from seven.core.integrations.scheduler.engine import ScheduledTaskEngine
from seven.core.integrations.scheduler.protected_executor import (
    ProtectedScheduledTaskExecutor,
)
from seven.core.integrations.scheduler.validation import (
    DefaultScheduleValidator,
)
from seven.core.integrations.system import SystemInformationService
from seven.core.integrations.workflows.agent_handler import (
    WorkflowAgentActionHandler,
)
from seven.core.integrations.workflows.engine import WorkflowEngine
from seven.core.integrations.workflows.event_engine import (
    EventPublishingWorkflowEngine,
)
from seven.core.integrations.workflows.policy import (
    WorkflowExecutionPolicy,
)
from seven.core.integrations.workflows.validation import (
    DefaultWorkflowValidator,
)
from seven.core.logging import LoggerConfig, LoggerService
from seven.core.runtime import RuntimeManager
from seven.core.settings.settings_manager import SettingsManager
from seven.core.settings.settings_store import SettingsStore
from seven.core.voice.assistant import VoiceAssistant
from seven.core.voice.exceptions import VoiceProviderUnavailableError
from seven.core.voice.pipeline import VoicePipeline
from seven.core.voice.providers import (
    FasterWhisperSTTProvider,
    OpenAIVoiceProvider,
    PiperTTSProvider,
)
from seven.core.paths import application_paths
from seven.core.ai.discovery.ollama_discovery import OllamaModelDiscovery

def create_logger_config(
    config_manager: ConfigurationManager,
) -> LoggerConfig:
    """Create logger configuration."""
    config = config_manager.config

    return LoggerConfig(level=config.runtime.log_level)


def create_event_logger(logger_service: LoggerService):
    """Create the EventBus logger."""
    return logger_service.get_logger("EventBus")


def create_ai_config(
    config_manager: ConfigurationManager,
) -> AIConfig:
    """Retrieve AI configuration."""
    return config_manager.config.ai


def get_ai_model(config_manager: ConfigurationManager) -> str:
    """Resolve the active model for autonomous reasoning."""
    config = config_manager.config.ai

    if config.mode == "local":
        return config.local_model

    return config.model


def create_database_config(
    config_manager: ConfigurationManager,
) -> DatabaseConfig:
    return DatabaseConfig(
        data_directory=application_paths.data_dir,
        database_name=config_manager.config.storage.database_name,
    )

def get_ai_provider_mode(
    config_manager: ConfigurationManager,
) -> str:
    """Resolve whether the application uses API or local AI."""
    configured_mode = getattr(config_manager.config.ai, "mode", "api")
    mode = configured_mode.strip().casefold()

    if mode not in {"api", "local"}:
        raise AIConfigurationError(
            f"Unsupported AI mode {mode!r}. Expected 'api' or 'local'."
        )

    return mode


def get_ai_provider_kind(
    config_manager: ConfigurationManager,
) -> str:
    """Resolve the provider implementation from AI configuration."""
    provider_name = config_manager.config.ai.provider.strip().casefold()

    if provider_name == "openai":
        return "openai"

    return "openai_compatible"

def resolve_provider_api_key(
    config: AIConfig,
    provider_name: str,
    credential_store: CredentialStore,
) -> str:
    """Resolve an API key from configuration or secure credential storage."""

    if config.api_key is not None:
        configured_key = config.api_key.get_secret_value().strip()
        if configured_key:
            return configured_key

    try:
        stored_key = credential_store.get_api_key(provider_name)
    except Exception:
        raise AIConfigurationError(
            f"Could not access credentials for '{provider_name}'."
        ) from None

    if stored_key and stored_key.strip():
        return stored_key.strip()

    raise AIConfigurationError(
        f"API key is missing for provider '{provider_name}'."
    )



def create_openai_provider(
    config_manager: ConfigurationManager,
    credential_store: CredentialStore,
) -> OpenAIProvider:
    """Create the native OpenAI provider from application configuration."""
    config = config_manager.config.ai

    if config.provider.strip().casefold() != "openai":
        raise AIConfigurationError(
            "OpenAIProvider requires AI provider configuration "
            "to be set to 'openai'."
        )

    api_key = resolve_provider_api_key(
        config,
        "openai",
        credential_store,
    )

    return OpenAIProvider(
        api_key=api_key,
        model=config.model,
        base_url=config.api_base_url,
        timeout=config.request_timeout,
    )


def create_openai_compatible_provider(
    config_manager: ConfigurationManager,
    credential_store: CredentialStore,
) -> OpenAICompatibleProvider:
    """Create a third-party OpenAI-compatible provider."""
    config = config_manager.config.ai
    provider_name = config.provider.strip().casefold()

    if provider_name == "openai":
        raise AIConfigurationError(
            "Use the native OpenAI provider for OpenAI configuration."
        )

    api_key = resolve_provider_api_key(
        config,
        provider_name,
        credential_store,
    )

    if not config.api_base_url:
        raise AIConfigurationError(
            f"API base URL is missing for provider '{provider_name}'. "
            "Configure SEVEN_AI__API_BASE_URL in .env."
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
            f"Invalid configuration for provider '{provider_name}': {exc}"
        ) from exc



def create_local_runtime_factory() -> LocalRuntimeFactory:
    """Create the registry of supported local runtime builders."""
    factory = LocalRuntimeFactory()
    factory.register("ollama", OllamaRuntime)
    return factory


def create_local_ai_provider(
    config_manager: ConfigurationManager,
    runtime_factory: LocalRuntimeFactory,
) -> AIProvider:
    """Create a local AI provider from the selected runtime configuration."""
    config = config_manager.config.ai

    if config.mode.strip().casefold() != "local":
        raise AIConfigurationError(
            "LocalAIProvider requires AI mode to be set to 'local'."
        )

    try:
        return runtime_factory.create_provider(
            config=config,
            provider_name="local",
        )
    except (TypeError, ValueError) as exc:
        raise AIConfigurationError(
            f"Invalid local AI configuration: {exc}"
        ) from exc


def create_openai_voice_provider(
    config_manager: ConfigurationManager,
) -> OpenAIVoiceProvider:
    """Create OpenAI voice provider from application configuration."""
    config = config_manager.config.ai

    if config.api_key is None:
        raise VoiceProviderUnavailableError(
            "OpenAI API key is required for voice interaction."
        )

    return OpenAIVoiceProvider(
        api_key=config.api_key.get_secret_value(),
    )

def create_faster_whisper_provider(
    config_manager: ConfigurationManager,
) -> FasterWhisperSTTProvider:
    """Create local Faster-Whisper speech-to-text provider."""
    config = config_manager.config.voice

    return FasterWhisperSTTProvider(
        model_size=config.stt_model,
        device=config.stt_device,
        compute_type=config.stt_compute_type,
    )


def create_piper_provider(
    config_manager: ConfigurationManager,
) -> PiperTTSProvider:
    """Create local Piper text-to-speech provider."""
    config = config_manager.config.voice

    return PiperTTSProvider(
        model_path=application_paths.piper_model_path,
        length_scale=config.tts_length_scale,
    )


def create_provider_registry(
    ai_provider: AIProvider,
) -> ProviderRegistry:
    """Create a registry and register the configured AI provider."""
    registry = ProviderRegistry()
    registry.register(ai_provider)

    return registry


def get_active_ai_provider(engine: AIEngine) -> AIProvider:
    """Resolve the provider currently managed by the AI engine."""
    return engine.provider


class SevenContainer(containers.DeclarativeContainer):
    """Central dependency injection container for Seven."""

    # Configuration
    config_manager = providers.Singleton(
        ConfigurationManager,
        config_path=application_paths.app_config_path,
        schema=AppConfig,
        dotenv_path=application_paths.dotenv_path,
    )

    credential_store = providers.Singleton(CredentialStore)

    # Logging and Events
    logger_service = providers.Singleton(
        LoggerService,
        config=providers.Callable(
            create_logger_config,
            config_manager,
        ),
    )

    event_bus = providers.Singleton(
        EventBus,
        logger=providers.Callable(
            create_event_logger,
            logger_service,
        ),
    )

    # Settings
    settings_store = providers.Singleton(
        SettingsStore,
        path=application_paths.settings_path,
    )

    settings_manager = providers.Singleton(
        SettingsManager,
        store=settings_store,
        event_bus=event_bus,
    )

    # Database
    database_config = providers.Singleton(
        create_database_config,
        config_manager,
    )

    database_manager = providers.Singleton(
        DatabaseManager,
        config=database_config,
    )

    database_session_manager = providers.Callable(
        lambda manager: manager.session_manager,
        database_manager,
    )

    # Repositories
    conversation_repository = providers.Factory(
        ConversationRepository,
    )

    message_repository = providers.Factory(
        MessageRepository,
    )

    memory_repository = providers.Factory(
        MemoryRepository,
    )

    # Conversation and Memory Services
    conversation_service = providers.Factory(
        ConversationService,
    )

    message_service = providers.Factory(
        MessageService,
    )

    memory_service = providers.Factory(
        MemoryService,
    )

    memory_consolidator = providers.Factory(
        MemoryConsolidator,
        message_service=message_service,
        memory_service=memory_service,
    )

    user_data_deletion_service = providers.Factory(
        UserDataDeletionService,
    )

    # AI Configuration
    ai_config = providers.Callable(
        create_ai_config,
        config_manager,
    )

    # AI Providers
    openai_provider = providers.Singleton(
        create_openai_provider,
        config_manager,
        credential_store,
    )

    openai_compatible_provider = providers.Singleton(
        create_openai_compatible_provider,
        config_manager,
        credential_store,
    )

    api_ai_provider = providers.Selector(
        providers.Callable(
            get_ai_provider_kind,
            config_manager,
        ),
        openai=openai_provider,
        openai_compatible=openai_compatible_provider,
    )

    local_runtime_factory = providers.Singleton(
        create_local_runtime_factory,
    )

    local_ai_provider = providers.Singleton(
        create_local_ai_provider,
        config_manager=config_manager,
        runtime_factory=local_runtime_factory,
    )

    initial_ai_provider = providers.Selector(
        providers.Callable(
            get_ai_provider_mode,
            config_manager,
        ),
        api=api_ai_provider,
        local=local_ai_provider,
    )

    provider_registry = providers.Singleton(
        create_provider_registry,
        ai_provider=initial_ai_provider,
    )

    # Prompt Management
    prompt_manager = providers.Singleton(
        PromptManager,
        templates=DEFAULT_PROMPTS,
    )

    generation_request_factory = providers.Singleton(
        GenerationRequestFactory,
        config=ai_config,
        prompt_manager=prompt_manager,
    )

    # AI Engine
    ai_engine = providers.Singleton(
        AIEngine,
        provider=initial_ai_provider,
        provider_registry=provider_registry,
    )

    # Public provider access always reflects the engine's active provider.
    ai_provider = providers.Callable(
        get_active_ai_provider,
        engine=ai_engine,
    )

    conversation_context_manager = providers.Singleton(
        ConversationContextManager,
        max_messages=20,
    )

    ai_pipeline = providers.Singleton(
        AIResponsePipeline,
        engine=ai_engine,
        request_factory=generation_request_factory,
        context_manager=conversation_context_manager,
    )

    # Protected Agent Tool Execution
    safety_policy_engine = providers.Singleton(
        SafetyPolicyEngine,
    )

    tool_authorizer = providers.Singleton(
        ToolAuthorizer,
        policy_engine=safety_policy_engine,
    )

    confirmation_manager = providers.Singleton(
        ConfirmationManager,
    )

    tool_registry = providers.Singleton(
        ToolRegistry,
    )

    tool_execution_engine = providers.Singleton(
        ToolExecutionEngine,
        registry=tool_registry,
        event_bus=event_bus,
    )

        # Protected Background Task Execution
    background_task_queue = providers.Singleton(
        BackgroundTaskQueue,
    )

    protected_background_executor = providers.Singleton(
        ProtectedBackgroundTaskEngine,
        tool_execution_engine=tool_execution_engine,
        tool_authorizer=tool_authorizer,
    )

    background_worker_pool = providers.Singleton(
        BackgroundWorkerPool,
        task_queue=background_task_queue,
        executor=protected_background_executor,
        worker_count=3,
    )

    background_worker_integration_service = providers.Singleton(
        BackgroundWorkerIntegrationService,
        worker_pool=background_worker_pool,
    )

    reasoning_engine = providers.Factory(
        ReasoningEngine,
        ai_engine=ai_engine,
        tool_execution_engine=tool_execution_engine,
        model=providers.Callable(
            get_ai_model,
            config_manager,
        ),
        tool_authorizer=tool_authorizer,
        confirmation_manager=confirmation_manager,
    )

        # Protected Scheduled Task Execution
    protected_scheduled_task_executor = providers.Singleton(
        ProtectedScheduledTaskExecutor,
        tool_execution_engine=tool_execution_engine,
        tool_authorizer=tool_authorizer,
    )

    schedule_validator = providers.Singleton(
        DefaultScheduleValidator,
    )

    scheduled_task_engine = providers.Singleton(
        ScheduledTaskEngine,
        action_handler=protected_scheduled_task_executor,
        validator=schedule_validator,
    )

        # Protected Workflow Execution
    workflow_agent_action_handler = providers.Singleton(
        WorkflowAgentActionHandler,
        tool_engine=tool_execution_engine,
        tool_registry=tool_registry,
        tool_authorizer=tool_authorizer,
        confirmation_manager=confirmation_manager,
    )

    workflow_validator = providers.Singleton(
        DefaultWorkflowValidator,
    )

    workflow_execution_policy = providers.Singleton(
        WorkflowExecutionPolicy,
    )

    workflow_engine = providers.Singleton(
        WorkflowEngine,
        action_handler=workflow_agent_action_handler,
        validator=workflow_validator,
        policy=workflow_execution_policy,
    )

    # Workflow Lifecycle Events
    integration_event_publisher = providers.Singleton(
        IntegrationEventPublisher,
        event_bus=event_bus,
    )

    event_publishing_workflow_engine = providers.Singleton(
        EventPublishingWorkflowEngine,
        action_handler=workflow_agent_action_handler,
        validator=workflow_validator,
        event_publisher=integration_event_publisher,
        policy=workflow_execution_policy,
    )

    # AI Configuration Coordination
    ai_configuration_coordinator = providers.Singleton(
        AIConfigurationCoordinator,
        config_manager=config_manager,
        engine=ai_engine,
        request_factory=generation_request_factory,
        local_runtime_factory=local_runtime_factory,
        credential_store=credential_store,
    )

    # Voice Providers
    openai_voice_provider = providers.Singleton(
        create_openai_voice_provider,
        config_manager,
    )

    faster_whisper_stt_provider = providers.Singleton(
        create_faster_whisper_provider,
        config_manager,
    )

    piper_tts_provider = providers.Singleton(
        create_piper_provider,
        config_manager,
    )

    voice_pipeline = providers.Singleton(
        VoicePipeline,
        stt_provider=faster_whisper_stt_provider,
        tts_provider=piper_tts_provider,
    )

    voice_assistant = providers.Singleton(
        VoiceAssistant,
        voice_pipeline=voice_pipeline,
        ai_pipeline=ai_pipeline,
    )

    # System Integrations
    system_information_service = providers.Singleton(
        SystemInformationService,
    )

    integration_service_manager = providers.Singleton(
        IntegrationServiceManager,
        services=providers.List(
            system_information_service,
            background_worker_integration_service,
        ),
    )

    # Runtime
    runtime_manager = providers.Singleton(
        RuntimeManager,
        config_manager=config_manager,
        logger_service_provider=providers.Delegate(
            logger_service
        ),
        event_bus_provider=providers.Delegate(
            event_bus
        ),
        integration_manager_provider=providers.Delegate(
            integration_service_manager
        ),
    )

    ollama_model_discovery = providers.Factory(
        OllamaModelDiscovery,
    )


def initialize_container(container: SevenContainer) -> None:
    """Start Seven through Runtime Manager."""
    container.runtime_manager().start()





def shutdown_container(
    container: SevenContainer,
    async_runner: Any | None = None,
    *,
    stop_runtime: bool = True,
) -> None:
    """Stop the runtime and release all container resources."""
    import inspect

    errors: list[Exception] = []

    if stop_runtime:
        try:
            container.runtime_manager().stop()
        except Exception as exc:
            errors.append(exc)

    async def close_resources() -> None:
        resources = (
            ("voice_pipeline", "close"),
            ("ai_engine", "close"),
            ("database_session_manager", "dispose"),
        )

        for provider_name, method_name in resources:
            provider = getattr(container, provider_name, None)
            if provider is None:
                continue

            try:
                resource = provider()
                method = getattr(resource, method_name, None)

                if callable(method):
                    result = method()
                    if inspect.isawaitable(result):
                        await result

            except Exception as exc:
                errors.append(exc)

    try:
        if async_runner is not None:
            async_runner.run(close_resources())
        else:
            asyncio.run(close_resources())
    except Exception as exc:
        errors.append(exc)

    if len(errors) == 1:
        raise errors[0]

    if errors:
        raise ExceptionGroup(
            "Application shutdown encountered errors.",
            errors,
        )
