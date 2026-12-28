
"""Tests for the user data deletion service provider."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from seven.core.conversations.user_data_deletion_service import (
    UserDataDeletionService,
)
from seven.core.di.container import SevenContainer


def test_user_data_deletion_provider_uses_supplied_session() -> None:
    container = SevenContainer()
    session = AsyncSession()

    service = container.user_data_deletion_service(session=session)

    assert isinstance(service, UserDataDeletionService)
    assert service._session is session


def test_user_data_deletion_provider_requires_async_session() -> None:
    container = SevenContainer()

    with pytest.raises(TypeError, match="AsyncSession"):
        container.user_data_deletion_service(session=None)
