"""Start the shared Squire daemon when needed (singleton via file lock)."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse

import httpx
from filelock import FileLock, Timeout
from platformdirs import user_cache_dir


def resolve_daemon_endpoint() -> tuple[str, str, int]:
    """Return ``(base_url, host, port)`` for the daemon HTTP API."""
    raw = os.environ.get("SQUIRE_DAEMON_URL")
    if raw:
        parsed = urlparse(raw)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 8200
        scheme = parsed.scheme or "http"
        base = f"{scheme}://{host}:{port}"
        return base, host, port
    host = os.environ.get("SQUIRE_DAEMON_HOST", "127.0.0.1")
    port = int(os.environ.get("SQUIRE_DAEMON_PORT", "8200"))
    return f"http://{host}:{port}", host, port


def _sync_health(base_url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/health", timeout=0.75) as resp:
            code = getattr(resp, "status", None)
            return bool(code == 200)
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _spawn_daemon_locked(host: str, port: int) -> None:
    cache = user_cache_dir("squire", appauthor=False)
    os.makedirs(cache, exist_ok=True)
    lock_path = os.path.join(cache, "daemon.lock")
    lock = FileLock(lock_path)
    try:
        lock.acquire(timeout=30.0)
    except Timeout:
        return
    try:
        base = f"http://{host}:{port}"
        if _sync_health(base):
            return
        env: dict[str, str] = dict(os.environ)
        env["SQUIRE_DAEMON_HOST"] = host
        env["SQUIRE_DAEMON_PORT"] = str(port)
        argv = [sys.executable, "-m", "squire_daemon"]
        if sys.platform == "win32":
            flags = subprocess.CREATE_NO_WINDOW | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            subprocess.Popen(  # noqa: S603
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
                creationflags=flags,
            )
        else:
            subprocess.Popen(  # noqa: S603
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
                start_new_session=True,
            )
    finally:
        lock.release()


async def _async_health(client: httpx.AsyncClient) -> bool:
    try:
        r = await client.get("/health")
        return r.status_code == 200
    except httpx.HTTPError:
        return False


async def ensure_daemon_running() -> None:
    """If daemon is not reachable, try to start it (single winner via file lock)."""
    base, host, port = resolve_daemon_endpoint()
    async with httpx.AsyncClient(base_url=base, timeout=httpx.Timeout(3.0, connect=1.0)) as c:
        if await _async_health(c):
            return

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _spawn_daemon_locked, host, port)

    async with httpx.AsyncClient(base_url=base, timeout=httpx.Timeout(3.0, connect=1.0)) as c2:
        for _ in range(60):
            if await _async_health(c2):
                return
            await asyncio.sleep(0.15)

    print(
        "[squire-mcp] Warning: Squire daemon not reachable at "
        f"{base}; dashboard and multi-workspace UI unavailable.",
        file=sys.stderr,
        flush=True,
    )
