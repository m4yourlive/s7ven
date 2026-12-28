import pytest

from seven.core.ai.context_manager import (
    ConversationContext,
    ConversationContextManager,
)
from seven.core.ai.models import AIMessage, MessageRole


def test_contexts_are_isolated_between_conversations():
    manager = ConversationContextManager()

    context_a = manager.get_context("conversation-a")
    context_b = manager.get_context("conversation-b")

    context_a.add_user_message("Message A")
    context_b.add_user_message("Message B")

    assert context_a.history[0].content == "Message A"
    assert context_b.history[0].content == "Message B"
    assert context_a is not context_b


def test_restore_history_replaces_existing_history():
    context = ConversationContext()

    context.add_user_message("Old message")

    context.restore_history([
        AIMessage(role=MessageRole.USER, content="Restored message"),
        AIMessage(role=MessageRole.ASSISTANT, content="Restored reply"),
    ])

    assert len(context.history) == 2
    assert context.history[0].content == "Restored message"
    assert context.history[1].content == "Restored reply"


def test_restore_history_respects_max_messages():
    context = ConversationContext(max_messages=2)

    context.restore_history([
        AIMessage(role=MessageRole.USER, content="First"),
        AIMessage(role=MessageRole.ASSISTANT, content="Second"),
        AIMessage(role=MessageRole.USER, content="Third"),
    ])

    assert len(context.history) == 2
    assert [message.content for message in context.history] == [
        "Second",
        "Third",
    ]


def test_restore_history_rejects_system_messages():
    context = ConversationContext()

    with pytest.raises(ValueError):
        context.restore_history([
            AIMessage(role=MessageRole.SYSTEM, content="System prompt"),
        ])


def test_context_manager_clear_does_not_affect_other_conversations():
    manager = ConversationContextManager()

    context_a = manager.get_context("conversation-a")
    context_b = manager.get_context("conversation-b")

    context_a.add_user_message("Message A")
    context_b.add_user_message("Message B")

    assert manager.clear_context("conversation-a") is True

    assert context_a.message_count == 0
    assert context_b.message_count == 1


def test_context_manager_rejects_empty_conversation_id():
    manager = ConversationContextManager()

    with pytest.raises(ValueError):
        manager.get_context(" ")
