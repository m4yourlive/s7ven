
"""Centralized application and resource paths for S7VEN."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir


@dataclass(frozen=True, slots=True)
class ApplicationPaths:
    """Resolve application resources and persistent user directories."""

    resource_root: Path
    user_data_root: Path

    @classmethod
    def discover(cls) -> ApplicationPaths:
        """Discover application resource and user data directories."""
        if getattr(sys, "frozen", False):
            resource_root = Path(
                getattr(sys, "_MEIPASS")
            ).resolve()
        else:
            resource_root = Path(__file__).resolve().parents[3]

        user_root = Path(
            user_data_dir(
                appname="S7VEN",
                appauthor=False,
                roaming=False,
            )
        )

        return cls(
            resource_root=resource_root,
            user_data_root=user_root,
        )

    @property
    def config_dir(self) -> Path:
        return self.user_data_root / "config"

    @property
    def app_config_path(self) -> Path:
        return self.config_dir / "app.yaml"

    @property
    def default_app_config_path(self) -> Path:
        return self.resource_root / "configs" / "app.yaml"

    @property
    def dotenv_path(self) -> Path:
        return self.config_dir / ".env"

    @property
    def settings_path(self) -> Path:
        return self.config_dir / "settings.json"

    @property
    def data_dir(self) -> Path:
        return self.user_data_root / "data"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "seven.db"

    @property
    def logs_dir(self) -> Path:
        return self.user_data_root / "logs"

    @property
    def piper_models_dir(self) -> Path:
        return self.resource_root / "data" / "voice" / "models"

    @property
    def piper_model_path(self) -> Path:
        return (
            self.piper_models_dir
            / "en_US-lessac-medium.onnx"
        )

    @property
    def piper_config_path(self) -> Path:
        return (
            self.piper_models_dir
            / "en_US-lessac-medium.onnx.json"
        )

    @property
    def alembic_config_path(self) -> Path:
        return self.resource_root / "alembic.ini"

    @property
    def migrations_dir(self) -> Path:
        packaged_path = (
            self.resource_root
            / "seven"
            / "core"
            / "database"
            / "migrations"
        )

        development_path = (
            self.resource_root
            / "src"
            / "seven"
            / "core"
            / "database"
            / "migrations"
        )

        if packaged_path.is_dir():
            return packaged_path

        return development_path

    def ensure_user_directories(self) -> None:
        """Create persistent directories required by the application."""
        for directory in (
            self.config_dir,
            self.data_dir,
            self.logs_dir,
        ):
            directory.mkdir(
                parents=True,
                exist_ok=True,
            )


application_paths = ApplicationPaths.discover()
