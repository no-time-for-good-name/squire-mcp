"""HTTP API tests for squire_daemon (ASGI, no real port)."""

from __future__ import annotations

import asyncio
import contextlib

import httpx
import pytest
from httpx import ASGITransport

from squire_daemon.app import build_starlette_app
from squire_daemon.store import DaemonStore, sse_subscribe


@pytest.fixture
def asgi_client() -> httpx.AsyncClient:
    store = DaemonStore(session_stale_seconds=3600.0, shutdown_grace_seconds=0.01)

    def _no_server() -> None:
        return None

    app = build_starlette_app(store, get_server=_no_server)
    transport = ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_health(asgi_client: httpx.AsyncClient) -> None:
    r = await asgi_client.get("/health")
    assert r.status_code == 200
    assert r.json()["ok"] is True


@pytest.mark.asyncio
async def test_session_lifecycle(asgi_client: httpx.AsyncClient) -> None:
    r = await asgi_client.post("/api/v1/sessions")
    assert r.status_code == 200
    sid = r.json()["id"]
    pr = await asgi_client.post(f"/api/v1/sessions/{sid}/ping")
    assert pr.status_code == 204
    dr = await asgi_client.delete(f"/api/v1/sessions/{sid}")
    assert dr.status_code == 204


@pytest.mark.asyncio
async def test_workspace_register_and_snapshot(asgi_client: httpx.AsyncClient) -> None:
    wr = await asgi_client.post(
        "/api/v1/workspaces",
        json={
            "slug": "ws1",
            "root": "/tmp/ws1",
            "config_summary": {"builds": 1, "test_suites": 2, "health_checks": 0},
        },
    )
    assert wr.status_code == 200
    lr = await asgi_client.get("/api/v1/workspaces")
    assert lr.status_code == 200
    data = lr.json()
    assert len(data) == 1
    assert data[0]["slug"] == "ws1"
    snap = {
        "server_status": "ready",
        "last_build": None,
        "last_tests": None,
        "config_summary": {"builds": 1, "test_suites": 2, "health_checks": 0},
    }
    sr = await asgi_client.post("/api/v1/workspaces/ws1/snapshot", json=snap)
    assert sr.status_code == 200
    gr = await asgi_client.get("/api/v1/workspaces/ws1")
    assert gr.status_code == 200
    assert gr.json()["last_snapshot"]["server_status"] == "ready"


@pytest.mark.asyncio
async def test_snapshot_unknown_workspace(asgi_client: httpx.AsyncClient) -> None:
    r = await asgi_client.post(
        "/api/v1/workspaces/missing/snapshot",
        json={"server_status": "ready"},
    )
    assert r.status_code == 404


@pytest.mark.asyncio
async def test_store_set_snapshot_broadcasts_sse() -> None:
    store = DaemonStore(session_stale_seconds=3600.0)
    received = asyncio.Event()
    blob = {"v": ""}

    async def collect() -> None:
        async for chunk in sse_subscribe(store):
            blob["v"] += chunk.decode()
            if "snapshot" in blob["v"] and "busy" in blob["v"]:
                received.set()
                return

    task = asyncio.create_task(collect())
    await asyncio.sleep(0.02)
    await store.upsert_workspace("live", "/r", {})
    await store.set_snapshot(
        "live",
        {"server_status": "busy", "last_build": None, "last_tests": None},
    )
    await asyncio.wait_for(received.wait(), timeout=2.0)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    assert "busy" in blob["v"]




@pytest.mark.asyncio
async def test_token_rejects_unauthorized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SQUIRE_DAEMON_TOKEN", "secret")
    store = DaemonStore(session_stale_seconds=3600.0)
    app = build_starlette_app(store, get_server=lambda: None)
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.post("/api/v1/sessions")
        assert r.status_code == 401
        ok = await c.post(
            "/api/v1/sessions",
            headers={"X-Squire-Token": "secret"},
        )
        assert ok.status_code == 200
