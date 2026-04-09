# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Squire MCP** is an MCP (Model Context Protocol) server that gives AI coding agents real-time "proprioception" — build status, background test results, and dev environment health — so autonomous agents can self-correct without human intervention.

- **Language:** Python (>=3.10)
- **License:** Apache 2.0
- **Package manager:** uv

## Commands

```bash
# Install dependencies
uv sync

# Run the MCP server (stdio; starts shared daemon for dashboard unless disabled)
uv run squire-mcp

# Run the HTTP daemon only (optional)
uv run squire-daemon

# Run tests
uv run pytest

# Lint
uv run ruff check .

# Format
uv run ruff format .

# Type check
uv run mypy squire_mcp squire_daemon

# MCP Inspector (dev tool)
uv run mcp dev squire_mcp/main.py
```

## Architecture

```
squire_mcp/
├── main.py                 # FastMCP app, stdio entry; daemon session + snapshot wiring
├── config.py               # Pydantic models; `workspace_slug`, config discovery
├── daemon_client.py        # httpx client for daemon REST API
├── daemon_lifecycle.py     # Health check, file-lock singleton spawn of daemon process
├── dashboard.py            # Legacy single-workspace Starlette app (debug / `create_dashboard_http_app`)
├── server_status.py        # Status machine; optional `on_change` → daemon snapshots
└── core/                   # BuildMonitor, TestRunner, HealthChecker, ProcessManager, subprocess_runner

squire_daemon/
├── main.py                 # uvicorn entry (`squire-daemon` console script)
├── app.py                  # Starlette routes: sessions, workspaces, SSE, dashboard pages
├── store.py                # In-memory workspaces/sessions; SSE fan-out; idle shutdown hook
└── dashboard.py            # Multi-workspace HTML (index + per-slug detail)
```

- **Entry points:** `squire_mcp.main:main` (stdio MCP); `squire_daemon.main:main` (HTTP daemon).
- **Lifecycle:** Each MCP process creates a daemon session (ping every 10s), registers its workspace when `workspace_slug` + config root exist, and pushes snapshots on status changes. When the last session ends or goes stale, the daemon exits after a short grace period.
- **Config:** Loaded from `.squire/config.yaml` or `.squire/config.yml` in the workspace root only (no upward search). `on_edits_finished` controls post-`edits_finished` automation.
- **Core modules:** Builds/tests use `asyncio.create_subprocess_exec`; health uses psutil and optional commands; `ProcessManager` starts configured processes at MCP lifespan startup.
