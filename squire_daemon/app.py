"""Starlette ASGI application for the Squire daemon."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any, cast

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from squire_daemon.dashboard import DETAIL_HTML, INDEX_HTML
from squire_daemon.store import DaemonStore, sse_subscribe


def _expect_token(request: Request) -> bool:
    token = os.environ.get("SQUIRE_DAEMON_TOKEN")
    if not token:
        return True
    got = request.headers.get("x-squire-token") or request.headers.get("X-Squire-Token")
    return got == token


async def _json_body_async(request: Request) -> dict[str, Any]:
    raw = await request.body()
    if not raw:
        return {}
    val = json.loads(raw.decode("utf-8"))
    if not isinstance(val, dict):
        return {}
    return cast(dict[str, Any], val)


def build_starlette_app(
    store: DaemonStore,
    *,
    get_server: Callable[[], Any | None],
) -> Starlette:
    store.set_server_getter(get_server)

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    async def api_create_session(request: Request) -> JSONResponse:
        if not _expect_token(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        sid = await store.create_session()
        return JSONResponse({"id": sid})

    async def api_ping_session(request: Request) -> Response:
        if not _expect_token(request):
            return Response(status_code=401)
        sid = request.path_params["session_id"]
        ok = await store.ping_session(sid)
        return Response(status_code=204 if ok else 404)

    async def api_delete_session(request: Request) -> Response:
        if not _expect_token(request):
            return Response(status_code=401)
        sid = request.path_params["session_id"]
        await store.delete_session(sid)
        return Response(status_code=204)

    async def api_workspaces_collection(request: Request) -> JSONResponse:
        if request.method == "GET":
            rows = await store.list_workspaces()
            payload = [
                {
                    "slug": w.slug,
                    "root": w.root,
                    "config_summary": w.config_summary,
                    "last_snapshot": w.last_snapshot,
                    "last_seen": w.last_seen,
                }
                for w in rows
            ]
            return JSONResponse(payload)
        if not _expect_token(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        body = await _json_body_async(request)
        slug = body.get("slug")
        root = body.get("root")
        if not isinstance(slug, str) or not slug.strip():
            return JSONResponse({"error": "slug required"}, status_code=400)
        if not isinstance(root, str) or not root.strip():
            return JSONResponse({"error": "root required"}, status_code=400)
        cs = body.get("config_summary")
        summary: dict[str, int] | None = None
        if isinstance(cs, dict):
            summary = {
                "builds": int(cs.get("builds", 0)),
                "test_suites": int(cs.get("test_suites", 0)),
                "health_checks": int(cs.get("health_checks", 0)),
            }
        await store.upsert_workspace(slug.strip(), root.strip(), summary)
        return JSONResponse({"ok": True})

    async def api_get_workspace(request: Request) -> JSONResponse:
        slug = request.path_params["slug"]
        w = await store.get_workspace(slug)
        if w is None:
            return JSONResponse({"error": "not found"}, status_code=404)
        return JSONResponse(
            {
                "slug": w.slug,
                "root": w.root,
                "config_summary": w.config_summary,
                "last_snapshot": w.last_snapshot,
                "last_seen": w.last_seen,
            }
        )

    async def api_post_snapshot(request: Request) -> JSONResponse:
        if not _expect_token(request):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        slug = request.path_params["slug"]
        body = await _json_body_async(request)
        if not isinstance(body, dict):
            return JSONResponse({"error": "invalid body"}, status_code=400)
        w = await store.get_workspace(slug)
        if w is None:
            return JSONResponse({"error": "unknown workspace"}, status_code=404)
        await store.set_snapshot(slug, body)
        return JSONResponse({"ok": True})

    async def api_stream(_request: Request) -> StreamingResponse:
        async def gen() -> AsyncIterator[bytes]:
            async for chunk in sse_subscribe(store):
                yield chunk

        return StreamingResponse(gen(), media_type="text/event-stream")

    async def dash_index(_request: Request) -> HTMLResponse:
        return HTMLResponse(INDEX_HTML)

    async def dash_workspace(request: Request) -> HTMLResponse:
        slug = request.path_params["slug"]
        html = DETAIL_HTML.replace("___SLUG___", json.dumps(slug))
        return HTMLResponse(html)

    @asynccontextmanager
    async def lifespan(_app: Starlette) -> AsyncIterator[None]:
        async def _prune_loop() -> None:
            while True:
                await asyncio.sleep(5.0)
                await store.prune_stale_sessions()

        task = asyncio.create_task(_prune_loop(), name="squire-daemon-prune")
        yield
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    routes = [
        Route("/health", health, methods=["GET"]),
        Route("/api/v1/sessions", api_create_session, methods=["POST"]),
        Route("/api/v1/sessions/{session_id}/ping", api_ping_session, methods=["POST"]),
        Route("/api/v1/sessions/{session_id}", api_delete_session, methods=["DELETE"]),
        Route("/api/v1/workspaces", api_workspaces_collection, methods=["GET", "POST"]),
        Route("/api/v1/workspaces/{slug}", api_get_workspace, methods=["GET"]),
        Route("/api/v1/workspaces/{slug}/snapshot", api_post_snapshot, methods=["POST"]),
        Route("/api/v1/stream", api_stream, methods=["GET"]),
        Route("/dashboard", dash_index, methods=["GET"]),
        Route("/dashboard/w/{slug}", dash_workspace, methods=["GET"]),
    ]

    return Starlette(routes=routes, lifespan=lifespan)
