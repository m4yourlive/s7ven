
"""First-run initialization for S7VEN user configuration."""

from __future__ import annotations

import os
from pathlib import Path
from shutil import copyfile

from seven.core.paths import ApplicationPaths, application_paths


def initialize_user_environment(
    paths: ApplicationPaths = application_paths,
) -> Path:
    """Initialize persistent user directories and default configuration."""
    paths.ensure_user_directories()

    config_path = paths.app_config_path
    default_config_path = paths.default_app_config_path

    if config_path.exists():
        return config_path

    if not default_config_path.is_file():
        raise FileNotFoundError(
            "Default application configuration was not found: "
            f"{default_config_path}"
        )

    temporary_path = config_path.with_name(
        f".{config_path.name}.tmp"
    )

    try:
        copyfile(default_config_path, temporary_path)
        os.replace(temporary_path, config_path)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise

    return config_path
