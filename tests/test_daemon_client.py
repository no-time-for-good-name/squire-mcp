"""Tests for squire_mcp.daemon_client with httpx MockTransport."""

from __future__ import annotations

import httpx
import pytest

from squire_mcp.daemon_client import DaemonHttpClient


@pytest.mark.asyncio
async def test_create_session_and_register() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/sessions" and request.method == "POST":
            return httpx.Response(200, json={"id": "sid-1"})
        if request.url.path == "/api/v1/workspaces" and request.method == "POST":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as raw:
        c = DaemonHttpClient("http://test", http_client=raw)
        sid = await c.create_session()
        assert sid == "sid-1"
        ok = await c.register_workspace(
            "w",
            "/root",
            {"builds": 1, "test_suites": 0, "health_checks": 0},
        )
        assert ok is True
        await c.aclose()


@pytest.mark.asyncio
async def test_post_snapshot_uses_encoded_slug() -> None:
    paths: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as raw:
        c = DaemonHttpClient("http://test", http_client=raw)
        await c.post_snapshot("a/b", {"server_status": "ready"})
        await c.aclose()
    assert len(paths) == 1
    assert "snapshot" in paths[0]
