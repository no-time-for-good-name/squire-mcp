"""Async subprocess execution with timeout, cancellation, and capped output."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

DEFAULT_MAX_OUTPUT_BYTES = 2 * 1024 * 1024


def resolve_working_dir(working_dir: str | None, workspace_root: Path) -> Path:
    """Resolve working directory for a subprocess.

    * None or empty string means *workspace_root*.
    * Absolute paths are resolved as-is.
    * Relative paths are resolved under *workspace_root* (not process CWD).
    """
    root = workspace_root.resolve()
    if working_dir is None or working_dir == "":
        return root
    p = Path(working_dir)
    if p.is_absolute():
        return p.resolve()
    return (root / p).resolve()


async def _read_stream_capped(stream: asyncio.StreamReader, max_bytes: int) -> bytes:
    """Read until EOF, keeping at most the last *max_bytes*."""
    chunks: list[bytes] = []
    total = 0
    while True:
        block = await stream.read(65536)
        if not block:
            break
        total += len(block)
        chunks.append(block)
        if total > max_bytes:
            joined = b"".join(chunks)
            chunks = [joined[-max_bytes:]]
            total = len(chunks[0])
    return b"".join(chunks)


async def _communicate_capped(
    proc: asyncio.subprocess.Process, max_output_bytes: int
) -> tuple[bytes, bytes]:
    assert proc.stdout is not None
    assert proc.stderr is not None
    half = max(max_output_bytes // 2, 4096)
    out_task = asyncio.create_task(_read_stream_capped(proc.stdout, half))
    err_task = asyncio.create_task(_read_stream_capped(proc.stderr, half))
    await proc.wait()
    out_bytes, err_bytes = await asyncio.gather(out_task, err_task)
    return out_bytes, err_bytes


async def run_command(
    argv: list[str],
    *,
    cwd: str | Path | None = None,
    timeout_seconds: int | float | None = None,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> tuple[int, str]:
    """Run *argv* without a shell; return (exit_code, decoded stdout+stderr).

    On timeout or cancel, the process is terminated then killed if needed.
    """
    cwd_path = Path(cwd).resolve() if cwd is not None else Path.cwd()
    if sys.platform == "win32":
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(cwd_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(cwd_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    try:
        if timeout_seconds is not None:
            stdout_b, stderr_b = await asyncio.wait_for(
                _communicate_capped(proc, max_output_bytes),
                timeout=float(timeout_seconds),
            )
        else:
            stdout_b, stderr_b = await _communicate_capped(proc, max_output_bytes)
        code = proc.returncode
        if code is None:
            code = -1
    except TimeoutError:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3.0)
        except TimeoutError:
            proc.kill()
            await proc.wait()
        raise
    except asyncio.CancelledError:
        proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), timeout=3.0)
        except TimeoutError:
            proc.kill()
            await proc.wait()
        raise
    else:
        out = stdout_b.decode(errors="replace")
        err = stderr_b.decode(errors="replace")
        if out and err:
            text = out + "\n--- stderr ---\n" + err
        elif err:
            text = err
        else:
            text = out
        return int(code), text
