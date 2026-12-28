
"""Database lifecycle and migration management."""

from __future__ import annotations

import asyncio
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine

from seven.core.database.database_config import DatabaseConfig
from seven.core.database.session import DatabaseSessionManager
from seven.core.paths import application_paths


class DatabaseManager:
    """Coordinate database initialization and lifecycle."""

    def __init__(
        self,
        config: DatabaseConfig,
        *,
        echo: bool = False,
    ) -> None:
        """Initialize the database manager."""
        self._config = config
        self._session_manager = DatabaseSessionManager(
            config,
            echo=echo,
        )
        self._initialized = False
        self._lifecycle_lock = asyncio.Lock()

    @property
    def config(self) -> DatabaseConfig:
        """Return the database configuration."""
        return self._config

    @property
    def engine(self) -> AsyncEngine:
        """Return the managed database engine."""
        return self._session_manager.engine

    @property
    def session_manager(self) -> DatabaseSessionManager:
        """Return the database session manager."""
        return self._session_manager

    @property
    def is_initialized(self) -> bool:
        """Return whether the database is initialized."""
        return self._initialized

    @staticmethod
    def _get_alembic_config() -> Config:
        """Load the application's Alembic configuration."""
        config_path = application_paths.alembic_config_path
        migrations_dir = application_paths.migrations_dir

        if not config_path.is_file():
            raise FileNotFoundError(
                f"Alembic configuration not found: {config_path}"
            )

        if not migrations_dir.is_dir():
            raise FileNotFoundError(
                f"Alembic migrations directory not found: {migrations_dir}"
            )

        alembic_config = Config(str(config_path))

        alembic_config.set_main_option(
            "script_location",
            str(migrations_dir),
        )
        alembic_config.set_main_option(
            "prepend_sys_path",
            str(migrations_dir.parents[3]),
        )

        return alembic_config

    @staticmethod
    def _run_upgrade(
        connection: Any,
        alembic_config: Config,
    ) -> None:
        """Execute Alembic upgrade using an existing connection."""
        alembic_config.attributes["connection"] = connection
        command.upgrade(alembic_config, "head")

    async def initialize(self) -> None:
        """Initialize the database and apply pending migrations."""
        async with self._lifecycle_lock:
            if self._initialized:
                return

            try:
                await self._session_manager.initialize()

                alembic_config = self._get_alembic_config()
                alembic_config.attributes["database_config"] = (
                    self._config
                )

                async with self.engine.connect() as connection:
                    await connection.run_sync(
                        self._run_upgrade,
                        alembic_config,
                    )

                self._initialized = True

            except BaseException:
                self._initialized = False
                await self._session_manager.dispose()
                raise

    async def dispose(self) -> None:
        """Release database resources."""
        async with self._lifecycle_lock:
            await self._session_manager.dispose()
            self._initialized = False
