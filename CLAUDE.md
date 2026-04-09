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

# Run the MCP server
uv run squire-mcp

# Run tests
uv run pytest

# Lint
uv run ruff check .

# Format
uv run ruff format .

# Type check
uv run mypy squire_mcp

# MCP Inspector (dev tool)
uv run mcp dev squire_mcp/main.py
```

## Architecture

```
squire_mcp/
├── __init__.py          # Package version
├── main.py              # FastMCP app, tool/resource registration, entry point
├── config.py            # Pydantic config models (BuildCommand, TestCommand, etc.)
└── core/
    ├── build_monitor.py     # Build execution and status tracking
    ├── test_runner.py       # Background test execution
    ├── health_check.py      # Dev environment health checks
    └── process_manager.py   # Long-running process management
```

- **Entry point:** `squire_mcp.main:main` — creates FastMCP app and runs via stdio transport
- **Config:** Loaded from `squire_config.yaml` (searches up from CWD), validated with Pydantic
- **Core modules:** Stub implementations — tool/resource logic to be filled in incrementally
