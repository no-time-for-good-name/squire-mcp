"""Tests for BuildMonitor."""

import asyncio
import sys
from pathlib import Path

import pytest

from squire_mcp.config import BuildCommand
from squire_mcp.core.build_monitor import BuildMonitor
from squire_mcp.server_status import ServerStatus, StatusManager


@pytest.mark.asyncio
async def test_trigger_build_and_wait() -> None:
    status = StatusManager()
    mon = BuildMonitor(
        [BuildCommand(name="py_ok", command=[sys.executable, "-c", "print(1)"])],
        Path.cwd(),
        status=status,
    )
    bid = await mon.trigger_build("py_ok")
    await mon.wait_for_build(bid)
    st = await mon.get_build_status(bid)
    assert st["state"] == "completed"
    assert st["exit_code"] == 0
    ws = status.workspace_status()
    assert ws["last_build"] is not None
    assert ws["last_build"]["exit_code"] == 0


@pytest.mark.asyncio
async def test_trigger_build_rejects_when_waiting_edits() -> None:
    status = StatusManager()
    status.set_status(ServerStatus.WAITING_EDITS_FINISHED)
    mon = BuildMonitor(
        [BuildCommand(name="x", command=[sys.executable, "-c", "0"])],
        Path.cwd(),
        status=status,
    )
    with pytest.raises(ValueError, match="edits_finished"):
        await mon.trigger_build("x")


@pytest.mark.asyncio
async def test_cancel_build() -> None:
    status = StatusManager()
    mon = BuildMonitor(
        [
            BuildCommand(
                name="slow",
                command=[sys.executable, "-c", "import time; time.sleep(30)"],
            )
        ],
        Path.cwd(),
        status=status,
    )
    bid = await mon.trigger_build("slow")
    await asyncio.sleep(0.05)
    ok = await mon.cancel_build(bid)
    assert ok is True
    st = await mon.get_build_status(bid)
    assert st["state"] == "cancelled"
