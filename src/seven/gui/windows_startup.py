"""Windows startup registration for S7VEN."""

import sys
from pathlib import Path

APP_NAME = "S7VEN"
REGISTRY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def enable_startup() -> None:
    """Register S7VEN to launch when the current Windows user logs in."""
    if sys.platform != "win32":
        raise RuntimeError(
            "Windows startup registration is only supported on Windows."
        )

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


def disable_startup() -> None:
    """Remove S7VEN from the current user's Windows startup entries."""
    if sys.platform != "win32":
        raise RuntimeError(
            "Windows startup registration is only supported on Windows."
        )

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


def is_startup_enabled() -> bool:
    """Check whether S7VEN is registered in Windows startup."""
    if sys.platform != "win32":
        return False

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