
"""Manage asynchronous user confirmation workflows."""

import asyncio
import math
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import RLock
from typing import Any
from uuid import UUID

from seven.core.agents.confirmation import (
    ConfirmationDecision,
    ConfirmationRequest,
    ConfirmationStatus,
)
from seven.core.agents.tools.models import ToolCall
from types import MappingProxyType

def _freeze_value(value: Any) -> Any:
    """Create an immutable snapshot of supported argument containers."""
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("Argument mapping keys must be strings.")

        return _FrozenMapping({
            key: _freeze_value(item)
            for key, item in value.items()
        })

    if isinstance(value, (list, tuple)):
        return tuple(_freeze_value(item) for item in value)

    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_value(item) for item in value)

    if isinstance(value, bytearray):
        return bytes(value)

    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Argument numbers must be finite.")

    return value


class _FrozenMapping(Mapping):
    """Immutable mapping used for nested argument snapshots."""

    def __init__(self, values: dict[str, Any]) -> None:
        self._values = MappingProxyType(dict(values))

    def __getitem__(self, key: str) -> Any:
        return self._values[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Mapping):
            return False
        return dict(self.items()) == dict(other.items())


def _arguments_snapshot(
    arguments: Mapping[str, Any],
) -> Mapping[str, Any]:
    """Return a recursively immutable snapshot of tool arguments."""
    frozen = _freeze_value(arguments)

    if not isinstance(frozen, Mapping):
        raise TypeError("arguments must be a mapping.")

    return frozen


class ConfirmationManager:
    """Create, resolve, expire, and consume confirmation requests."""

    def __init__(
        self,
        *,
        max_pending_requests: int = 100,
        max_history: int = 1000,
        max_timeout_seconds: float = 3600.0,
    ) -> None:
        for name, value in (
            ("max_pending_requests", max_pending_requests),
            ("max_history", max_history),
        ):
            if isinstance(value, bool) or not isinstance(value, int):
                raise TypeError(f"{name} must be an integer.")
            if value <= 0:
                raise ValueError(f"{name} must be greater than zero.")

        if max_history < max_pending_requests:
            raise ValueError(
                "max_history must be greater than or equal to "
                "max_pending_requests."
            )

        if (
            isinstance(max_timeout_seconds, bool)
            or not isinstance(max_timeout_seconds, (int, float))
        ):
            raise TypeError("max_timeout_seconds must be a number.")

        if (
            not math.isfinite(max_timeout_seconds)
            or max_timeout_seconds <= 0
        ):
            raise ValueError(
                "max_timeout_seconds must be finite and positive."
            )

        self._requests: dict[UUID, ConfirmationRequest] = {}
        self._futures: dict[
            UUID,
            asyncio.Future[ConfirmationDecision],
        ] = {}
        self._loops: dict[UUID, asyncio.AbstractEventLoop] = {}
        self._decisions: dict[UUID, ConfirmationDecision] = {}

        self._max_pending_requests = max_pending_requests
        self._max_history = max_history
        self._max_timeout_seconds = float(max_timeout_seconds)
        self._lock = RLock()

    @property
    def pending_count(self) -> int:
        """Return the number of pending confirmation requests."""
        with self._lock:
            return sum(
                request.status is ConfirmationStatus.PENDING
                for request in self._requests.values()
            )

    def create_request(
        self,
        call: ToolCall,
        task_id: UUID | None = None,
        timeout_seconds: float = 60.0,
    ) -> ConfirmationRequest:
        """Create a confirmation request for a specific tool call."""
        if not isinstance(call, ToolCall):
            raise TypeError("call must be a ToolCall instance.")

        if task_id is not None and not isinstance(task_id, UUID):
            raise TypeError("task_id must be a UUID or None.")

        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
        ):
            raise TypeError("timeout_seconds must be a number.")

        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and positive.")

        if timeout_seconds > self._max_timeout_seconds:
            raise ValueError(
                "timeout_seconds exceeds the configured maximum."
            )

        loop = asyncio.get_running_loop()
        arguments = _arguments_snapshot(call.arguments)
        now = datetime.now(UTC)

        request = ConfirmationRequest(
            tool_name=call.tool_name,
            call_id=call.call_id,
            arguments=arguments,
            task_id=task_id,
            created_at=now,
            expires_at=now + timedelta(seconds=timeout_seconds),
        )

        with self._lock:
            if self.pending_count >= self._max_pending_requests:
                raise RuntimeError("Maximum pending confirmations reached.")

            self._prune_history()

            if len(self._requests) >= self._max_history:
                raise RuntimeError("Confirmation history capacity reached.")

            self._requests[request.request_id] = request
            self._futures[request.request_id] = loop.create_future()
            self._loops[request.request_id] = loop

        return request

    def get_request(self, request_id: UUID) -> ConfirmationRequest:
        """Retrieve a confirmation request."""
        if not isinstance(request_id, UUID):
            raise TypeError("request_id must be a UUID.")

        with self._lock:
            request = self._requests.get(request_id)

            if request is None:
                raise KeyError("Confirmation request was not found.")

            return request

    def list_pending(self) -> tuple[ConfirmationRequest, ...]:
        """Return all pending confirmation requests."""
        with self._lock:
            return tuple(
                request
                for request in self._requests.values()
                if request.status is ConfirmationStatus.PENDING
            )

    def resolve(
        self,
        request_id: UUID,
        approved: bool,
        decided_by: str = "user",
        reason: str | None = None,
    ) -> ConfirmationDecision:
        """Resolve a pending request from any thread."""
        if not isinstance(request_id, UUID):
            raise TypeError("request_id must be a UUID.")

        if not isinstance(approved, bool):
            raise TypeError("approved must be a boolean.")

        if not isinstance(decided_by, str) or not decided_by.strip():
            raise ValueError("decided_by cannot be empty.")

        if len(decided_by) > 128:
            raise ValueError("decided_by exceeds the maximum length.")

        if reason is not None:
            if not isinstance(reason, str):
                raise TypeError("reason must be a string or None.")
            if len(reason) > 1024:
                raise ValueError("reason exceeds the maximum length.")

        with self._lock:
            request = self.get_request(request_id)

            if request.status is not ConfirmationStatus.PENDING:
                raise ValueError("Confirmation request is no longer pending.")

            now = datetime.now(UTC)

            if now >= request.expires_at:
                return self._expire_request_locked(request)

            status = (
                ConfirmationStatus.APPROVED
                if approved
                else ConfirmationStatus.REJECTED
            )

            decision = ConfirmationDecision(
                request_id=request_id,
                status=status,
                decided_by=decided_by.strip(),
                decided_at=now,
                reason=reason,
            )

            self._requests[request_id] = replace(request, status=status)
            self._decisions[request_id] = decision
            self._schedule_future_result_locked(request_id, decision)

            return decision

    async def wait_for_decision(
        self,
        request_id: UUID,
    ) -> ConfirmationDecision:
        """Wait asynchronously for a user's confirmation decision."""
        with self._lock:
            request = self.get_request(request_id)

            decision = self._decisions.get(request_id)
            if decision is not None:
                return decision

            if request.status is not ConfirmationStatus.PENDING:
                raise ValueError("Confirmation request is no longer pending.")

            future = self._futures[request_id]
            loop = self._loops[request_id]

            if asyncio.get_running_loop() is not loop:
                raise RuntimeError(
                    "Confirmation must be awaited on its owning event loop."
                )

            remaining = (
                request.expires_at - datetime.now(UTC)
            ).total_seconds()

            if remaining <= 0:
                return self._expire_request_locked(request)

        try:
            return await asyncio.wait_for(
                asyncio.shield(future),
                timeout=remaining,
            )
        except TimeoutError:
            with self._lock:
                decision = self._decisions.get(request_id)
                if decision is not None:
                    return decision

                return self._expire_request_locked(
                    self.get_request(request_id)
                )

    def consume_approval(
        self,
        request_id: UUID,
        call: ToolCall,
    ) -> bool:
        """Consume an approval exactly once for its original tool call."""
        if not isinstance(call, ToolCall):
            raise TypeError("call must be a ToolCall instance.")

        if not isinstance(request_id, UUID):
            raise TypeError("request_id must be a UUID.")

        arguments = _arguments_snapshot(call.arguments)

        with self._lock:
            request = self.get_request(request_id)

            if request.status is not ConfirmationStatus.APPROVED:
                return False

            if datetime.now(UTC) >= request.expires_at:
                self._expire_approved_request_locked(request)
                return False

            if (
                request.call_id != call.call_id
                or request.tool_name != call.tool_name
                or request.arguments != arguments
            ):
                return False

            self._requests[request_id] = replace(
                request,
                status=ConfirmationStatus.CONSUMED,
            )

            return True
        
    def _schedule_future_result_locked(
        self,
        request_id: UUID,
        decision: ConfirmationDecision,
    ) -> None:
        """Schedule Future completion on its owning event loop."""
        future = self._futures[request_id]
        loop = self._loops[request_id]

        if future.done() or loop.is_closed():
            return

        try:
            loop.call_soon_threadsafe(
                self._complete_future,
                future,
                decision,
            )
        except RuntimeError:
            # The loop may close between the is_closed check and scheduling.
            # The decision remains available through _decisions.
            return

    @staticmethod
    def _complete_future(
        future: asyncio.Future[ConfirmationDecision],
        decision: ConfirmationDecision,
    ) -> None:
        """Complete a Future on its owning event loop."""
        if not future.done():
            future.set_result(decision)

    def _expire_request_locked(
        self,
        request: ConfirmationRequest,
    ) -> ConfirmationDecision:
        """Expire a pending request while holding the manager lock."""
        if request.status is not ConfirmationStatus.PENDING:
            raise ValueError("Only pending requests can expire.")

        decision = ConfirmationDecision(
            request_id=request.request_id,
            status=ConfirmationStatus.EXPIRED,
            decided_by="system",
            reason="Confirmation request expired.",
        )

        self._requests[request.request_id] = replace(
            request,
            status=ConfirmationStatus.EXPIRED,
        )
        self._decisions[request.request_id] = decision
        self._schedule_future_result_locked(request.request_id, decision)

        return decision

    def _expire_approved_request_locked(
        self,
        request: ConfirmationRequest,
    ) -> ConfirmationDecision:
        """Expire an approved request that was not consumed in time."""
        if request.status is not ConfirmationStatus.APPROVED:
            raise ValueError("Only approved requests can expire here.")

        decision = ConfirmationDecision(
            request_id=request.request_id,
            status=ConfirmationStatus.EXPIRED,
            decided_by="system",
            reason="Approval expired before execution.",
        )

        self._requests[request.request_id] = replace(
            request,
            status=ConfirmationStatus.EXPIRED,
        )
        self._decisions[request.request_id] = decision

        return decision
    
    def _prune_history(self) -> None:
        """Remove oldest terminal requests when history capacity is needed."""
        now = datetime.now(UTC)

        terminal_statuses = {
            ConfirmationStatus.REJECTED,
            ConfirmationStatus.EXPIRED,
            ConfirmationStatus.CONSUMED,
        }

        terminal_requests = sorted(
            (
                request
                for request in self._requests.values()
                if (
                    request.status in terminal_statuses
                    or (
                        request.status is ConfirmationStatus.APPROVED
                        and now >= request.expires_at
                    )
                )
            ),
            key=lambda request: request.created_at,
        )

        while len(self._requests) >= self._max_history and terminal_requests:
            request = terminal_requests.pop(0)
            self._requests.pop(request.request_id, None)
            self._futures.pop(request.request_id, None)
            self._loops.pop(request.request_id, None)
            self._decisions.pop(request.request_id, None)