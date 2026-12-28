
"""Tests for user data deletion through the frontend bridge."""

from unittest.mock import AsyncMock, MagicMock

from seven.gui.bridge import FrontendBridge


def test_delete_all_user_data_without_provider() -> None:
    bridge = FrontendBridge()

    result = bridge.delete_all_user_data()

    assert result["success"] is False
    assert result["error"] == (
        "User data deletion service is not configured."
    )


def test_delete_all_user_data_commits_transaction() -> None:
    session = AsyncMock()
    manager = MagicMock()
    manager.is_initialized = True
    manager.session.return_value.__aenter__.return_value = session

    counts = {
        "messages": 3,
        "memories": 2,
        "conversations": 1,
        "profile_attributes": 1,
        "preferences": 1,
    }

    service = MagicMock()
    service.delete_all = AsyncMock(return_value=counts)
    provider = MagicMock(return_value=service)

    bridge = FrontendBridge(
        database_session_manager_provider=lambda: manager,
        user_data_deletion_service_provider=provider,
    )

    result = bridge.delete_all_user_data()

    assert result == {"success": True, "deleted": counts}
    provider.assert_called_once_with(session=session)
    service.delete_all.assert_awaited_once()
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()


def test_delete_all_user_data_rolls_back_on_failure() -> None:
    session = AsyncMock()
    manager = MagicMock()
    manager.is_initialized = True
    manager.session.return_value.__aenter__.return_value = session

    service = MagicMock()
    service.delete_all = AsyncMock(
        side_effect=RuntimeError("Deletion failed.")
    )

    bridge = FrontendBridge(
        database_session_manager_provider=lambda: manager,
        user_data_deletion_service_provider=lambda **kwargs: service,
    )

    result = bridge.delete_all_user_data()

    assert result["success"] is False
    assert result["error"] == "Failed to delete user data."
    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()
