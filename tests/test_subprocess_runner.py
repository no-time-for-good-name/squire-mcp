"""Tests for subprocess_runner."""

import asyncio
import sys
from pathlib import Path

import pytest

from squire_mcp.core.subprocess_runner import resolve_working_dir, run_command


@pytest.mark.asyncio
async def test_run_command_success() -> None:
    code, out = await run_command(
        [sys.executable, "-c", "print('hi')"],
        timeout_seconds=30,
    )
    assert code == 0
    assert "hi" in out


@pytest.mark.asyncio
async def test_run_command_failure() -> None:
    code, _out = await run_command(
        [sys.executable, "-c", "raise SystemExit(2)"],
        timeout_seconds=30,
    )
    assert code == 2


@pytest.mark.asyncio
async def test_run_command_timeout() -> None:
    with pytest.raises(TimeoutError):
        await run_command(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            timeout_seconds=1,
        )


@pytest.mark.asyncio
async def test_run_command_cancel() -> None:
    task = asyncio.create_task(
        run_command(
            [sys.executable, "-c", "import time; time.sleep(60)"],
            timeout_seconds=None,
        )
    )
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_resolve_working_dir_relative(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    p = resolve_working_dir("subdir", root)
    assert p == (root / "subdir").resolve()


def test_resolve_working_dir_default_is_workspace_root(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    assert resolve_working_dir(None, root) == root
    assert resolve_working_dir("", root) == root


def test_resolve_working_dir_absolute(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    sub = (root / "a").resolve()
    sub.mkdir()
    assert resolve_working_dir(str(sub), root) == sub
