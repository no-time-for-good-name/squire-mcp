"""Tests for ProcessManager."""

from pathlib import Path

import pytest

from squire_mcp.core.process_manager import ProcessManager


@pytest.mark.asyncio
async def test_start_stop_empty() -> None:
    pm = ProcessManager([], Path.cwd())
    await pm.start_all()
    await pm.stop_all()
