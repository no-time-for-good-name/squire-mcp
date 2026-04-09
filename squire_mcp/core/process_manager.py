"""Process manager — manages long-running dev processes."""

from __future__ import annotations

import asyncio
import contextlib
import subprocess
import sys
from pathlib import Path

from squire_mcp.config import ManagedProcess


class ProcessManager:
    """Starts, stops, and monitors long-running processes."""

    def __init__(self, processes: list[ManagedProcess]) -> None:
        self._specs = {p.name: p for p in processes}
        self._supervisors: dict[str, asyncio.Task[None]] = {}
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._stop = asyncio.Event()

    def _resolve_cwd(self, working_dir: str) -> Path:
        p = Path(working_dir)
        if not p.is_absolute():
            p = Path.cwd() / p
        return p.resolve()

    async def _spawn_managed(
        self, argv: list[str], cwd: Path
    ) -> asyncio.subprocess.Process:
        if sys.platform == "win32":
            return await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(cwd),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        return await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(cwd),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )

    async def _supervise(self, name: str, spec: ManagedProcess) -> None:
        cwd = self._resolve_cwd(spec.working_dir)
        while not self._stop.is_set():
            proc = await self._spawn_managed(list(spec.command), cwd)
            self._procs[name] = proc
            try:
                await proc.wait()
            except asyncio.CancelledError:
                if proc.returncode is None:
                    proc.terminate()
                    try:
                        await asyncio.wait_for(proc.wait(), timeout=3.0)
                    except TimeoutError:
                        proc.kill()
                        await proc.wait()
                raise
            self._procs.pop(name, None)
            if self._stop.is_set():
                break
            if not spec.auto_restart:
                break
            await asyncio.sleep(0.5)

    async def start_all(self) -> None:
        """Start a supervisor task for each configured process."""
        self._stop.clear()
        for name, spec in self._specs.items():
            existing = self._supervisors.get(name)
            if existing is not None and not existing.done():
                continue
            self._supervisors[name] = asyncio.create_task(
                self._supervise(name, spec),
                name=f"squire-managed-{name}",
            )

    async def stop_all(self) -> None:
        """Stop supervisors and terminate child processes."""
        self._stop.set()
        for proc in list(self._procs.values()):
            if proc.returncode is None:
                proc.terminate()
        for t in list(self._supervisors.values()):
            if not t.done():
                t.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await t
        self._supervisors.clear()
        self._procs.clear()
        self._stop = asyncio.Event()
