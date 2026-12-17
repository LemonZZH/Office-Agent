"""Decoupled Background Run Manager with Sequence-Numbered Resumable SSE.

Agent turns execute inside background ``asyncio.Task`` instances decoupled from
the originating HTTP request lifecycle. Every emitted event receives a 1-based
monotonic sequence number ``seq`` so:

1. Client disconnects / page reloads never abort an in-flight document build.
2. Reconnecting clients can replay missed events via
   ``GET /api/runs/{run_id}/events?after_seq=<N>`` (or ``Last-Event-ID``) and
   seamlessly tail live events until a terminal event (``run_complete``,
   ``approval_required``, or ``error``).
3. ``get_active_run(session_id)`` inspects both live in-memory runs and SQLite
   ``pending_checkpoints``, so paused HITL outline-approval checkpoints remain
   recoverable even across server restarts.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import time
from typing import Any, AsyncIterator

from backend.memory.store import StudioStore, get_store

TERMINAL_EVENTS: frozenset[str] = frozenset({"run_complete", "approval_required", "error", "run_cancelled"})
TERMINAL_STATUSES: frozenset[str] = frozenset({"completed", "awaiting_approval", "error", "cancelled"})
# Statuses whose run is finished and may be evicted from memory.
EVICTABLE_STATUSES: frozenset[str] = frozenset({"completed", "error", "cancelled"})
DEFAULT_CANCEL_REASON = "用户主动中止生成"
DEFAULT_RUN_TTL_SECONDS = 1800.0
DEFAULT_APPROVAL_MESSAGE = "大纲已规划完成，可直接编辑条目后点击「确认大纲并继续生成」"


@dataclass
class RunState:
    """In-memory state buffer for a single decoupled agent run."""

    run_id: str
    session_id: str
    status: str = "running"  # running | awaiting_approval | completed | error | cancelled
    events: list[tuple[int, str, dict[str, Any]]] = field(default_factory=list)
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task[Any] | None = None
    checkpoint: dict[str, Any] | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    @property
    def last_seq(self) -> int:
        return self.events[-1][0] if self.events else 0


class RunManager:
    """Manages decoupled background agent runs and resumable SSE subscriptions."""

    def __init__(self, *, max_retained_runs: int = 128) -> None:
        self._runs: dict[str, RunState] = {}
        self._session_latest_run: dict[str, str] = {}
        self._max_retained_runs = max(16, int(max_retained_runs))

    def _evict(self, victim: RunState) -> None:
        self._runs.pop(victim.run_id, None)
        if self._session_latest_run.get(victim.session_id) == victim.run_id:
            self._session_latest_run.pop(victim.session_id, None)

    @staticmethod
    def _is_evictable(state: RunState) -> bool:
        return state.status in EVICTABLE_STATUSES and (state.task is None or state.task.done())

    def cleanup_expired_runs(
        self,
        ttl_seconds: float = DEFAULT_RUN_TTL_SECONDS,
        max_runs: int = 100,
    ) -> int:
        """Evict finished/cancelled/error runs older than ``ttl_seconds`` and cap total size.

        Running and awaiting-approval runs are never evicted. When the number of
        retained runs still exceeds ``max_runs`` the oldest finished runs are
        dropped first. Returns the number of evicted runs.
        """
        now = time.time()
        evicted = 0
        for state in list(self._runs.values()):
            if self._is_evictable(state) and now - state.updated_at >= ttl_seconds:
                self._evict(state)
                evicted += 1
        if len(self._runs) > max_runs:
            candidates = sorted(
                (r for r in self._runs.values() if self._is_evictable(r)),
                key=lambda r: r.updated_at,
            )
            while len(self._runs) > max_runs and candidates:
                self._evict(candidates.pop(0))
                evicted += 1
        return evicted

    def _evict_if_needed(self) -> None:
        self.cleanup_expired_runs(ttl_seconds=float("inf"), max_runs=self._max_retained_runs)

    async def cancel_run(
        self,
        run_id: str,
        reason: str = DEFAULT_CANCEL_REASON,
    ) -> dict[str, Any] | None:
        """Cancel a live run: stop its task, mark it cancelled and emit ``run_cancelled``.

        Returns ``None`` for an unknown run. For a run that already reached a
        final state (completed / error / cancelled) nothing changes and the
        current status is reported with ``cancelled=False``. A run paused at an
        approval checkpoint is also cancelled (its task has already ended).
        """
        state = self._runs.get(run_id)
        if state is None:
            return None

        async with state.condition:
            if state.status not in ("running", "awaiting_approval"):
                return {"run_id": run_id, "status": state.status, "cancelled": False}
            was_awaiting = state.status == "awaiting_approval"
            state.status = "cancelled"
            state.checkpoint = None
            state.updated_at = time.time()
            seq = len(state.events) + 1
            state.events.append((seq, "run_cancelled", {"run_id": run_id, "reason": reason}))
            state.condition.notify_all()
            task = state.task

        if task is not None and not task.done():
            task.cancel()
            await asyncio.wait({task}, timeout=5.0)
        return {
            "run_id": run_id,
            "status": "cancelled",
            "cancelled": True,
            "was_awaiting_approval": was_awaiting,
        }

    async def _pump(
        self,
        state: RunState,
        async_gen: AsyncIterator[tuple[str, dict[str, Any]]],
    ) -> None:
        try:
            async for event_type, data in async_gen:
                payload = data if isinstance(data, dict) else {"value": data}
                async with state.condition:
                    if state.status == "cancelled":
                        break  # cancelled concurrently: drop late events
                    seq = len(state.events) + 1
                    state.events.append((seq, event_type, payload))
                    state.updated_at = time.time()
                    if event_type == "approval_required":
                        state.status = "awaiting_approval"
                        state.checkpoint = payload
                    elif event_type == "run_complete":
                        state.status = "completed"
                        state.checkpoint = None
                    elif event_type == "error":
                        state.status = "error"
                    state.condition.notify_all()
        except asyncio.CancelledError:
            # ``cancel_run`` already recorded ``run_cancelled``; for any other
            # cancellation source (e.g. server shutdown) record it here.
            async with state.condition:
                if state.status == "running":
                    state.status = "cancelled"
                    seq = len(state.events) + 1
                    state.events.append((seq, "run_cancelled", {"run_id": state.run_id, "reason": "后台任务被取消"}))
                state.updated_at = time.time()
                state.condition.notify_all()
            raise
        except Exception as exc:
            async with state.condition:
                seq = len(state.events) + 1
                state.events.append((seq, "error", {"message": str(exc) or "后台任务执行异常"}))
                state.status = "error"
                state.updated_at = time.time()
                state.condition.notify_all()
        finally:
            async with state.condition:
                if state.status == "running":
                    state.status = "completed"
                    state.updated_at = time.time()
                state.condition.notify_all()

    def start_run(
        self,
        run_id: str,
        session_id: str,
        async_gen: AsyncIterator[tuple[str, dict[str, Any]]],
    ) -> RunState:
        """Start a new background run task decoupled from the caller's HTTP stream."""
        self.cleanup_expired_runs(max_runs=max(0, self._max_retained_runs - 1))
        state = RunState(run_id=run_id, session_id=session_id, status="running")
        self._runs[run_id] = state
        self._session_latest_run[session_id] = run_id
        state.task = asyncio.create_task(self._pump(state, async_gen), name=f"studio-run-{run_id}")
        return state

    def continue_run(
        self,
        run_id: str,
        session_id: str,
        async_gen: AsyncIterator[tuple[str, dict[str, Any]]],
    ) -> tuple[RunState, int]:
        """Continue an existing paused run (or allocate a fresh RunState after restart).

        Returns ``(state, start_after_seq)`` so the resume SSE endpoint streams
        only the newly produced events while ``GET /api/runs/{run_id}/events``
        retains the full monotonic sequence from ``seq=1``.
        """
        existing = self._runs.get(run_id)
        if existing is not None and existing.session_id == session_id:
            start_after_seq = existing.last_seq
            existing.status = "running"
            existing.checkpoint = None
            existing.updated_at = time.time()
            # Ensure condition is bound to current event loop cleanly
            existing.condition = asyncio.Condition()
            existing.task = asyncio.create_task(
                self._pump(existing, async_gen),
                name=f"studio-run-resume-{run_id}",
            )
            self._session_latest_run[session_id] = run_id
            return existing, start_after_seq

        state = self.start_run(run_id, session_id, async_gen)
        return state, 0

    def get_run(self, run_id: str) -> RunState | None:
        return self._runs.get(run_id)

    async def subscribe(
        self,
        run_id: str,
        after_seq: int = 0,
    ) -> AsyncIterator[tuple[int, str, dict[str, Any]]]:
        """Yield buffered events with ``seq > after_seq`` then tail live until terminal."""
        state = self._runs.get(run_id)
        if state is None:
            raise KeyError(f"Run not found: {run_id}")

        cursor = max(0, int(after_seq))
        while True:
            async with state.condition:
                batch = state.events[cursor:]
                if not batch:
                    if state.status in TERMINAL_STATUSES:
                        break
                    await state.condition.wait()
                    continue
                status_snapshot = state.status
                total_len = len(state.events)

            for seq, ev_type, data in batch:
                cursor = seq
                yield (seq, ev_type, data)

            if cursor >= total_len and status_snapshot in TERMINAL_STATUSES:
                break

    def get_active_run(
        self,
        session_id: str,
        store: StudioStore | None = None,
    ) -> dict[str, Any] | None:
        """Return active or awaiting-approval run info for a session (memory + SQLite fallback)."""
        latest_run_id = self._session_latest_run.get(session_id)
        if latest_run_id:
            state = self._runs.get(latest_run_id)
            if state is not None and state.status in ("running", "awaiting_approval"):
                result: dict[str, Any] = {
                    "run_id": state.run_id,
                    "status": state.status,
                    "last_seq": state.last_seq,
                }
                if state.checkpoint is not None:
                    result["checkpoint"] = state.checkpoint
                return result

        # Fallback to SQLite pending_checkpoints so HITL approval survives server restarts
        effective_store = store or get_store()
        chk = effective_store.get_pending_checkpoint_for_session(session_id)
        if chk is not None:
            payload = chk.get("payload") if isinstance(chk.get("payload"), dict) else {}
            outline = payload.get("outline_preview") if isinstance(payload.get("outline_preview"), dict) else {}
            checkpoint_event = {
                "run_id": chk["run_id"],
                "checkpoint_id": chk["id"],
                "checkpoint_type": chk["checkpoint_type"],
                "artifact_type": str(
                    payload.get("artifact_type")
                    or outline.get("artifact_type")
                    or "pptx"
                ),
                "outline": outline,
                "message": str(payload.get("approval_message") or DEFAULT_APPROVAL_MESSAGE),
            }
            return {
                "run_id": chk["run_id"],
                "status": "awaiting_approval",
                "last_seq": 0,
                "checkpoint": checkpoint_event,
            }

        return None


_DEFAULT_RUN_MANAGER: RunManager | None = None


def get_run_manager() -> RunManager:
    global _DEFAULT_RUN_MANAGER
    if _DEFAULT_RUN_MANAGER is None:
        _DEFAULT_RUN_MANAGER = RunManager()
    return _DEFAULT_RUN_MANAGER
