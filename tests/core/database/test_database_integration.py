
"""End-to-end database integration tests."""

import pytest
import pytest_asyncio
from sqlalchemy import String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from seven.core.database import Base, DatabaseConfig, DatabaseManager
from seven.core.database.models import Conversation, Memory, Message
from seven.core.database.repositories import BaseRepository


class IntegrationTestModel(Base):
    """Model used for database integration tests."""

    __tablename__ = "test_database_integration_model"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


@pytest.fixture
def database_config(tmp_path):
    """Provide an isolated database configuration."""
    return DatabaseConfig(
        data_directory=tmp_path / "database",
        database_name="integration_test.db",
    )


@pytest_asyncio.fixture
async def database_manager(database_config):
    """Provide an initialized database manager."""
    manager = DatabaseManager(database_config)

    await manager.initialize()

    async with manager.engine.begin() as connection:
        await connection.run_sync(
            lambda sync_connection: Base.metadata.create_all(
                sync_connection,
                tables=[
                    IntegrationTestModel.__table__,
                    Conversation.__table__,
                    Message.__table__,
                    Memory.__table__,
                ],
            )
        )

    yield manager

    await manager.dispose()


@pytest.mark.asyncio
async def test_repository_data_persists_after_commit(
    database_manager,
) -> None:
    async with database_manager.session_manager.session() as session:
        repository = BaseRepository(
            session,
            IntegrationTestModel,
        )

        entity = await repository.add(
            IntegrationTestModel(name="S7VEN")
        )

        entity_id = entity.id
        await session.commit()

    async with database_manager.session_manager.session() as session:
        repository = BaseRepository(
            session,
            IntegrationTestModel,
        )

        result = await repository.get_by_id(entity_id)

        assert result is not None
        assert result.name == "S7VEN"


@pytest.mark.asyncio
async def test_uncommitted_data_is_rolled_back(
    database_manager,
) -> None:
    async with database_manager.session_manager.session() as session:
        repository = BaseRepository(
            session,
            IntegrationTestModel,
        )

        await repository.add(
            IntegrationTestModel(name="Uncommitted")
        )

    async with database_manager.session_manager.session() as session:
        result = await session.execute(
            select(IntegrationTestModel).where(
                IntegrationTestModel.name == "Uncommitted"
            )
        )

        assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_repository_update_and_delete(
    database_manager,
) -> None:
    async with database_manager.session_manager.session() as session:
        repository = BaseRepository(
            session,
            IntegrationTestModel,
        )

        entity = await repository.add(
            IntegrationTestModel(name="Original")
        )

        await repository.update(
            entity,
            {"name": "Updated"},
        )

        await session.commit()

        entity_id = entity.id

    async with database_manager.session_manager.session() as session:
        repository = BaseRepository(
            session,
            IntegrationTestModel,
        )

        entity = await repository.get_by_id(entity_id)

        assert entity is not None
        assert entity.name == "Updated"

        await repository.delete(entity)
        await session.commit()

        assert await repository.get_by_id(entity_id) is None


@pytest.mark.asyncio
async def test_deleting_conversation_cascades_to_messages(
    database_manager,
) -> None:
    async with database_manager.session_manager.session() as session:
        conversation = Conversation(title="Conversation to delete")
        session.add(conversation)
        await session.flush()

        conversation_id = conversation.id
        message_ids = []

        for content in ("First message", "Second message"):
            message = Message(
                conversation_id=conversation_id,
                role="user",
                content=content,
            )
            session.add(message)
            await session.flush()
            message_ids.append(message.id)

        await session.commit()

    async with database_manager.session_manager.session() as session:
        await session.execute(
            delete(Conversation).where(
                Conversation.id == conversation_id
            )
        )
        await session.commit()

    async with database_manager.session_manager.session() as session:
        for message_id in message_ids:
            assert await session.get(Message, message_id) is None


@pytest.mark.asyncio
async def test_deleting_conversation_preserves_memory_without_source(
    database_manager,
) -> None:
    async with database_manager.session_manager.session() as session:
        conversation = Conversation(title="Memory source")
        session.add(conversation)
        await session.flush()

        memory = Memory(
            conversation_id=conversation.id,
            content="User prefers concise answers.",
            category="preference",
            importance=0.9,
        )
        session.add(memory)
        await session.flush()

        conversation_id = conversation.id
        memory_id = memory.id

        await session.commit()

    async with database_manager.session_manager.session() as session:
        await session.execute(
            delete(Conversation).where(
                Conversation.id == conversation_id
            )
        )
        await session.commit()

    async with database_manager.session_manager.session() as session:
        preserved_memory = await session.get(Memory, memory_id)

        assert preserved_memory is not None
        assert preserved_memory.content == "User prefers concise answers."
        assert preserved_memory.conversation_id is None


@pytest.mark.asyncio
async def test_bridge_lists_and_deletes_persisted_memory(
    database_manager,
) -> None:
    from seven.gui.bridge import FrontendBridge

    async with database_manager.session_manager.session() as session:
        memory = Memory(
            content="User prefers concise answers.",
            category="preference",
            importance=0.9,
        )
        session.add(memory)
        await session.flush()
        memory_id = str(memory.id)
        await session.commit()

    bridge = FrontendBridge(
        database_session_manager_provider=lambda: (
            database_manager.session_manager
        ),
    )

    listed = await bridge._list_memories_async(limit=50, offset=0)

    assert listed["success"] is True
    assert len(listed["memories"]) == 1
    assert listed["memories"][0]["id"] == memory_id
    assert listed["memories"][0]["content"] == (
        "User prefers concise answers."
    )

    deleted = await bridge._delete_memory_async(memory_id)

    assert deleted == {
        "success": True,
        "memory_id": memory_id,
    }

    async with database_manager.session_manager.session() as session:
        assert await session.get(Memory, memory_id) is None

    listed_after_delete = await bridge._list_memories_async(
        limit=50,
        offset=0,
    )

    assert listed_after_delete["success"] is True
    assert listed_after_delete["memories"] == []
