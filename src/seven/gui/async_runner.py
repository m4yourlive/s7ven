
"""Persistent asyncio event-loop runner for the S7VEN GUI."""

import asyncio
import inspect
import threading
from typing import Any


class AsyncLoopRunner:
    """Run asynchronous application work on one dedicated event loop."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self._lock = threading.RLock()
        self._startup_error: BaseException | None = None
        self._closed = False

    @property
    def is_running(self) -> bool:
        """Return whether the event-loop thread is running."""
        with self._lock:
            return (
                self._loop is not None
                and self._thread is not None
                and self._thread.is_alive()
                and self._loop.is_running()
            )

    def start(self, timeout: float = 10.0) -> None:
        """Start the dedicated event-loop thread."""
        with self._lock:
            if self._closed:
                raise RuntimeError("AsyncLoopRunner has been closed.")

            if self.is_running:
                return

            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("AsyncLoopRunner is already starting.")

            self._ready.clear()
            self._startup_error = None

            self._thread = threading.Thread(
                target=self._run_loop,
                name="S7VEN-AsyncLoop",
                daemon=True,
            )
            self._thread.start()

        if not self._ready.wait(timeout):
            raise TimeoutError("Async event loop failed to start in time.")

        if self._startup_error is not None:
            raise RuntimeError(
                "Failed to start the async event loop."
            ) from self._startup_error

        if not self.is_running:
            raise RuntimeError("Async event loop stopped during startup.")

    def run(
        self,
        coroutine: Any,
        timeout: float | None = None,
    ) -> Any:
        """Submit a coroutine to the persistent event loop."""
        if not inspect.isawaitable(coroutine):
            raise TypeError("Expected an awaitable object.")

        with self._lock:
            loop = self._loop
            thread_id = self._thread_id

        if loop is None or not loop.is_running():
            if inspect.iscoroutine(coroutine):
                coroutine.close()
            raise RuntimeError("AsyncLoopRunner is not running.")

        if threading.get_ident() == thread_id:
            if inspect.iscoroutine(coroutine):
                coroutine.close()
            raise RuntimeError(
                "Cannot synchronously wait on the event-loop thread."
            )

        future = asyncio.run_coroutine_threadsafe(coroutine, loop)

        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            future.cancel()
            raise

    def stop(self, timeout: float = 10.0) -> None:
        """Stop the event loop and wait for its thread to finish."""
        with self._lock:
            if self._closed:
                return

            thread = self._thread
            loop = self._loop

            if thread is None:
                self._closed = True
                return

            if threading.get_ident() == self._thread_id:
                raise RuntimeError(
                    "AsyncLoopRunner cannot stop itself from its event loop."
                )

            self._closed = True

        if loop is not None and loop.is_running():
            loop.call_soon_threadsafe(loop.stop)

        thread.join(timeout)

        if thread.is_alive():
            raise TimeoutError(
                "Async event-loop thread did not stop in time."
            )

    def _run_loop(self) -> None:
        """Own the event loop for the lifetime of the worker thread."""
        loop: asyncio.AbstractEventLoop | None = None

        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            with self._lock:
                self._loop = loop
                self._thread_id = threading.get_ident()

            # The callback executes only after run_forever starts.
            loop.call_soon(self._ready.set)
            loop.run_forever()

        except BaseException as error:
            self._startup_error = error
            self._ready.set()

        finally:
            if loop is not None:
                try:
                    pending = asyncio.all_tasks(loop)

                    for task in pending:
                        task.cancel()

                    if pending:
                        loop.run_until_complete(
                            asyncio.gather(
                                *pending,
                                return_exceptions=True,
                            )
                        )

                    loop.run_until_complete(loop.shutdown_asyncgens())
                    loop.run_until_complete(
                        loop.shutdown_default_executor()
                    )

                finally:
                    loop.close()
                    asyncio.set_event_loop(None)

            with self._lock:
                self._loop = None
                self._thread_id = None
