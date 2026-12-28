
"""Tests for complete user data deletion."""

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from seven.core.conversations.user_data_deletion_service import (
    UserDataDeletionService,
)
from seven.core.database import Base
from seven.core.database.models import (
    Conversation,
    Memory,
    Message,
    UserPreferenceRecord,
    UserProfileAttributeRecord,
)


@pytest_asyncio.fixture
async def database():
    """Provide an isolated database for deletion tests."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:"
    )

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )

    yield session_factory

    await engine.dispose()


async def seed_user_data(session):
    """Insert representative user data into every managed table."""
    conversation = Conversation(title="Test conversation")
    session.add(conversation)
    await session.flush()

    session.add(
        Message(
            conversation_id=conversation.id,
            role="user",
            content="Hello S7VEN.",
        )
    )

    session.add(
        Memory(
            conversation_id=conversation.id,
            content="Prefers concise answers.",
            category="preference",
            importance=0.9,
        )
    )

    session.add(
        UserProfileAttributeRecord(
            key="occupation",
            value="student",
            confidence=1.0,
            source="explicit",
        )
    )

    session.add(
        UserPreferenceRecord(
            key="communication",
            value="concise",
            confidence=1.0,
            source="explicit",
        )
    )

    await session.flush()


@pytest.mark.asyncio
async def test_delete_all_removes_every_user_data_record(database):
    async with database() as session:
        await seed_user_data(session)
        await session.commit()

    async with database() as session:
        service = UserDataDeletionService(session)
        deleted_counts = await service.delete_all()

        assert deleted_counts == {
            "messages": 1,
            "memories": 1,
            "conversations": 1,
            "profile_attributes": 1,
            "preferences": 1,
        }

        await session.commit()

    async with database() as session:
        models = (
            Message,
            Memory,
            Conversation,
            UserProfileAttributeRecord,
            UserPreferenceRecord,
        )

        for model in models:
            result = await session.execute(
                select(func.count()).select_from(model)
            )
            assert result.scalar_one() == 0


@pytest.mark.asyncio
async def test_delete_all_can_be_rolled_back(database):
    async with database() as session:
        await seed_user_data(session)
        await session.commit()

    async with database() as session:
        service = UserDataDeletionService(session)
        await service.delete_all()
        await session.rollback()

    async with database() as session:
        models = (
            Message,
            Memory,
            Conversation,
            UserProfileAttributeRecord,
            UserPreferenceRecord,
        )

        for model in models:
            result = await session.execute(
                select(func.count()).select_from(model)
            )
            assert result.scalar_one() == 1


@pytest.mark.asyncio
async def test_delete_all_handles_empty_database(database):
    async with database() as session:
        service = UserDataDeletionService(session)

        deleted_counts = await service.delete_all()

        assert deleted_counts == {
            "messages": 0,
            "memories": 0,
            "conversations": 0,
            "profile_attributes": 0,
            "preferences": 0,
        }
