"""Async HTTP client for the Squire daemon (workspace + session APIs)."""

from __future__ import annotations

import os
from contextlib import suppress
from typing import Any
from urllib.parse import quote

import httpx


def _headers() -> dict[str, str]:
    token = os.environ.get("SQUIRE_DAEMON_TOKEN")
    if token:
        return {"X-Squire-Token": token}
    return {}


class DaemonHttpClient:
    """Thin wrapper around daemon REST endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._client = http_client or httpx.AsyncClient(
            base_url=self._base,
            headers=_headers(),
            timeout=httpx.Timeout(5.0, connect=2.0),
        )
        self._owns_client = http_client is None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def health(self) -> bool:
        try:
            r = await self._client.get("/health")
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def create_session(self) -> str | None:
        try:
            r = await self._client.post("/api/v1/sessions")
            if r.status_code != 200:
                return None
            data = r.json()
            sid = data.get("id")
            return str(sid) if sid else None
        except httpx.HTTPError:
            return None

    async def ping_session(self, session_id: str) -> None:
        with suppress(httpx.HTTPError):
            await self._client.post(f"/api/v1/sessions/{session_id}/ping")

    async def delete_session(self, session_id: str) -> None:
        with suppress(httpx.HTTPError):
            await self._client.delete(f"/api/v1/sessions/{session_id}")

    async def register_workspace(
        self,
        slug: str,
        root: str,
        config_summary: dict[str, int],
    ) -> bool:
        try:
            r = await self._client.post(
                "/api/v1/workspaces",
                json={
                    "slug": slug,
                    "root": root,
                    "config_summary": config_summary,
                },
            )
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def post_snapshot(self, slug: str, payload: dict[str, Any]) -> None:
        try:
            path = quote(slug, safe="")
            await self._client.post(f"/api/v1/workspaces/{path}/snapshot", json=payload)
        except httpx.HTTPError:
            pass
