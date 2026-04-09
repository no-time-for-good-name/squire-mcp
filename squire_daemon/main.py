"""Uvicorn entry point for the Squire daemon."""

from __future__ import annotations

import asyncio
import os
from typing import Any

import uvicorn

from squire_daemon.app import build_starlette_app
from squire_daemon.store import DaemonStore


def main() -> None:
    host = os.environ.get("SQUIRE_DAEMON_HOST", "127.0.0.1")
    port = int(os.environ.get("SQUIRE_DAEMON_PORT", "8200"))

    store = DaemonStore()
    server_holder: list[Any] = [None]

    def get_server() -> Any | None:
        return server_holder[0]

    app = build_starlette_app(store, get_server=get_server)

    async def _serve() -> None:
        config = uvicorn.Config(
            app,
            host=host,
            port=port,
            log_level=os.environ.get("SQUIRE_DAEMON_LOG_LEVEL", "warning"),
        )
        server = uvicorn.Server(config)
        server_holder[0] = server
        await server.serve()

    asyncio.run(_serve())


if __name__ == "__main__":
    main()
