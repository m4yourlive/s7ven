from __future__ import annotations

import asyncio
import base64
import logging
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from enum import Enum
from math import isfinite
from typing import Any
from uuid import UUID

import psutil

from seven.core.agents.confirmation_manager import ConfirmationManager
from seven.core.conversations.context_injector import ContextInjector
from seven.core.conversations.conversation_service import ConversationService
from seven.core.conversations.memory_consolidator import MemoryConsolidator
from seven.core.conversations.memory_retriever import MemoryRetriever
from seven.core.conversations.memory_service import MemoryService
from seven.core.conversations.message_service import MessageService
from seven.core.conversations.user_profile_service import UserProfileService
from seven.core.conversations.user_data_deletion_service import (
    UserDataDeletionService,
)
from seven.core.database.repositories.user_profile_repository import (
    UserProfileRepository,
)
from seven.core.database.session import DatabaseSessionManager
from seven.core.voice.assistant import VoiceAssistant
from seven.core.voice.capture.audio_decoder import AudioDecoder
from seven.core.voice.capture.audio_validator import AudioValidator
from seven.core.voice.models import AudioFormat
from seven.core.config import ConfigurationManager
from seven.gui.windows_startup import (
    disable_startup,
    enable_startup,
    is_startup_enabled,
)
from seven.gui.windows_startup import (
    disable_startup,
    enable_startup,
    is_startup_enabled,
)

from dataclasses import asdict

from seven.core.ai.discovery.ollama_discovery import OllamaModelDiscovery
from seven.core.ai.exceptions import AIAuthenticationError, AIRateLimitError
from seven.core.config.config_schema import AIConfig, AppIdentityConfig

from seven.core.ai.models import AIMessage, GenerationResponse, MessageRole

logger = logging.getLogger(__name__)


class FrontendBridge:
    """Expose safe Python methods to the JavaScript frontend."""


    def __init__(
        self,
        voice_assistant_provider: Callable[[], VoiceAssistant] | None = None,
        voice_config_provider: Callable[[], Any] | None = None,
        ai_pipeline_provider: Callable[[], Any] | None = None,
        ai_configuration_coordinator_provider: Callable | None = None,
        ollama_model_discovery_provider: Callable[..., OllamaModelDiscovery] | None = None,
        database_session_manager_provider: (
            Callable[[], DatabaseSessionManager] | None
        ) = None,
        confirmation_manager_provider: (
            Callable[[], ConfirmationManager] | None
        ) = None,
        async_runner_provider: Callable[[], Any] | None = None,
        user_data_deletion_service_provider: (
            Callable[..., UserDataDeletionService] | None
        ) = None,
        config_manager_provider: (
            Callable[[], ConfigurationManager] | None
        ) = None,
    ) -> None:
        self._voice_assistant_provider = voice_assistant_provider
        self._voice_config_provider = voice_config_provider
        self._ai_pipeline_provider = ai_pipeline_provider
        self._database_session_manager_provider = (
            database_session_manager_provider
        )
        self._confirmation_manager_provider = (
            confirmation_manager_provider
        )
        self._async_runner_provider = async_runner_provider
        self._user_data_deletion_service_provider = (
            user_data_deletion_service_provider
        )
        self._config_manager_provider = config_manager_provider
        self._audio_decoder = AudioDecoder()
        self._audio_validator = AudioValidator()
        self._ai_configuration_coordinator_provider = (
            ai_configuration_coordinator_provider
        )
        self._ollama_model_discovery_provider = ollama_model_discovery_provider

    # ------------------------------------------------------------------
    # Async execution
    # ------------------------------------------------------------------

    def _run_async(self, coroutine: Any) -> Any:
        """Execute asynchronous work on the shared application event loop."""
        if self._async_runner_provider is None:
            return asyncio.run(coroutine)

        try:
            runner = self._async_runner_provider()

            if runner is None:
                return asyncio.run(coroutine)

            return runner.run(coroutine)

        except Exception:
            close = getattr(coroutine, "close", None)

            if callable(close):
                close()

            raise

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------

    def get_app_info(self) -> dict[str, str]:
        """Return basic application information."""
        return {
            "name": "S7VEN",
            "version": AppIdentityConfig().version,
            "status": "ready",
        }

    def ping(self) -> dict[str, Any]:
        """Check whether the Python bridge is reachable."""
        return {
            "success": True,
            "message": "Python bridge is connected.",
        }

    # ------------------------------------------------------------------
    # AI configuration
    # ------------------------------------------------------------------

    def get_ai_settings(self) -> dict[str, Any]:
        """Retrieve cloud and local AI configuration."""
        if self._config_manager_provider is None:
            return {
                "success": False,
                "error": "AI configuration is unavailable.",
            }

        try:
            config_manager = self._config_manager_provider()
            config = config_manager.config.ai

            credential_store = None

            if self._ai_configuration_coordinator_provider is not None:
                coordinator = self._ai_configuration_coordinator_provider()
                credential_store = coordinator._credential_store

            api_key_configured = bool(
                config.api_key
                and config.api_key.get_secret_value().strip()
            )

            if not api_key_configured and credential_store is not None:
                api_key_configured = credential_store.has_api_key(
                    config.provider
                )

            return {
                "success": True,
                "mode": config.mode,
                "provider": config.provider,
                "model": config.model,
                "local_model": config.local_model,
                "api_base_url": config.api_base_url,
                "local_base_url": config.local_base_url,
                "local_runtime": config.local_runtime,
                "personality_preset": config.personality_preset,
                "assistant_name": config.assistant_name,
                "response_style": config.response_style,
                "custom_instructions": config.custom_instructions,
                "api_key_configured": api_key_configured,
            }

        except Exception:
            logger.warning("Failed to retrieve AI settings.")
            return {
                "success": False,
                "error": "Failed to retrieve AI settings.",
            }

    def get_model_capabilities(self) -> dict[str, Any]:
        """Expose effective capabilities for the currently configured model."""
        if self._ai_configuration_coordinator_provider is None:
            return {"success": False, "error": "AI configuration is unavailable."}

        try:
            coordinator = self._ai_configuration_coordinator_provider()
            return {
                "success": True,
                "capabilities": asdict(coordinator.get_model_capabilities()),
            }
        except Exception:
            logger.exception("Failed to retrieve model capabilities.")
            return {"success": False, "error": "Model capabilities are unavailable."}

    def save_ai_settings(
        self,
        settings: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Save AI settings and switch the active provider."""
        if not isinstance(settings, Mapping):
            return {
                "success": False,
                "error": "Invalid AI settings payload.",
            }

        if self._ai_configuration_coordinator_provider is None:
            return {
                "success": False,
                "error": "AI configuration is unavailable.",
            }

        try:
            coordinator = self._ai_configuration_coordinator_provider()

            updates = dict(settings)
            api_key = updates.pop("api_key", None)

            if api_key == "":
                api_key = None

            result = self._run_async(
                coordinator.update_settings(
                    updates,
                    api_key=api_key,
                )
            )

            config = coordinator.config_manager.config.ai

            return {
                "success": True,
                "mode": config.mode,
                "provider": config.provider,
                "model": (
                    config.local_model
                    if config.mode == "local"
                    else config.model
                ),
                "api_key_configured": (
                    coordinator._credential_store.has_api_key(
                        config.provider
                    )
                    if coordinator._credential_store is not None
                    else bool(config.api_key)
                ),
            }

        except Exception:
            logger.warning("Failed to save AI settings.")
            return {
                "success": False,
                "error": "Failed to save AI settings.",
            }

    def delete_ai_api_key(self) -> dict[str, Any]:
        """Delete the saved cloud credential and return to local mode."""
        if self._ai_configuration_coordinator_provider is None:
            return {"success": False, "error": "Credential management is unavailable."}
        try:
            coordinator = self._ai_configuration_coordinator_provider()
            self._run_async(coordinator.delete_api_key())
            return {"success": True}
        except Exception:
            logger.warning("Failed to delete the saved AI credential.")
            return {
                "success": False,
                "error": "Could not remove the key. Check your credential store and local runtime.",
            }

    def test_ai_connection(self, settings: Mapping[str, Any]) -> dict[str, Any]:
        """Test the form values without saving them."""
        if not isinstance(settings, Mapping) or self._ai_configuration_coordinator_provider is None:
            return {"success": False, "error": "Connection testing is unavailable."}

        updates = dict(settings)
        api_key = updates.pop("api_key", None)
        try:
            coordinator = self._ai_configuration_coordinator_provider()
            self._run_async(coordinator.test_connection(updates, api_key=api_key))
            return {"success": True}
        except AIAuthenticationError:
            error = "Authentication failed. Check the API key."
        except AIRateLimitError:
            error = "Rate limit reached. Try again later."
        except Exception:
            error = "Connection failed. Check the endpoint, model, API key, or local server."
        return {"success": False, "error": error}

    def discover_local_models(
        self, settings: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """Discover locally installed AI models."""
        if self._config_manager_provider is None:
            return {
                "success": False,
                "error": "Configuration manager is unavailable.",
            }

        if self._ollama_model_discovery_provider is None:
            return {
                "success": False,
                "error": "Model discovery service is unavailable.",
            }

        try:
            config = self._config_manager_provider().config.ai

            if settings is not None:
                config = AIConfig.model_validate({
                    "mode": "local",
                    "local_runtime": settings.get("local_runtime", config.local_runtime),
                    "local_base_url": settings.get("local_base_url"),
                })

            if config.local_runtime != "ollama":
                return {
                    "success": False,
                    "error": "Unsupported local runtime.",
                }

            discovery = self._ollama_model_discovery_provider(
                base_url=config.local_base_url or "http://localhost:11434",
                timeout=10.0,
            )

            result = self._run_async(discovery.discover())

            return {
                "success": result.status == "available",
                "status": result.status,
                "provider": result.provider,
                "source": result.source,
                "models": [
                    {
                        "id": model.id,
                        "name": model.name,
                        "provider": model.provider,
                        "source": model.source,
                        "size_bytes": getattr(model, "size_bytes", None),
                        "family": getattr(model, "family", None),
                    }
                    for model in result.models
                ],
                "error": result.error,
            }

        except Exception:
            logger.exception("Failed to discover local AI models.")
            return {
                "success": False,
                "error": "Failed to discover local AI models.",
            }

    # ------------------------------------------------------------------
    # System metrics
    # ------------------------------------------------------------------

    def get_system_metrics(self) -> dict[str, Any]:
        """Return current system resource metrics."""
        try:
            cpu_percent = psutil.cpu_percent(interval=None)
            memory = psutil.virtual_memory()
            network = psutil.net_io_counters()

            uptime_seconds = max(
                0,
                int(time.time() - psutil.boot_time()),
            )

            return {
                "success": True,
                "cpu_percent": round(cpu_percent, 1),
                "memory_percent": round(memory.percent, 1),
                "memory_used_bytes": memory.used,
                "memory_total_bytes": memory.total,
                "network_sent_bytes": (
                    network.bytes_sent if network else 0
                ),
                "network_received_bytes": (
                    network.bytes_recv if network else 0
                ),
                "uptime_seconds": uptime_seconds,
            }

        except Exception:
            logger.exception("Failed to retrieve system metrics.")
            return {
                "success": False,
                "error": "System metrics are unavailable.",
            }

    # ------------------------------------------------------------------
    # Confirmation workflow
    # ------------------------------------------------------------------

    def list_pending_confirmations(self) -> dict[str, Any]:
        """Return pending tool confirmations in a frontend-safe format."""
        if self._confirmation_manager_provider is None:
            return {
                "success": False,
                "error": "Confirmation manager is not configured.",
                "confirmations": [],
            }

        try:
            manager = self._confirmation_manager_provider()
            requests = manager.list_pending()

            confirmations = [
                {
                    "request_id": str(request.request_id),
                    "tool_name": request.tool_name,
                    "arguments": self._serialize_confirmation_value(
                        request.arguments
                    ),
                    "created_at": request.created_at.isoformat(),
                    "expires_at": request.expires_at.isoformat(),
                    "status": request.status.value,
                }
                for request in requests
            ]

            return {
                "success": True,
                "confirmations": confirmations,
            }

        except Exception as exc:
            logger.exception("Failed to list pending confirmations.")
            return {
                "success": False,
                "error": str(exc),
                "confirmations": [],
            }

    def resolve_confirmation(
        self,
        request_id: str,
        approved: bool,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """Resolve a pending confirmation from the frontend."""
        if self._confirmation_manager_provider is None:
            return {
                "success": False,
                "error": "Confirmation manager is not configured.",
            }

        if not isinstance(request_id, str):
            return {
                "success": False,
                "error": "Confirmation request ID must be a string.",
            }

        try:
            parsed_request_id = UUID(request_id)
        except (ValueError, TypeError, AttributeError):
            return {
                "success": False,
                "error": "Confirmation request ID is invalid.",
            }

        if not isinstance(approved, bool):
            return {
                "success": False,
                "error": "Approval decision must be a boolean.",
            }

        if reason is not None and not isinstance(reason, str):
            return {
                "success": False,
                "error": "Confirmation reason must be a string.",
            }

        normalized_reason = reason.strip() if reason else None

        if normalized_reason and len(normalized_reason) > 500:
            return {
                "success": False,
                "error": "Confirmation reason cannot exceed 500 characters.",
            }

        try:
            manager = self._confirmation_manager_provider()
            decision = manager.resolve(
                request_id=parsed_request_id,
                approved=approved,
                decided_by="user",
                reason=normalized_reason,
            )

            return {
                "success": True,
                "request_id": str(decision.request_id),
                "status": decision.status.value,
                "approved": decision.approved,
            }

        except Exception as exc:
            logger.exception(
                "Failed to resolve confirmation request %s.",
                request_id,
            )
            return {
                "success": False,
                "error": str(exc),
            }

    @classmethod
    def _serialize_confirmation_value(
        cls,
        value: Any,
        *,
        depth: int = 0,
    ) -> Any:
        """Convert confirmation arguments into bounded JSON-safe values."""
        if depth >= 5:
            return "<maximum nesting depth reached>"

        if value is None or isinstance(value, (bool, int, str)):
            if isinstance(value, str) and len(value) > 2000:
                return value[:2000] + "...<truncated>"
            return value

        if isinstance(value, float):
            return value if isfinite(value) else str(value)

        if isinstance(value, UUID):
            return str(value)

        if isinstance(value, datetime):
            return value.isoformat()

        if isinstance(value, Enum):
            return cls._serialize_confirmation_value(
                value.value,
                depth=depth + 1,
            )

        if isinstance(value, bytes):
            return f"<binary data: {len(value)} bytes>"

        if isinstance(value, Mapping):
            result: dict[str, Any] = {}

            for index, (key, item) in enumerate(value.items()):
                if index >= 50:
                    result["<truncated>"] = "Additional entries omitted."
                    break

                result[str(key)[:200]] = (
                    cls._serialize_confirmation_value(
                        item,
                        depth=depth + 1,
                    )
                )

            return result

        if isinstance(value, (list, tuple, set, frozenset)):
            items = list(value)
            result = [
                cls._serialize_confirmation_value(
                    item,
                    depth=depth + 1,
                )
                for item in items[:50]
            ]

            if len(items) > 50:
                result.append("<additional items omitted>")

            return result

        return f"<unsupported value: {type(value).__name__}>"

    # ------------------------------------------------------------------
    # Conversation management
    # ------------------------------------------------------------------

    def _get_database_session_manager(self) -> Any:
        """Return the configured database session manager."""
        if self._database_session_manager_provider is None:
            raise RuntimeError("Database session manager is not configured.")

        return self._database_session_manager_provider()

    async def _initialize_database(self, session_manager: Any) -> None:
        """Initialize the database when required."""
        is_initialized = getattr(session_manager, "is_initialized", None)

        if is_initialized is False:
            await session_manager.initialize()

    @staticmethod
    def _serialize_conversation(conversation: Any) -> dict[str, Any]:
        """Convert a conversation model into frontend-safe data."""
        created_at = getattr(conversation, "created_at", None)
        updated_at = getattr(conversation, "updated_at", None)

        return {
            "id": str(conversation.id),
            "title": conversation.title,
            "description": getattr(conversation, "description", None),
            "created_at": (
                created_at.isoformat()
                if isinstance(created_at, datetime)
                else None
            ),
            "updated_at": (
                updated_at.isoformat()
                if isinstance(updated_at, datetime)
                else None
            ),
        }

    @staticmethod
    def _serialize_message(message: Any) -> dict[str, Any]:
        """Convert a message model into frontend-safe data."""
        created_at = getattr(message, "created_at", None)

        return {
            "id": str(message.id),
            "role": message.role,
            "content": message.content,
            "created_at": (
                created_at.isoformat()
                if isinstance(created_at, datetime)
                else None
            ),
        }

    def list_conversations(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return recent conversations."""
        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or not 1 <= limit <= 100
        ):
            return {
                "success": False,
                "error": "Limit must be between 1 and 100.",
                "conversations": [],
            }

        if (
            not isinstance(offset, int)
            or isinstance(offset, bool)
            or offset < 0
        ):
            return {
                "success": False,
                "error": "Offset must be a non-negative integer.",
                "conversations": [],
            }

        try:
            return self._run_async(
                self._list_conversations_async(limit, offset)
            )
        except Exception as exc:
            logger.exception("Failed to list conversations.")
            return {
                "success": False,
                "error": str(exc),
                "conversations": [],
            }

    async def _list_conversations_async(
        self,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        """Retrieve and serialize recent conversations."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = ConversationService(session)
            conversations = await service.get_recent(
                limit=limit,
                offset=offset,
            )

            return {
                "success": True,
                "conversations": [
                    self._serialize_conversation(item)
                    for item in conversations
                ],
            }


    def search_conversations(
        self,
        query: str,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Search conversations using the provided query."""
        if not isinstance(query, str):
            return {
                "success": False,
                "error": "Search query must be a string.",
                "conversations": [],
            }

        normalized_query = query.strip()

        if not normalized_query:
            return {
                "success": False,
                "error": "Search query cannot be empty.",
                "conversations": [],
            }

        if len(normalized_query) > 500:
            return {
                "success": False,
                "error": "Search query cannot exceed 500 characters.",
                "conversations": [],
            }

        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or not 1 <= limit <= 100
        ):
            return {
                "success": False,
                "error": "Limit must be between 1 and 100.",
                "conversations": [],
            }

        if (
            not isinstance(offset, int)
            or isinstance(offset, bool)
            or offset < 0
        ):
            return {
                "success": False,
                "error": "Offset must be a non-negative integer.",
                "conversations": [],
            }

        try:
            return self._run_async(
                self._search_conversations_async(
                    normalized_query,
                    limit,
                    offset,
                )
            )
        except Exception as exc:
            logger.exception("Failed to search conversations.")
            return {
                "success": False,
                "error": str(exc),
                "conversations": [],
            }

    async def _search_conversations_async(
        self,
        query: str,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        """Search and serialize matching conversations."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = ConversationService(session)

            results = await service.search(
                query=query,
                limit=limit,
                offset=offset,
            )

            return {
                "success": True,
                "conversations": [
                    self._serialize_conversation(item)
                    for item in results
                ],
            }


    def get_conversation(
        self,
        conversation_id: str,
        limit: int = 500,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return a conversation and its persisted messages."""
        if not isinstance(conversation_id, str) or not conversation_id.strip():
            return {
                "success": False,
                "error": "Conversation ID must be a non-empty string.",
            }

        if (
            not isinstance(limit, int)
            or isinstance(limit, bool)
            or not 1 <= limit <= 500
        ):
            return {
                "success": False,
                "error": "Message limit must be between 1 and 500.",
            }

        if (
            not isinstance(offset, int)
            or isinstance(offset, bool)
            or offset < 0
        ):
            return {
                "success": False,
                "error": "Offset must be a non-negative integer.",
            }

        try:
            return self._run_async(
                self._get_conversation_async(
                    conversation_id.strip(),
                    limit,
                    offset,
                )
            )
        except Exception as exc:
            logger.exception(
                "Failed to retrieve conversation %s.",
                conversation_id,
            )
            return {
                "success": False,
                "error": str(exc),
            }

    async def _get_conversation_async(
        self,
        conversation_id: str,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        """Retrieve a conversation and its messages."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            conversation_service = ConversationService(session)
            conversation = await conversation_service.get(conversation_id)

            if conversation is None:
                return {
                    "success": False,
                    "error": "Conversation was not found.",
                }

            message_service = MessageService(session)
            messages = await message_service.get_messages(
                conversation_id,
                limit=limit,
                offset=offset,
            )

            return {
                "success": True,
                "conversation": self._serialize_conversation(conversation),
                "messages": [
                    self._serialize_message(message)
                    for message in messages
                ],
            }

    def rename_conversation(
        self,
        conversation_id: str,
        new_title: str,
    ) -> dict[str, Any]:
        """Rename an existing conversation."""
        if not isinstance(conversation_id, str) or not conversation_id.strip():
            return {
                "success": False,
                "error": "Conversation ID must be a non-empty string.",
            }

        if not isinstance(new_title, str):
            return {
                "success": False,
                "error": "Conversation title must be a string.",
            }

        if not new_title.strip():
            return {
                "success": False,
                "error": "Conversation title cannot be empty.",
            }

        try:
            return self._run_async(
                self._rename_conversation_async(
                    conversation_id.strip(),
                    new_title,
                )
            )
        except Exception as exc:
            logger.exception("Failed to rename conversation.")
            return {
                "success": False,
                "error": str(exc),
            }


    async def _rename_conversation_async(
        self,
        conversation_id: str,
        new_title: str,
    ) -> dict[str, Any]:
        """Rename and serialize a conversation."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = ConversationService(session)

            conversation = await service.rename(
                conversation_id,
                new_title,
            )

            if conversation is None:
                return {
                    "success": False,
                    "error": "Conversation was not found.",
                }

            # Explicitly load the deferred timestamp asynchronously.
            await session.refresh(
                conversation,
                attribute_names=["updated_at"],
            )

            result = self._serialize_conversation(conversation)

            await session.commit()

            return {
                "success": True,
                "conversation": result,
            }




    def delete_conversation(
        self,
        conversation_id: str,
    ) -> dict[str, Any]:
        """Delete an existing conversation."""
        if not isinstance(conversation_id, str) or not conversation_id.strip():
            return {
                "success": False,
                "error": "Conversation ID must be a non-empty string.",
            }

        try:
            return self._run_async(
                self._delete_conversation_async(conversation_id.strip())
            )
        except Exception as exc:
            logger.exception("Failed to delete conversation.")
            return {
                "success": False,
                "error": str(exc),
            }

    async def _delete_conversation_async(
        self,
        conversation_id: str,
    ) -> dict[str, Any]:
        """Delete a conversation and clear its in-memory context."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = ConversationService(session)
            deleted = await service.delete(conversation_id)

            if not deleted:
                return {
                    "success": False,
                    "error": "Conversation was not found.",
                }

            await session.commit()

        # Clear the in-memory context only after successful deletion.
        if self._ai_pipeline_provider is not None:
            pipeline = self._ai_pipeline_provider()
            context_manager = getattr(pipeline, "context_manager", None)

            if context_manager is not None:
                context_manager.remove_context(conversation_id)

        return {
            "success": True,
            "conversation_id": conversation_id,
        }
    
    # ------------------------------------------------------------------
    # AI conversation
    # ------------------------------------------------------------------

    def send_message(
        self,
        message: str,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        """Receive a message and process it through the AI pipeline."""
        if not isinstance(message, str):
            return {
                "success": False,
                "error": "Message must be a string.",
            }

        normalized_message = message.strip()

        if not normalized_message:
            return {
                "success": False,
                "error": "Message cannot be empty.",
            }

        if (
            self._ai_pipeline_provider is None
            or self._database_session_manager_provider is None
        ):
            return {
                "success": True,
                "message": normalized_message,
                "reply": (
                    "Message received by S7VEN Core. "
                    "AI response processing is not connected yet."
                ),
            }

        try:
            return self._run_async(
                self._send_message_async(
                    message=normalized_message,
                    conversation_id=conversation_id,
                )
            )
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    async def _send_message_async(
        self,
        message: str,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        """Process and persist an AI conversation message."""
        if self._ai_pipeline_provider is None:
            raise RuntimeError("AI pipeline is not configured.")

        if self._database_session_manager_provider is None:
            raise RuntimeError("Database session manager is not configured.")

        pipeline = self._ai_pipeline_provider()
        session_manager = self._get_database_session_manager()

        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            conversation_service = ConversationService(session)

            if conversation_id:
                conversation = await conversation_service.get(
                    conversation_id
                )

                if conversation is None:
                    raise ValueError("Conversation was not found.")
            else:
                conversation = await conversation_service.create(
                    title=message[:80] or "New Conversation"
                )
                conversation_id = str(conversation.id)

            # Preserve the conversation independently of AI generation.
            await session.commit()

            message_service = MessageService(session)
            memory_service = MemoryService(session)
            memory_retriever = MemoryRetriever(memory_service)
            context_injector = ContextInjector(memory_retriever)

            user_profile = None

            try:
                async with session.begin_nested():
                    profile_repository = UserProfileRepository(session)
                    profile_service = UserProfileService(
                        profile_repository
                    )

                    user_profile = await profile_service.extract_and_save(
                        message
                    )

            except Exception:
                logger.exception(
                    "Automatic user profile extraction failed."
                )

            # Restore persisted conversation history after application restart.
            context_manager = getattr(pipeline, "context_manager", None)

            if context_manager is not None:
                context = context_manager.get_context(conversation_id)

                if context.message_count == 0:
                    persisted_messages = await message_service.get_messages(
                        conversation_id
                    )

                    restored_history = []

                    for persisted_message in persisted_messages:
                        try:
                            role = MessageRole(persisted_message.role)
                        except ValueError:
                            continue

                        if role not in (
                            MessageRole.USER,
                            MessageRole.ASSISTANT,
                        ):
                            continue

                        restored_history.append(
                            AIMessage(
                                role=role,
                                content=persisted_message.content,
                            )
                        )

                    context.restore_history(restored_history)

            try:
                response = await pipeline.generate(
                    message,
                    message_service=message_service,
                    conversation_id=conversation_id,
                    context_injector=context_injector,
                    user_profile=user_profile,
                )

            except Exception as exc:
                logger.exception(
                    "AI generation failed for conversation %s.",
                    conversation_id,
                )

                # Roll back any incomplete generation transaction.
                await session.rollback()

                # Preserve the user's message even when generation fails.
                try:
                    recovery_message_service = MessageService(session)

                    await recovery_message_service.create(
                        conversation_id=conversation_id,
                        role="user",
                        content=message,
                    )

                    await session.commit()

                except Exception:
                    await session.rollback()

                    logger.exception(
                        "Failed to persist the user message after AI failure."
                    )

                    return {
                        "success": False,
                        "error": (
                            "AI generation failed and the user message "
                            "could not be saved."
                        ),
                        "conversation_id": conversation_id,
                        "user_message_saved": False,
                    }

                return {
                    "success": False,
                    "error": (
                        "Your message was saved, but S7VEN could not "
                        "generate a response. Please try again."
                    ),
                    "conversation_id": conversation_id,
                    "user_message_saved": True,
                }

            try:
                async with session.begin_nested():
                    memory_consolidator = MemoryConsolidator(
                        message_service=message_service,
                        memory_service=memory_service,
                    )

                    consolidation_result = (
                        await memory_consolidator.consolidate_detailed(
                            conversation_id
                        )
                    )

                logger.info(
                    (
                        "Automatic memory consolidation completed: "
                        "created=%d, reinforced=%d, updated=%d, "
                        "kept=%d, needs_review=%d."
                    ),
                    consolidation_result.created,
                    consolidation_result.reinforced,
                    consolidation_result.updated,
                    consolidation_result.kept,
                    consolidation_result.needs_review,
                )

            except Exception:
                logger.exception(
                    "Automatic memory consolidation failed."
                )

            await session.commit()

            return {
                "success": True,
                "message": message,
                "reply": response.content,
                "conversation_id": conversation_id,
                "model": response.model,
                "provider": response.provider,
                "finish_reason": response.finish_reason,
                "usage": response.usage,
            }


    # ------------------------------------------------------------------
    # Memory management
    # ------------------------------------------------------------------

    @staticmethod
    def _serialize_memory(memory: Any) -> dict[str, Any]:
        """Convert a persistent memory into frontend-safe data."""
        return {
            "id": str(memory.id),
            "conversation_id": memory.conversation_id,
            "content": memory.content,
            "category": memory.category,
            "importance": memory.importance,
            "created_at": (
                memory.created_at.isoformat()
                if memory.created_at is not None
                else None
            ),
            "updated_at": (
                memory.updated_at.isoformat()
                if memory.updated_at is not None
                else None
            ),
        }

    def list_memories(
        self,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return a paginated list of persistent memories."""
        if type(limit) is not int or not 1 <= limit <= 100:
            return {
                "success": False,
                "error": "Limit must be between 1 and 100.",
                "memories": [],
            }

        if type(offset) is not int or offset < 0:
            return {
                "success": False,
                "error": "Offset must be a non-negative integer.",
                "memories": [],
            }

        try:
            return self._run_async(
                self._list_memories_async(limit, offset)
            )
        except Exception:
            logger.exception("Failed to list memories.")
            return {
                "success": False,
                "error": "Failed to list memories.",
                "memories": [],
            }

    async def _get_memory_statistics_async(self) -> dict[str, Any]:
        """Retrieve aggregate statistics for persistent memories."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = MemoryService(session)
            statistics = await service.repository.get_statistics()

            return {
                "success": True,
                **statistics,
            }

    def get_memory_statistics(self) -> dict[str, Any]:
        """Return aggregate statistics for persistent memories."""
        try:
            return self._run_async(
                self._get_memory_statistics_async()
            )
        except Exception:
            logger.exception("Failed to retrieve memory statistics.")
            return {
                "success": False,
                "error": "Failed to retrieve memory statistics.",
            }

    async def _list_memories_async(
        self,
        limit: int,
        offset: int,
    ) -> dict[str, Any]:
        """Retrieve and serialize persistent memories."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = MemoryService(session)
            memories = await service.repository.get_all(
                limit=limit,
                offset=offset,
            )

            return {
                "success": True,
                "memories": [
                    self._serialize_memory(memory)
                    for memory in memories
                ],
            }

    def delete_memory(self, memory_id: str) -> dict[str, Any]:
        """Delete a persistent memory by ID."""
        if not isinstance(memory_id, str) or not memory_id.strip():
            return {
                "success": False,
                "error": "Memory ID must be a non-empty string.",
            }

        try:
            return self._run_async(
                self._delete_memory_async(memory_id.strip())
            )
        except Exception:
            logger.exception("Failed to delete memory.")
            return {
                "success": False,
                "error": "Failed to delete memory.",
            }

    async def _delete_memory_async(
        self,
        memory_id: str,
    ) -> dict[str, Any]:
        """Delete a memory and commit the transaction."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            service = MemoryService(session)

            if not await service.delete(memory_id):
                return {
                    "success": False,
                    "error": "Memory was not found.",
                }

            await session.commit()

            return {
                "success": True,
                "memory_id": memory_id,
            }

    # ------------------------------------------------------------------
    # User data management
    # ------------------------------------------------------------------

    def delete_all_user_data(self) -> dict[str, Any]:
        """Delete all persisted user data."""
        if self._user_data_deletion_service_provider is None:
            return {
                "success": False,
                "error": "User data deletion service is not configured.",
            }

        try:
            return self._run_async(
                self._delete_all_user_data_async()
            )
        except Exception:
            logger.exception("Failed to delete all user data.")
            return {
                "success": False,
                "error": "Failed to delete user data.",
            }


    async def _delete_all_user_data_async(self) -> dict[str, Any]:
        """Delete all user data and clear in-memory conversation contexts."""
        session_manager = self._get_database_session_manager()
        await self._initialize_database(session_manager)

        async with session_manager.session() as session:
            try:
                service = self._user_data_deletion_service_provider(
                    session=session,
                )

                deleted_counts = await service.delete_all()
                await session.commit()

            except Exception:
                await session.rollback()
                raise

        # Clear in-memory contexts only after successful database deletion.
        try:
            if self._ai_pipeline_provider is not None:
                pipeline = self._ai_pipeline_provider()
                context_manager = getattr(pipeline, "context_manager", None)

                if context_manager is not None:
                    context_manager.clear_all()
        except Exception:
            logger.exception(
                "User data was deleted, but conversation contexts "
                "could not be cleared."
            )

        return {
            "success": True,
            "deleted": deleted_counts,
        }

    # ------------------------------------------------------------------
    # Voice configuration
    # ------------------------------------------------------------------

    def _get_voice_config(self) -> Any | None:
        """Return the current voice configuration."""
        if self._voice_config_provider is None:
            return None

        return self._voice_config_provider()

    def get_voice_settings(self) -> dict[str, Any]:
        """Return public voice interaction settings."""
        config = self._get_voice_config()

        if config is None:
            return {
                "success": False,
                "error": "Voice configuration is unavailable.",
            }

        return {
            "success": True,
            "enabled": config.enabled,
            "input_enabled": config.input_enabled,
            "output_enabled": config.output_enabled,
            "speech_voice": config.speech_voice,
            "speech_rate": config.speech_rate,
            "wake_word_enabled": config.wake_word_enabled,
            "wake_word": config.wake_word,
            "vad_enabled": config.vad_enabled,
        }

    @staticmethod
    def _get_speech_speed(config: Any) -> float:
        """Convert configured speech rate into a TTS speed multiplier."""
        return config.speech_rate / 175.0

    # ------------------------------------------------------------------
    # Voice assistant
    # ------------------------------------------------------------------

    def get_voice_status(self) -> dict[str, Any]:
        """Return the current voice interaction status."""
        if self._voice_assistant_provider is None:
            return {
                "success": False,
                "enabled": False,
                "state": "unavailable",
                "error": "Voice assistant is not configured.",
            }

        try:
            assistant = self._voice_assistant_provider()

            return {
                "success": True,
                "enabled": True,
                "state": assistant.state.value,
                "interrupted": assistant.is_interrupted,
            }
        except Exception as exc:
            return {
                "success": False,
                "enabled": False,
                "state": "error",
                "error": str(exc),
            }

    def interrupt_voice(self) -> dict[str, Any]:
        """Interrupt the current voice operation."""
        if self._voice_assistant_provider is None:
            return {
                "success": False,
                "error": "Voice assistant is not configured.",
            }

        try:
            assistant = self._voice_assistant_provider()
            assistant.interrupt()

            return {
                "success": True,
                "state": assistant.state.value,
                "message": "Voice operation interrupted.",
            }
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    # ------------------------------------------------------------------
    # Audio processing
    # ------------------------------------------------------------------

    def process_audio(
        self,
        payload: str,
        audio_format: str,
        sample_rate: int = 24000,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        """Process audio through the synchronous JavaScript bridge."""
        try:
            return self._run_async(
                self._process_audio_async(
                    payload=payload,
                    audio_format=audio_format,
                    sample_rate=sample_rate,
                    conversation_id=conversation_id,
                )
            )
        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    async def _process_audio_async(
        self,
        payload: str,
        audio_format: str,
        sample_rate: int = 24000,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        """Process audio through the shared conversation pipeline."""
        if self._voice_assistant_provider is None:
            return {
                "success": False,
                "error": "Voice assistant is not configured.",
            }

        try:
            config = self._get_voice_config()

            if config is not None:
                if not config.enabled:
                    return {
                        "success": False,
                        "error": "Voice interaction is disabled.",
                    }

                if not config.input_enabled:
                    return {
                        "success": False,
                        "error": "Voice input is disabled.",
                    }

            selected_format = AudioFormat(audio_format)

            audio = self._audio_decoder.decode(
                payload=payload,
                audio_format=selected_format,
                sample_rate=sample_rate,
            )

            self._audio_validator.validate(audio)

            assistant = self._voice_assistant_provider()

            transcription = await assistant.transcribe_audio(audio)

            conversation_result = await self._send_message_async(
                message=transcription.text,
                conversation_id=conversation_id,
            )

            if not conversation_result.get("success"):
                return {
                    "success": False,
                    "error": conversation_result.get(
                        "error",
                        "AI generation failed.",
                    ),
                    "transcription": transcription.text,
                    "conversation_id": conversation_result.get(
                        "conversation_id"
                    ),
                    "user_message_saved": conversation_result.get(
                        "user_message_saved",
                        False,
                    ),
                }

            response = GenerationResponse(
                content=conversation_result["reply"],
                model=conversation_result["model"],
                provider=conversation_result["provider"],
                finish_reason=conversation_result.get("finish_reason"),
                usage=conversation_result.get("usage"),
            )

            speech_audio = None

            if config is None or config.output_enabled:
                speech_audio = await assistant.synthesize_response(
                    response,
                    voice=(
                        config.speech_voice
                        if config is not None
                        else "alloy"
                    ),
                    speed=(
                        self._get_speech_speed(config)
                        if config is not None
                        else 1.0
                    ),
                )

            return {
                "success": True,
                "transcription": transcription.text,
                "response": response.content,
                "conversation_id": conversation_result["conversation_id"],
                "audio": (
                    base64.b64encode(speech_audio).decode("ascii")
                    if speech_audio is not None
                    else None
                ),
                "audio_format": (
                    "mp3" if speech_audio is not None else None
                ),
                "model": response.model,
                "provider": response.provider,
                "finish_reason": response.finish_reason,
                "usage": response.usage,
            }

        except (ValueError, TypeError) as exc:
            return {
                "success": False,
                "error": str(exc),
            }
        except Exception as exc:
            logger.exception("Voice interaction failed.")
            return {
                "success": False,
                "error": str(exc),
            }

    # ------------------------------------------------------------------
    # Application settings
    # ------------------------------------------------------------------

    def get_settings(self) -> dict[str, Any]:
        """Return the current application settings."""
        if self._config_manager_provider is None:
            return {
                "success": False,
                "error": "Configuration manager is not configured.",
            }

        try:
            return {
                "success": True,
                "language": "en",
                "launch_on_startup": is_startup_enabled(),
                "theme": "light",
                "font_size": "medium",
            }

        except Exception:
            logger.exception("Failed to retrieve application settings.")
            return {
                "success": False,
                "error": "Failed to retrieve application settings.",
            }

    def save_settings(
        self,
        settings: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Save supported application settings."""
        if self._config_manager_provider is None:
            return {
                "success": False,
                "error": "Configuration manager is not configured.",
            }

        if not isinstance(settings, Mapping):
            return {
                "success": False,
                "error": "Settings must be an object.",
            }

        startup_enabled = settings.get("launch_on_startup")

        if not isinstance(startup_enabled, bool):
            return {
                "success": False,
                "error": "Launch on startup must be a boolean.",
            }

        previous_startup = is_startup_enabled()

        try:
            config_manager = self._config_manager_provider()

            if startup_enabled:
                enable_startup()
            else:
                disable_startup()

            try:
                config_manager.save_runtime_auto_start(
                    startup_enabled
                )
                config_manager.reload()

            except Exception:
                if previous_startup:
                    enable_startup()
                else:
                    disable_startup()

                raise

            return {
                "success": True,
                "language": "en",
                "launch_on_startup": is_startup_enabled(),
                "theme": "light",
                "font_size": "medium",
                "message": "Settings saved successfully.",
            }

        except Exception:
            logger.exception("Failed to save application settings.")
            return {
                "success": False,
                "error": "Failed to save application settings.",
            }