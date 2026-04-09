"""Tests for ProcessManager."""

import pytest

from squire_mcp.core.process_manager import ProcessManager


@pytest.mark.asyncio
async def test_start_stop_empty() -> None:
    pm = ProcessManager([])
    await pm.start_all()
    await pm.stop_all()
