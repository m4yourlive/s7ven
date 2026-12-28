
"""User data deletion service."""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from seven.core.database.models import (
    Conversation,
    Memory,
    Message,
    UserPreferenceRecord,
    UserProfileAttributeRecord,
)


class UserDataDeletionService:
    """Delete all persisted user data."""

    def __init__(self, session: AsyncSession) -> None:
        """Initialize the user data deletion service."""
        if not isinstance(session, AsyncSession):
            raise TypeError("Session must be an AsyncSession.")

        self._session = session

    async def delete_all(self) -> dict[str, int]:
        """Delete all conversations, messages, memories, and profile data.

        The caller owns the transaction and must commit or roll it back.
        """
        deleted_counts: dict[str, int] = {}

        deletion_order = (
            ("messages", Message),
            ("memories", Memory),
            ("conversations", Conversation),
            ("profile_attributes", UserProfileAttributeRecord),
            ("preferences", UserPreferenceRecord),
        )

        for name, model in deletion_order:
            result = await self._session.execute(
                delete(model)
            )
            deleted_counts[name] = max(result.rowcount or 0, 0)

        await self._session.flush()

        return deleted_counts
