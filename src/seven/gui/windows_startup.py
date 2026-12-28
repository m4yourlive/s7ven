
"""Cross-platform startup registration for S7VEN."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "S7VEN"
REGISTRY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
LINUX_AUTOSTART_FILENAME = "S7VEN.desktop"


def _linux_autostart_path() -> Path:
    """Return the current user's XDG autostart file path."""
    config_home = os.environ.get("XDG_CONFIG_HOME")

    if config_home:
        base_path = Path(config_home).expanduser()
        if not base_path.is_absolute():
            raise ValueError("XDG_CONFIG_HOME must be an absolute path.")
    else:
        base_path = Path.home() / ".config"

    return base_path / "autostart" / LINUX_AUTOSTART_FILENAME


def _desktop_quote(value: str) -> str:
    """Quote an argument for a Desktop Entry Exec field."""
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("`", "\\`")
        .replace("$", "\\$")
        .replace("%", "%%")
    )
    return f'"{escaped}"'


def _enable_linux_startup() -> None:
    """Register S7VEN in the current user's XDG autostart directory."""
    source_root = Path(__file__).resolve().parents[2]
    project_root = source_root.parent
    python_executable = Path(sys.executable).resolve()

    if not python_executable.is_file():
        raise FileNotFoundError(
            f"Python executable was not found: {python_executable}"
        )

    env_executable = Path("/usr/bin/env")

    if not env_executable.is_file():
        raise FileNotFoundError("/usr/bin/env was not found.")

    exec_command = " ".join(
        _desktop_quote(argument)
        for argument in (
            str(env_executable),
            f"PYTHONPATH={source_root}",
            str(python_executable),
            "-m",
            "seven",
        )
    )

    desktop_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        "Name=S7VEN\n"
        "Comment=Your private AI companion\n"
        f"Exec={exec_command}\n"
        f"Path={project_root}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )

    autostart_path = _linux_autostart_path()
    autostart_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = autostart_path.with_suffix(".desktop.tmp")

    try:
        temporary_path.write_text(
            desktop_content,
            encoding="utf-8",
        )
        os.replace(temporary_path, autostart_path)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise


def enable_startup() -> None:
    """Register S7VEN to launch when the current user logs in."""
    if sys.platform == "win32":
        import winreg

        executable = Path(sys.argv[0]).resolve()

        if not executable.is_file():
            raise FileNotFoundError(
                f"S7VEN executable was not found: {executable}"
            )

        command = f'"{executable}"'

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            REGISTRY_PATH,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(
                key,
                APP_NAME,
                0,
                winreg.REG_SZ,
                command,
            )
        return

    if sys.platform.startswith("linux"):
        _enable_linux_startup()
        return

    raise RuntimeError(
        f"Startup registration is not supported on {sys.platform}."
    )


def disable_startup() -> None:
    """Remove S7VEN from the current user's startup entries."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                REGISTRY_PATH,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.DeleteValue(key, APP_NAME)
        except FileNotFoundError:
            pass
        return

    if sys.platform.startswith("linux"):
        _linux_autostart_path().unlink(missing_ok=True)
        return

    raise RuntimeError(
        f"Startup registration is not supported on {sys.platform}."
    )


def is_startup_enabled() -> bool:
    """Check whether S7VEN is registered in the current user's startup."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                REGISTRY_PATH,
                0,
                winreg.KEY_QUERY_VALUE,
            ) as key:
                winreg.QueryValueEx(key, APP_NAME)

            return True
        except FileNotFoundError:
            return False

    if sys.platform.startswith("linux"):
        return _linux_autostart_path().is_file()

    return False
