"""Build monitor — tracks build status and history."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from collections import deque
from pathlib import Path

from squire_mcp.config import BuildCommand
from squire_mcp.core.subprocess_runner import resolve_working_dir, run_command
from squire_mcp.server_status import StatusManager


class BuildMonitor:
    """Monitors build execution and stores results in memory."""

    def __init__(
        self,
        builds: list[BuildCommand],
        workspace_root: Path,
        *,
        status: StatusManager | None = None,
    ) -> None:
        self._builds = {b.name: b for b in builds}
        self._workspace_root = workspace_root
        self._status = status
        self._records: dict[str, dict[str, object]] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._history: deque[str] = deque(maxlen=500)

    def _new_record(
        self,
        build_id: str,
        name: str,
        *,
        state: str,
    ) -> None:
        now = time.time()
        self._records[build_id] = {
            "build_id": build_id,
            "name": name,
            "state": state,
            "start_time": None,
            "end_time": None,
            "exit_code": None,
            "output": "",
            "errors": "",
        }
        if state == "running":
            self._records[build_id]["start_time"] = now

    async def _run_build(
        self,
        build_id: str,
        spec: BuildCommand,
        extra_args: list[str] | None,
    ) -> None:
        status = self._status
        if status is not None:
            status.begin_work()
        rec = self._records[build_id]
        argv = list(spec.command)
        if extra_args:
            argv = argv + list(extra_args)
        cwd = resolve_working_dir(spec.working_dir, self._workspace_root)
        try:
            rec["state"] = "running"
            if rec["start_time"] is None:
                rec["start_time"] = time.time()
            code, output = await run_command(
                argv,
                cwd=cwd,
                timeout_seconds=spec.timeout_seconds,
            )
            rec["exit_code"] = code
            rec["output"] = output
            rec["state"] = "completed" if code == 0 else "failed"
            rec["end_time"] = time.time()
            if status is not None:
                status.record_build_result(output, int(code))
        except asyncio.CancelledError:
            rec["state"] = "cancelled"
            rec["end_time"] = time.time()
            rec["errors"] = "Build cancelled."
            raise
        except TimeoutError:
            rec["state"] = "failed"
            rec["exit_code"] = -1
            msg = f"Build timed out after {spec.timeout_seconds}s."
            rec["output"] = (rec["output"] if isinstance(rec["output"], str) else "") + msg
            rec["errors"] = msg
            rec["end_time"] = time.time()
            if status is not None:
                status.record_build_result(msg, -1)
        except Exception as e:
            rec["state"] = "failed"
            rec["exit_code"] = -1
            rec["errors"] = str(e)
            rec["end_time"] = time.time()
            if status is not None:
                status.record_build_result(str(e), -1)
        finally:
            if status is not None:
                status.end_work()
            self._tasks.pop(build_id, None)

    async def trigger_build(self, build_name: str, args: list[str] | None = None) -> str:
        """Trigger a build by name and return the build ID."""
        if self._status is not None and not self._status.is_accepting_work():
            raise ValueError("Server is waiting for edits_finished; not accepting new builds.")
        if build_name not in self._builds:
            raise ValueError(f"Unknown build: {build_name!r}")
        spec = self._builds[build_name]
        build_id = str(uuid.uuid4())
        self._new_record(build_id, build_name, state="pending")
        self._history.appendleft(build_id)
        task = asyncio.create_task(
            self._run_build(build_id, spec, args),
            name=f"squire-build-{build_name}-{build_id[:8]}",
        )
        self._tasks[build_id] = task
        return build_id

    async def get_build_status(self, build_id: str) -> dict[str, object]:
        """Get the status of a specific build."""
        if build_id not in self._records:
            raise ValueError(f"Unknown build_id: {build_id!r}")
        return dict(self._records[build_id])

    async def get_latest_builds(self, limit: int = 10) -> list[dict[str, object]]:
        """Get the most recent builds."""
        out: list[dict[str, object]] = []
        for bid in self._history:
            if len(out) >= limit:
                break
            if bid in self._records:
                out.append(dict(self._records[bid]))
        return out

    async def cancel_build(self, build_id: str) -> bool:
        """Cancel a running build by ID."""
        task = self._tasks.get(build_id)
        if task is None or task.done():
            return False
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        rec = self._records.get(build_id)
        return rec is not None and rec.get("state") == "cancelled"

    async def cancel_all(self) -> None:
        """Cancel all running builds."""
        ids = list(self._tasks.keys())
        for bid in ids:
            await self.cancel_build(bid)

    async def cleanup(self) -> None:
        """Release resources held by the monitor."""
        await self.cancel_all()

    async def wait_for_build(self, build_id: str) -> None:
        """Wait until *build_id* reaches a terminal state."""
        while True:
            st = await self.get_build_status(build_id)
            if st["state"] in ("completed", "failed", "cancelled"):
                return
            await asyncio.sleep(0.05)

    def last_status_for_name(self, name: str) -> dict[str, object] | None:
        """Most recent completed (or running) record for *name*, if any."""
        best: tuple[float, dict[str, object]] | None = None
        for rec in self._records.values():
            if rec.get("name") != name:
                continue
            end = rec.get("end_time")
            start = rec.get("start_time")
            ts = float(end) if isinstance(end, (int, float)) else 0.0
            if ts == 0.0 and isinstance(start, (int, float)):
                ts = float(start)
            d = dict(rec)
            if best is None or ts >= best[0]:
                best = (ts, d)
        return None if best is None else best[1]
