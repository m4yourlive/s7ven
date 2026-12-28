
"""Synchronous lifecycle adapter for the asynchronous background worker pool."""

import asyncio
import threading
from concurrent.futures import TimeoutError as FutureTimeoutError

from seven.core.integrations.background.worker import BackgroundWorkerPool


class BackgroundWorkerIntegrationService:
    """Manage an async worker pool through the integration service contract."""

    def __init__(
        self,
        worker_pool: BackgroundWorkerPool,
        shutdown_timeout: float = 10.0,
    ) -> None:
        if not isinstance(worker_pool, BackgroundWorkerPool):
            raise TypeError(
                "worker_pool must be a BackgroundWorkerPool."
            )

        if (
            isinstance(shutdown_timeout, bool)
            or not isinstance(shutdown_timeout, (int, float))
        ):
            raise TypeError("shutdown_timeout must be numeric.")

        if shutdown_timeout <= 0:
            raise ValueError("shutdown_timeout must be positive.")

        self._worker_pool = worker_pool
        self._shutdown_timeout = float(shutdown_timeout)

        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._lock = threading.RLock()
        self._startup_error: BaseException | None = None

    @property
    def name(self) -> str:
        return "background-worker-pool"

    @property
    def is_running(self) -> bool:
        with self._lock:
            thread = self._thread
            loop = self._loop

        return (
            thread is not None
            and thread.is_alive()
            and loop is not None
            and loop.is_running()
            and self._worker_pool.is_running
        )

    def start(self) -> None:
        """Start the worker pool on its dedicated event loop."""

        with self._lock:
            if self.is_running:
                return

            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError(
                    "Background worker event loop is already starting."
                )

            self._ready.clear()
            self._startup_error = None

            thread = threading.Thread(
                target=self._run_event_loop,
                name="seven-background-worker-loop",
                daemon=False,
            )

            self._thread = thread
            thread.start()

        if not self._ready.wait(timeout=self._shutdown_timeout):
            self._stop_loop_thread()
            raise TimeoutError(
                "Background worker event loop startup timed out."
            )

        if self._startup_error is not None:
            error = self._startup_error
            self._stop_loop_thread()
            raise RuntimeError(
                "Background worker pool failed to start."
            ) from error

        if not self.is_running:
            self._stop_loop_thread()
            raise RuntimeError(
                "Background worker pool did not enter running state."
            )

    def stop(self) -> None:
        """Stop workers and shut down their dedicated event loop."""

        with self._lock:
            thread = self._thread
            loop = self._loop

            if thread is None:
                return

            if not thread.is_alive():
                self._thread = None
                self._loop = None
                return

            if loop is None or not loop.is_running():
                raise RuntimeError(
                    "Background worker event loop is unavailable."
                )

        async def stop_pool() -> None:
            await asyncio.shield(self._worker_pool.stop())

        future = asyncio.run_coroutine_threadsafe(
            stop_pool(),
            loop,
        )

        try:
            future.result(timeout=self._shutdown_timeout)
        except FutureTimeoutError as exc:
            future.cancel()
            raise TimeoutError(
                "Background worker shutdown timed out. "
                "The event loop remains available for cleanup."
            ) from exc

        self._stop_loop_thread()

    def _run_event_loop(self) -> None:
        """Create, run, and clean up the dedicated event loop."""

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        with self._lock:
            self._loop = loop

        try:
            loop.run_until_complete(self._worker_pool.start())
        except BaseException as exc:
            self._startup_error = exc
            self._ready.set()
            self._cleanup_event_loop(loop)
            return

        self._ready.set()

        try:
            loop.run_forever()
        finally:
            self._cleanup_event_loop(loop)

    def _cleanup_event_loop(
        self,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        """Cancel pending tasks and shut down loop resources."""

        try:
            pending = asyncio.all_tasks(loop)

            for task in pending:
                task.cancel()

            if pending:
                loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True)
                )

            loop.run_until_complete(loop.shutdown_asyncgens())
            loop.run_until_complete(
                loop.shutdown_default_executor(
                    timeout=self._shutdown_timeout
                )
            )
        finally:
            loop.close()
            asyncio.set_event_loop(None)

    def _stop_loop_thread(self) -> None:
        """Stop the event loop thread and release references."""

        with self._lock:
            loop = self._loop
            thread = self._thread

        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)

        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=self._shutdown_timeout)

            if thread.is_alive():
                raise TimeoutError(
                    "Background worker event loop thread did not stop."
                )

        with self._lock:
            if thread is None or not thread.is_alive():
                self._loop = None
                self._thread = None
