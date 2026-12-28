
"""S7VEN system tray controller."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any


class TrayController:
    """Manage the S7VEN system tray icon and its lifecycle."""

    def __init__(
        self,
        *,
        on_show: Callable[[], None],
        on_exit: Callable[[], None],
        title: str = "S7VEN",
        icon_factory: Callable[[], Any] | None = None,
    ) -> None:
        if not callable(on_show):
            raise TypeError("on_show must be callable.")

        if not callable(on_exit):
            raise TypeError("on_exit must be callable.")

        if not title.strip():
            raise ValueError("Tray title cannot be empty.")

        self._on_show = on_show
        self._on_exit = on_exit
        self._title = title
        self._icon_factory = icon_factory or self._create_icon
        self._icon: Any | None = None
        self._ready = Event()

    @property
    def is_running(self) -> bool:
        """Return whether the tray icon has started."""
        return self._icon is not None

    def _create_icon(self) -> Any:
        """Create the native system tray icon."""
        import pystray
        from PIL import Image

        icon_path = (
            Path(__file__).resolve().parent
            / "frontend"
            / "assets"
            / "icons"
            / "s7ven-icon.png"
        )

        if not icon_path.is_file():
            raise FileNotFoundError(
                f"System tray icon not found: {icon_path}"
            )

        with Image.open(icon_path) as source:
            image = source.convert("RGBA").copy()

        from seven.gui.tray_menu import create_tray_menu

        menu = create_tray_menu(
            pystray,
            on_show=self._on_show,
            on_exit=self._on_exit,
        )

        return pystray.Icon(
            "s7ven",
            image,
            self._title,
            menu,
        )

    def start(self) -> None:
        """Start the tray and wait until its setup has completed."""
        if self._icon is not None:
            raise RuntimeError("System tray is already running.")

        icon = self._icon_factory()
        self._ready.clear()
        self._icon = icon

        try:
            def setup(tray_icon: Any) -> None:
                try:
                    tray_icon.visible = True
                finally:
                    self._ready.set()

            icon.run_detached(setup=setup)

            if not self._ready.wait(timeout=10):
                raise TimeoutError(
                    "System tray did not become ready within 10 seconds."
                )

        except Exception:
            self._icon = None
            raise

    def stop(self) -> None:
        """Stop the system tray icon."""
        icon = self._icon

        if icon is None:
            return

        self._icon = None
        icon.stop()