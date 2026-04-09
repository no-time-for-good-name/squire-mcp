"""In-memory workspace registry, MCP sessions, and SSE subscribers."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class WorkspaceRecord:
    slug: str
    root: str
    config_summary: dict[str, int] = field(default_factory=dict)
    last_snapshot: dict[str, Any] | None = None
    last_seen: float = field(default_factory=time.time)


class DaemonStore:
    """Process-local state for the Squire daemon."""

    def __init__(
        self,
        *,
        session_stale_seconds: float = 30.0,
        shutdown_grace_seconds: float = 2.0,
        get_server: Callable[[], Any | None] | None = None,
    ) -> None:
        self._session_stale = session_stale_seconds
        self._shutdown_grace = shutdown_grace_seconds
        self._get_server = get_server
        self._sessions: dict[str, float] = {}
        self._workspaces: dict[str, WorkspaceRecord] = {}
        self._sse_queues: set[asyncio.Queue[str]] = set()
        self._shutdown_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    def set_server_getter(self, get_server: Callable[[], Any | None]) -> None:
        self._get_server = get_server

    def _cancel_shutdown(self) -> None:
        if self._shutdown_task is not None and not self._shutdown_task.done():
            self._shutdown_task.cancel()
        self._shutdown_task = None

    def _schedule_shutdown_if_idle(self) -> None:
        if self._sessions:
            return
        self._cancel_shutdown()
        loop = asyncio.get_event_loop()

        async def _delayed() -> None:
            try:
                await asyncio.sleep(self._shutdown_grace)
                if self._sessions:
                    return
                get_srv = self._get_server
                if get_srv is None:
                    return
                srv = get_srv()
                if srv is not None:
                    srv.should_exit = True
            except asyncio.CancelledError:
                return

        self._shutdown_task = loop.create_task(_delayed(), name="squire-daemon-shutdown")

    async def broadcast_event(self, event: dict[str, Any]) -> None:
        line = "data: " + json.dumps(event, separators=(",", ":")) + "\n\n"
        dead: list[asyncio.Queue[str]] = []
        for q in self._sse_queues:
            try:
                q.put_nowait(line)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._sse_queues.discard(q)

    def register_sse_queue(self, q: asyncio.Queue[str]) -> None:
        self._sse_queues.add(q)

    def unregister_sse_queue(self, q: asyncio.Queue[str]) -> None:
        self._sse_queues.discard(q)

    async def create_session(self) -> str:
        async with self._lock:
            self._cancel_shutdown()
            sid = str(uuid.uuid4())
            self._sessions[sid] = time.monotonic()
        return sid

    async def ping_session(self, session_id: str) -> bool:
        async with self._lock:
            if session_id not in self._sessions:
                return False
            self._sessions[session_id] = time.monotonic()
        return True

    async def delete_session(self, session_id: str) -> None:
        async with self._lock:
            self._sessions.pop(session_id, None)
        self._schedule_shutdown_if_idle()

    async def prune_stale_sessions(self) -> None:
        now = time.monotonic()
        removed = False
        async with self._lock:
            stale = [
                sid
                for sid, t in self._sessions.items()
                if now - t > self._session_stale
            ]
            for sid in stale:
                self._sessions.pop(sid, None)
                removed = True
        if removed:
            self._schedule_shutdown_if_idle()

    async def upsert_workspace(
        self,
        slug: str,
        root: str,
        config_summary: dict[str, int] | None = None,
    ) -> WorkspaceRecord:
        async with self._lock:
            rec = self._workspaces.get(slug)
            if rec is None:
                rec = WorkspaceRecord(
                    slug=slug,
                    root=root,
                    config_summary=dict(config_summary or {}),
                )
                self._workspaces[slug] = rec
            else:
                rec.root = root
                if config_summary is not None:
                    rec.config_summary = config_summary
            rec.last_seen = time.time()
        return rec

    async def set_snapshot(self, slug: str, snapshot: dict[str, Any]) -> None:
        async with self._lock:
            rec = self._workspaces.get(slug)
            if rec is None:
                return
            rec.last_snapshot = snapshot
            rec.last_seen = time.time()
        await self.broadcast_event(
            {"type": "snapshot", "slug": slug, "payload": snapshot}
        )

    async def list_workspaces(self) -> list[WorkspaceRecord]:
        async with self._lock:
            return sorted(self._workspaces.values(), key=lambda w: w.slug)

    async def get_workspace(self, slug: str) -> WorkspaceRecord | None:
        async with self._lock:
            return self._workspaces.get(slug)

    def session_count(self) -> int:
        return len(self._sessions)


async def sse_subscribe(store: DaemonStore) -> AsyncIterator[bytes]:
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
    store.register_sse_queue(q)
    try:
        yield b"data: {\"type\":\"connected\"}\n\n"
        while True:
            line = await q.get()
            yield line.encode("utf-8")
    finally:
        store.unregister_sse_queue(q)
