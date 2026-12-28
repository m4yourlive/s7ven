
"""Tests for the S7VEN system tray controller."""

from __future__ import annotations

import pytest

from seven.gui.tray import TrayController



class FakeTrayIcon:
    """Fake native tray icon."""

    def __init__(self) -> None:
        self.run_detached_calls = 0
        self.stop_calls = 0
        self.setup_callback = None
        self.visible = False

    def run_detached(self, setup=None) -> None:
        self.run_detached_calls += 1
        self.setup_callback = setup

        if setup is not None:
            setup(self)

    def stop(self) -> None:
        self.stop_calls += 1