
"""End-to-end tests for the S7VEN conversation pipeline."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest

import seven.gui.bridge as bridge_module
from seven.core.ai.engine import AIEngine
from seven.core.ai.models import GenerationResponse, MessageRole
from seven.core.ai.pipeline import AIResponsePipeline
from seven.core.ai.prompts import DEFAULT_PROMPTS, PromptManager
from seven.core.ai.providers.openai_provider import OpenAIProvider
from seven.core.ai.request_factory import GenerationRequestFactory
from seven.core.config.config_schema import AIConfig
from seven.core.conversations.memory_service import MemoryService
from seven.core.conversations.message_service import MessageService
from seven.core.conversations.user_profile_contracts import (
    UserPreference,
    UserProfile,
)
from seven.core.database.repositories.user_profile_repository import (
    UserProfileRepository,
)
from seven.core.ai.context_manager import ConversationContextManager




class FakeNestedTransaction:
    """Simulate a nested database transaction."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False


class FakeSession:
    """Provide the asynchronous session operations required by the bridge."""

    def __init__(self):
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.nested_transaction_count = 0

    def begin_nested(self):
        self.nested_transaction_count += 1
        return FakeNestedTransaction()


class FakeSessionContext:
    """Provide an asynchronous session context manager."""

    def __init__(self, session):
        self._session = session

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False


class FakeSessionManager:
    """Provide a fake database session manager."""

    def __init__(self, session):
        self._session = session

    def session(self):
        return FakeSessionContext(self._session)


class FakeMemoryConsolidator:
    """Provide a deterministic memory consolidation result."""

    def __init__(self, message_service, memory_service):
        self.message_service = message_service
        self.memory_service = memory_service

    async def consolidate_detailed(self, conversation_id):
        return SimpleNamespace(
            created=0,
            reinforced=0,
            updated=0,
            kept=0,
            needs_review=0,
        )


@pytest.fixture
def end_to_end_components(monkeypatch):
    """Build the real profile service and AI pipeline."""

    session = FakeSession()
    session_manager = FakeSessionManager(session)

    conversation_service = SimpleNamespace(
        get=AsyncMock(
            return_value=SimpleNamespace(id="conversation-1")
        ),
        create=AsyncMock(),
    )

    message_service = AsyncMock(spec=MessageService)

    profile_repository = AsyncMock(spec=UserProfileRepository)

    persisted_profile = UserProfile(
        preferences=(
            UserPreference(
                key="communication",
                value="prefers concise responses",
                confidence=0.95,
            ),
        ),
    )

    # Match the real repository contract:
    # save_profile() returns the persisted profile snapshot.
    profile_repository.save_profile = AsyncMock(
        return_value=persisted_profile,
    )
    profile_repository.get_profile = AsyncMock(
        return_value=persisted_profile,
    )

    memory_service = MemoryService(session=AsyncMock())

    memory_service._repository.search = AsyncMock(
        return_value=[
            SimpleNamespace(
                id="memory-1",
                content=(
                    "S7VEN is a personal AI assistant "
                    "built with Python."
                ),
                category="project",
                importance=1.0,
                created_at=datetime.now(timezone.utc),
            )
        ]
    )

    config = AIConfig()

    request_factory = GenerationRequestFactory(
        config=config,
        prompt_manager=PromptManager(DEFAULT_PROMPTS),
    )

    provider = OpenAIProvider(api_key="test-api-key")

    provider.generate = AsyncMock(
        return_value=GenerationResponse(
            content="S7VEN is a personal AI assistant built with Python.",
            model="gpt-4o-mini",
            provider="openai",
        )
    )

    pipeline = AIResponsePipeline(
        engine=AIEngine(provider),
        request_factory=request_factory,
    )

    monkeypatch.setattr(
        bridge_module,
        "ConversationService",
        lambda database_session: conversation_service,
    )
    monkeypatch.setattr(
        bridge_module,
        "MessageService",
        lambda database_session: message_service,
    )
    monkeypatch.setattr(
        bridge_module,
        "MemoryService",
        lambda database_session: memory_service,
    )
    monkeypatch.setattr(
        bridge_module,
        "UserProfileRepository",
        lambda database_session: profile_repository,
    )
    monkeypatch.setattr(
        bridge_module,
        "MemoryConsolidator",
        FakeMemoryConsolidator,
    )

    bridge = bridge_module.FrontendBridge(
        ai_pipeline_provider=lambda: pipeline,
        database_session_manager_provider=lambda: session_manager,
    )

    return {
        "bridge": bridge,
        "pipeline": pipeline,
        "provider": provider,
        "session": session,
        "profile_repository": profile_repository,
        "persisted_profile": persisted_profile,
        "memory_service": memory_service,
        "message_service": message_service,
    }


@pytest.mark.asyncio
async def test_end_to_end_extracts_profile_and_personalizes_response(
    end_to_end_components,
) -> None:
    components = end_to_end_components

    result = await components["bridge"]._send_message_async(
        message=(
            "I prefer concise responses. "
            "Explain S7VEN's Python architecture."
        ),
        conversation_id="conversation-1",
    )

    assert result["success"] is True
    assert result["reply"] == (
        "S7VEN is a personal AI assistant built with Python."
    )

    repository = components["profile_repository"]

    repository.save_profile.assert_awaited_once()

    extracted_profile = repository.save_profile.await_args.args[0]

    assert isinstance(extracted_profile, UserProfile)
    assert any(
        "concise" in str(preference.value).casefold()
        for preference in extracted_profile.preferences
    )

    request = components["provider"].generate.call_args.args[0]

    memory_messages = [
        message
        for message in request.messages
        if (
            message.role is MessageRole.SYSTEM
            and "S7VEN is a personal AI assistant" in message.content
        )
    ]

    personalization_messages = [
        message
        for message in request.messages
        if (
            message.role is MessageRole.SYSTEM
            and "Response style instructions:" in message.content
        )
    ]

    assert len(memory_messages) == 1
    assert len(personalization_messages) == 1

    personalization_context = personalization_messages[0].content

    assert "Keep communication concise" in personalization_context

    assert request.messages[-1].role is MessageRole.USER
    assert request.messages[-1].content == (
        "I prefer concise responses. "
        "Explain S7VEN's Python architecture."
    )

    components["memory_service"]._repository.search.assert_awaited_once()

    assert components["pipeline"].context.message_count == 2
    assert components["session"].nested_transaction_count == 2

    components["session"].commit.assert_has_awaits(
        [call(), call()]
    )
    assert components["session"].commit.await_count == 2
    components["session"].rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_end_to_end_reuses_existing_profile(
    end_to_end_components,
) -> None:
    components = end_to_end_components
    repository = components["profile_repository"]

    result = await components["bridge"]._send_message_async(
        message="Explain S7VEN's Python architecture.",
        conversation_id="conversation-1",
    )

    assert result["success"] is True

    repository.get_profile.assert_awaited_once()
    repository.save_profile.assert_not_awaited()

    request = components["provider"].generate.call_args.args[0]

    personalization_messages = [
        message
        for message in request.messages
        if (
            message.role is MessageRole.SYSTEM
            and "Response style instructions:" in message.content
        )
    ]

    assert len(personalization_messages) == 1
    assert "Keep communication concise" in (
        personalization_messages[0].content
    )

    assert components["pipeline"].context.message_count == 2
    components["session"].commit.assert_has_awaits(
    [call(), call()]
    )
    assert components["session"].commit.await_count == 2


@pytest.mark.asyncio
async def test_end_to_end_keeps_ai_available_without_saved_profile(
    end_to_end_components,
) -> None:
    components = end_to_end_components
    repository = components["profile_repository"]

    repository.get_profile.return_value = UserProfile()

    result = await components["bridge"]._send_message_async(
        message="What is S7VEN?",
        conversation_id="conversation-1",
    )

    assert result["success"] is True

    request = components["provider"].generate.call_args.args[0]

    personalization_messages = [
        message
        for message in request.messages
        if (
            message.role is MessageRole.SYSTEM
            and "Response style instructions:" in message.content
        )
    ]

    assert personalization_messages == []
    assert components["pipeline"].context.message_count == 2
    components["session"].commit.assert_has_awaits(
    [call(), call()]
    )
    assert components["session"].commit.await_count == 2


@pytest.mark.asyncio
async def test_end_to_end_preserves_user_message_when_generation_fails(
    end_to_end_components,
) -> None:
    components = end_to_end_components
    pipeline = components["pipeline"]
    message_service = components["message_service"]

    pipeline._engine.generate = AsyncMock(
        side_effect=RuntimeError("Provider unavailable.")
    )

    result = await components["bridge"]._send_message_async(
        message="Explain S7VEN architecture.",
        conversation_id="conversation-1",
    )

    assert result["success"] is False
    assert result["user_message_saved"] is True
    assert result["conversation_id"] == "conversation-1"

    message_service.create.assert_awaited_once_with(
        conversation_id="conversation-1",
        role="user",
        content="Explain S7VEN architecture.",
    )

    assert components["session"].rollback.await_count == 1
    assert components["session"].commit.await_count == 2
    assert pipeline.context.message_count == 0


@pytest.mark.asyncio
async def test_end_to_end_restores_persisted_conversation_history(
    end_to_end_components,
) -> None:
    components = end_to_end_components
    message_service = components["message_service"]
    pipeline = components["pipeline"]
    context_manager = ConversationContextManager()
    pipeline._context_manager = context_manager
    provider = components["provider"]

    message_service.get_messages.return_value = [
        SimpleNamespace(
            role="user",
            content="What is S7VEN?",
        ),
        SimpleNamespace(
            role="assistant",
            content="S7VEN is a private AI companion.",
        ),
    ]

    result = await components["bridge"]._send_message_async(
        message="Explain its architecture.",
        conversation_id="conversation-1",
    )

    assert result["success"] is True

    message_service.get_messages.assert_awaited_once_with(
        "conversation-1"
    )

    request = provider.generate.call_args.args[0]

    conversation_messages = [
        message
        for message in request.messages
        if message.role in (MessageRole.USER, MessageRole.ASSISTANT)
    ]

    assert [
        (message.role, message.content)
        for message in conversation_messages
    ] == [
        (MessageRole.USER, "What is S7VEN?"),
        (
            MessageRole.ASSISTANT,
            "S7VEN is a private AI companion.",
        ),
        (MessageRole.USER, "Explain its architecture."),
    ]

    restored_context = context_manager.get_context("conversation-1")

    assert restored_context.message_count == 4


@pytest.mark.asyncio
async def test_end_to_end_keeps_conversation_histories_isolated(
    end_to_end_components,
) -> None:
    components = end_to_end_components
    pipeline = components["pipeline"]
    provider = components["provider"]

    context_manager = ConversationContextManager()
    pipeline._context_manager = context_manager

    first_result = await components["bridge"]._send_message_async(
        message="Message for conversation A.",
        conversation_id="conversation-a",
    )

    second_result = await components["bridge"]._send_message_async(
        message="Message for conversation B.",
        conversation_id="conversation-b",
    )

    assert first_result["success"] is True
    assert second_result["success"] is True

    context_a = context_manager.get_context("conversation-a")
    context_b = context_manager.get_context("conversation-b")

    assert context_a.message_count == 2
    assert context_b.message_count == 2

    assert [
        message.content for message in context_a.history
    ] == [
        "Message for conversation A.",
        "S7VEN is a personal AI assistant built with Python.",
    ]

    assert [
        message.content for message in context_b.history
    ] == [
        "Message for conversation B.",
        "S7VEN is a personal AI assistant built with Python.",
    ]

    first_request = provider.generate.call_args_list[0].args[0]
    second_request = provider.generate.call_args_list[1].args[0]

    assert first_request.messages[-1].content == (
        "Message for conversation A."
    )
    assert second_request.messages[-1].content == (
        "Message for conversation B."
    )


@pytest.mark.asyncio
async def test_end_to_end_persists_voice_conversation(
    end_to_end_components,
    monkeypatch,
):
    """Persist voice transcription and AI response in the shared pipeline."""
    components = end_to_end_components

    bridge = components["bridge"]
    pipeline = components["pipeline"]
    message_service = components["message_service"]

    pipeline._context_manager = ConversationContextManager()

    assistant = SimpleNamespace(
        transcribe_audio=AsyncMock(
            return_value=SimpleNamespace(
                text="How is the S7VEN project progressing?"
            )
        ),
        synthesize_response=AsyncMock(),
    )

    bridge._voice_assistant_provider = lambda: assistant

    monkeypatch.setattr(
        bridge,
        "_get_voice_config",
        lambda: SimpleNamespace(
            enabled=True,
            input_enabled=True,
            output_enabled=False,
        ),
    )

    monkeypatch.setattr(
        bridge._audio_decoder,
        "decode",
        lambda **kwargs: SimpleNamespace(),
    )

    monkeypatch.setattr(
        bridge._audio_validator,
        "validate",
        lambda audio: None,
    )

    result = await bridge._process_audio_async(
        payload="test-audio-payload",
        audio_format="webm",
        sample_rate=24000,
        conversation_id="conversation-1",
    )

    assert result["success"] is True
    assert result["conversation_id"] == "conversation-1"
    assert result["transcription"] == (
        "How is the S7VEN project progressing?"
    )
    assert result["response"] == (
        "S7VEN is a personal AI assistant built with Python."
    )

    assistant.transcribe_audio.assert_awaited_once()

    assert message_service.create.await_count == 2
    assert message_service.create.await_args_list == [
        call(
            conversation_id="conversation-1",
            role=MessageRole.USER.value,
            content="How is the S7VEN project progressing?",
        ),
        call(
            conversation_id="conversation-1",
            role=MessageRole.ASSISTANT.value,
            content="S7VEN is a personal AI assistant built with Python.",
        ),
    ]

    context = pipeline.context_manager.get_context("conversation-1")

    assert context.message_count == 2
    assert context.history[0].content == (
        "How is the S7VEN project progressing?"
    )
    assert context.history[1].content == (
        "S7VEN is a personal AI assistant built with Python."
    )

    assistant.synthesize_response.assert_not_awaited()
