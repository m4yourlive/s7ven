
"""Tests for memory management through the frontend bridge."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import seven.gui.bridge as bridge_module
from seven.gui.bridge import FrontendBridge


@pytest.mark.parametrize("limit", [0, 101, True, "10"])
def test_list_memories_rejects_invalid_limit(limit) -> None:
    result = FrontendBridge().list_memories(limit=limit)

    assert result["success"] is False
    assert result["memories"] == []


@pytest.mark.parametrize("offset", [-1, True, "0"])
def test_list_memories_rejects_invalid_offset(offset) -> None:
    result = FrontendBridge().list_memories(offset=offset)

    assert result["success"] is False
    assert result["memories"] == []


@pytest.mark.parametrize("memory_id", ["", "  ", None, 123])
def test_delete_memory_rejects_invalid_id(memory_id) -> None:
    result = FrontendBridge().delete_memory(memory_id)

    assert result["success"] is False


def test_list_memories_serializes_results(monkeypatch) -> None:
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    memory = SimpleNamespace(
        id="memory-1",
        conversation_id=None,
        content="Prefers concise responses.",
        category="preference",
        importance=4,
        created_at=timestamp,
        updated_at=timestamp,
    )

    service = MagicMock()
    service.repository.get_all = AsyncMock(return_value=[memory])
    monkeypatch.setattr(
        bridge_module, "MemoryService", lambda session: service
    )

    manager = MagicMock()
    manager.is_initialized = True
    bridge = FrontendBridge(
        database_session_manager_provider=lambda: manager
    )

    result = bridge.list_memories(limit=10, offset=2)

    assert result["success"] is True
    assert result["memories"][0]["content"] == memory.content
    assert result["memories"][0]["created_at"] == timestamp.isoformat()
    service.repository.get_all.assert_awaited_once_with(
        limit=10, offset=2
    )


def test_delete_memory_commits(monkeypatch) -> None:
    session = AsyncMock()
    manager = MagicMock()
    manager.is_initialized = True
    manager.session.return_value.__aenter__.return_value = session

    service = MagicMock()
    service.delete = AsyncMock(return_value=True)
    monkeypatch.setattr(
        bridge_module, "MemoryService", lambda session: service
    )

    bridge = FrontendBridge(
        database_session_manager_provider=lambda: manager
    )

    result = bridge.delete_memory(" memory-1 ")

    assert result == {"success": True, "memory_id": "memory-1"}
    service.delete.assert_awaited_once_with("memory-1")
    session.commit.assert_awaited_once()


def test_delete_missing_memory_does_not_commit(monkeypatch) -> None:
    session = AsyncMock()
    manager = MagicMock()
    manager.is_initialized = True
    manager.session.return_value.__aenter__.return_value = session

    service = MagicMock()
    service.delete = AsyncMock(return_value=False)
    monkeypatch.setattr(
        bridge_module, "MemoryService", lambda session: service
    )

    bridge = FrontendBridge(
        database_session_manager_provider=lambda: manager
    )

    result = bridge.delete_memory("missing")

    assert result["success"] is False
    assert result["error"] == "Memory was not found."
    session.commit.assert_not_awaited()
