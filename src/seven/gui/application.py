
"""S7VEN WebView application controller."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from seven.gui.bridge import FrontendBridge
from seven.gui.window import WindowConfig, create_webview_window

if TYPE_CHECKING:
    from seven.core.runtime.runtime_manager import RuntimeManager
    from seven.gui.tray import TrayController

import logging

logger = logging.getLogger(__name__)

class WebViewApplication:
    """Manage the WebView application and runtime lifecycle."""

    def __init__(
        self,
        config: WindowConfig | None = None,
        webview_api: Any | None = None,
        bridge: FrontendBridge | None = None,
        runtime_manager: RuntimeManager | None = None,
        tray_controller: TrayController | None = None,
    ) -> None:
        self.config = config or WindowConfig()
        self.bridge = bridge or FrontendBridge()
        self._webview_api = webview_api
        self._runtime_manager = runtime_manager
        self._tray_controller = tray_controller
        self._window: Any | None = None
        self._started = False
        self._closed = False
        self._runtime_started_by_app = False
        self._exit_requested = False
        self._window_icon: Any | None = None

    @property
    def window(self) -> Any | None:
        """Return the current WebView window."""
        return self._window

    @property
    def is_started(self) -> bool:
        """Return whether the application has started."""
        return self._started

    @property
    def is_closed(self) -> bool:
        """Return whether the application has closed."""
        return self._closed

    @property
    def owns_runtime(self) -> bool:
        """Return whether this application started the runtime."""
        return self._runtime_started_by_app

    @property
    def tray_controller(self) -> TrayController | None:
        """Return the configured system tray controller."""
        return self._tray_controller

    @staticmethod
    def _get_frontend_url() -> str:
        """Resolve the frontend entry point."""
        frontend_path = (
            Path(__file__).resolve().parent / "frontend" / "index.html"
        )

        if not frontend_path.is_file():
            raise FileNotFoundError(
                f"Frontend entry point not found: {frontend_path}"
            )

        return frontend_path.as_uri()

    def _get_webview_api(self) -> Any:
        """Load pywebview only when required."""
        if self._webview_api is None:
            import webview

            self._webview_api = webview

        return self._webview_api

    def _on_window_closing(self, *_args: Any) -> bool | None:
        """Hide the window when the user requests a close."""
        if self._exit_requested or self._closed:
            return None

        tray = self._tray_controller

        if tray is None or not tray.is_running:
            return None

        if self._window is not None:
            self._window.hide()

        return False


    def _bind_window_events(self, window: Any) -> None:
        """Register window lifecycle event handlers."""
        events = getattr(window, "events", None)

        if events is None:
            return

        closing_event = getattr(events, "closing", None)

        if closing_event is not None:
            add_handler = getattr(
                type(closing_event),
                "__iadd__",
                None,
            )

            if callable(add_handler):
                add_handler(
                    closing_event,
                    self._on_window_closing,
                )

        before_show_event = getattr(events, "before_show", None)

        if before_show_event is not None:
            add_handler = getattr(
                type(before_show_event),
                "__iadd__",
                None,
            )

            if callable(add_handler):
                add_handler(
                    before_show_event,
                    self._on_webview_before_show,
                )

    def create_window(
        self,
        url: str | None = None,
        html: str | None = None,
    ) -> Any:
        """Create and store the application window."""
        if self._closed:
            raise RuntimeError("Cannot create a window after application close.")

        if self._window is not None:
            raise RuntimeError("Application window has already been created.")

        if url is None and html is None:
            url = self._get_frontend_url()

        window = create_webview_window(
            webview_api=self._get_webview_api(),
            config=self.config,
            url=url,
            html=html,
            js_api=self.bridge,
        )

        self._window = window
        self._bind_window_events(window)

        return window

    def create_tray_controller(self) -> TrayController:
        """Create the tray controller connected to the application."""
        if self._tray_controller is None:
            from seven.gui.tray import TrayController

            self._tray_controller = TrayController(
                on_show=self.show_window,
                on_exit=self.close,
                title=self.config.title,
            )

        return self._tray_controller

    def show_window(self) -> bool:
        """Restore and show the application window."""
        if self._closed or self._window is None:
            return False

        restore = getattr(self._window, "restore", None)

        if callable(restore):
            restore()

        show = getattr(self._window, "show", None)

        if not callable(show):
            raise RuntimeError("WebView window does not support show().")

        show()
        return True

    def _stop_tray(self) -> None:
        """Stop the system tray when it supports shutdown."""
        if self._tray_controller is None:
            return

        stop = getattr(self._tray_controller, "stop", None)

        if callable(stop):
            stop()

    def _stop_owned_runtime(self) -> None:
        """Stop the runtime only when this application started it."""
        if not self._runtime_started_by_app:
            return

        self._runtime_started_by_app = False

        if self._runtime_manager is not None:
            self._runtime_manager.stop()

    def run(
        self,
        url: str | None = None,
        html: str | None = None,
        debug: bool = False,
    ) -> None:
        """Start the WebView application."""
        if self._closed:
            raise RuntimeError("Cannot run a closed application.")

        if self._started:
            raise RuntimeError("Application is already running.")

        webview_api = self._get_webview_api()

        try:
            if self._runtime_manager is not None:
                self._runtime_started_by_app = bool(
                    self._runtime_manager.start()
                )

            self.create_window(url=url, html=html)

            if self._tray_controller is not None:
                self._tray_controller.start()

            self._started = True
            webview_api.start(debug=debug, gui="qt")

        finally:
            self._exit_requested = True

            try:
                self._stop_tray()
            finally:
                self._closed = True
                self._stop_owned_runtime()


    def close(self) -> None:
        """Close the application and stop its background services."""
        if self._closed or self._exit_requested:
            return

        self._exit_requested = True

        try:
            self._stop_tray()

            if self._window is not None:
                self._window.destroy()
        finally:
            self._closed = True
            self._stop_owned_runtime()

    def _on_webview_before_show(self, *_args: Any) -> None:
        """Inspect the native WebView backend."""
        if self._window is None:
            return

        native = getattr(self._window, "native", None)
        self._set_native_window_icon(native)

        webview_control = getattr(native, "webview", None)

        if webview_control is None:
            return

        initialization_event = getattr(
            webview_control,
            "CoreWebView2InitializationCompleted",
            None,
        )

        if initialization_event is None:
            return

        initialization_event += self._on_webview2_initialized

        core_webview = getattr(
            webview_control,
            "CoreWebView2",
            None,
        )

        if core_webview is not None:
            self._on_webview2_initialized(
                webview_control,
                type(
                    "InitializationArgs",
                    (),
                    {"IsSuccess": True},
                )(),
            )

    def _on_webview2_initialized(
        self,
        sender: Any,
        args: Any,
    ) -> None:
        """Attach and verify the WebView2 permission handler."""
        print("[S7VEN DEBUG] WebView2 initialization event fired")
        print("[S7VEN DEBUG] Initialization success:", args.IsSuccess)

        if not args.IsSuccess:
            print("[S7VEN DEBUG] WebView2 initialization failed")
            return

        core_webview = sender.CoreWebView2

        if core_webview is None:
            print("[S7VEN DEBUG] CoreWebView2 is unavailable")
            return

        print("[S7VEN DEBUG] CoreWebView2:", type(core_webview))

        core_webview.PermissionRequested += (
            self._on_webview2_permission_requested
        )

        print("[S7VEN DEBUG] PermissionRequested handler attached")

    def _on_webview2_permission_requested(
        self,
        sender: Any,
        args: Any,
    ) -> None:
        """Log WebView2 permission requests."""
        logger.info(
            "WebView2 permission requested: %s",
            args.PermissionKind,
        )


    def _set_native_window_icon(self, native: Any) -> None:
        """Set the native Windows application icon."""
        if native is None:
            logger.warning("Native application window is unavailable.")
            return

        icon_path = (
            Path(__file__).resolve().parent
            / "frontend"
            / "assets"
            / "icons"
            / "s7ven-icon.ico"
        )

        if not icon_path.is_file():
            logger.warning("Application icon not found: %s", icon_path)
            return

        try:
            from System.Drawing import Icon

            self._window_icon = Icon(str(icon_path))
            native.Icon = self._window_icon
            native.ShowIcon = True

            logger.info("Application icon loaded: %s", icon_path)

        except Exception:
            logger.exception("Failed to set application icon.")
