
"""Asynchronous SQLAlchemy database session management."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from seven.core.database.database_config import DatabaseConfig


def _enable_sqlite_foreign_keys(
    dbapi_connection: object,
    connection_record: object,
) -> None:
    """Enable foreign-key enforcement for every SQLite connection."""
    cursor = dbapi_connection.cursor()

    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


class DatabaseSessionManager:
    """Manage the asynchronous database engine and sessions."""

    def __init__(
        self,
        config: DatabaseConfig,
        *,
        echo: bool = False,
    ) -> None:
        """Initialize the database session manager."""
        self._config = config
        self._engine: AsyncEngine = create_async_engine(
            config.database_url,
            echo=echo,
            pool_pre_ping=True,
        )

        if config.database_url.get_backend_name() == "sqlite":
            event.listen(
                self._engine.sync_engine,
                "connect",
                _enable_sqlite_foreign_keys,
            )

        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        self._initialized = False

    @property
    def engine(self) -> AsyncEngine:
        """Return the managed asynchronous database engine."""
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Return the asynchronous database session factory."""
        return self._session_factory

    @property
    def is_initialized(self) -> bool:
        """Return whether the database manager is initialized."""
        return self._initialized

    async def initialize(self) -> None:
        """Prepare the database directory and verify connectivity."""
        if self._initialized:
            return

        self._config.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        async with self._engine.connect() as connection:
            if self._config.database_url.get_backend_name() == "sqlite":
                result = await connection.exec_driver_sql(
                    "PRAGMA foreign_keys"
                )
                foreign_keys_enabled = result.scalar_one()

                if foreign_keys_enabled != 1:
                    raise RuntimeError(
                        "SQLite foreign-key enforcement could not be enabled."
                    )

        self._initialized = True

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Provide a managed database session.

        Transactions are controlled explicitly by the caller.
        The session is always closed when the context exits.
        """
        if not self._initialized:
            raise RuntimeError(
                "Database session manager has not been initialized."
            )

        async with self._session_factory() as database_session:
            yield database_session

    async def dispose(self) -> None:
        """Dispose of the engine and release its resources."""
        await self._engine.dispose()
        self._initialized = False
