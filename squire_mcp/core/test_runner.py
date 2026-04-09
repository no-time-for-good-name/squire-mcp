"""Test runner — executes test suites in the background."""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
import uuid
from collections import deque
from pathlib import Path

from squire_mcp.config import TestCommand
from squire_mcp.core.subprocess_runner import resolve_working_dir, run_command
from squire_mcp.server_status import StatusManager

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
_PYTEST_PASSED = re.compile(r"(\d+)\s+passed")
_PYTEST_FAILED = re.compile(r"(\d+)\s+failed")


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE.sub("", text)


def parse_test_result_counts(
    framework: str, output: str, exit_code: int
) -> tuple[int, int]:
    if framework == "pytest":
        clean = _strip_ansi(output)
        passed = 0
        failed = 0
        if m := _PYTEST_PASSED.search(clean):
            passed = int(m.group(1))
        if m := _PYTEST_FAILED.search(clean):
            failed = int(m.group(1))
        if passed or failed:
            return passed, failed
    if exit_code == 0:
        return 1, 0
    return 0, 1


class TestRunner:
    """Runs test suites and stores results in memory."""

    def __init__(
        self,
        tests: list[TestCommand],
        workspace_root: Path,
        *,
        status: StatusManager | None = None,
    ) -> None:
        self._tests = {t.name: t for t in tests}
        self._workspace_root = workspace_root
        self._status = status
        self._records: dict[str, dict[str, object]] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._history: deque[str] = deque(maxlen=500)

    def _result_dict(self, run_id: str) -> dict[str, object]:
        return dict(self._records[run_id])

    async def _execute_test(
        self,
        run_id: str,
        spec: TestCommand,
        extra_args: list[str] | None,
    ) -> None:
        status = self._status
        if status is not None:
            status.begin_work()
        rec = self._records[run_id]
        argv = list(spec.command)
        if extra_args:
            argv = argv + list(extra_args)
        cwd = resolve_working_dir(spec.working_dir, self._workspace_root)
        start = time.time()
        try:
            rec["state"] = "running"
            rec["start_time"] = start
            code, output = await run_command(
                argv,
                cwd=cwd,
                timeout_seconds=spec.timeout_seconds,
            )
            duration = time.time() - start
            passed, failed = parse_test_result_counts(
                spec.framework, output, int(code)
            )
            rec["exit_code"] = int(code)
            rec["output"] = output
            rec["passed"] = passed
            rec["failed"] = failed
            rec["skipped"] = 0
            rec["errors"] = ""
            rec["status"] = "passed" if int(code) == 0 and failed == 0 else "failed"
            rec["state"] = "completed"
            rec["duration"] = duration
            rec["end_time"] = time.time()
            if status is not None:
                status.record_test_result(output, passed, failed)
        except asyncio.CancelledError:
            rec["state"] = "cancelled"
            rec["status"] = "cancelled"
            rec["end_time"] = time.time()
            rec["errors"] = "Test run cancelled."
            rec["duration"] = time.time() - start
            raise
        except TimeoutError:
            rec["state"] = "failed"
            rec["status"] = "failed"
            rec["exit_code"] = -1
            msg = f"Tests timed out after {spec.timeout_seconds}s."
            rec["output"] = msg
            rec["passed"] = 0
            rec["failed"] = 1
            rec["skipped"] = 0
            rec["errors"] = msg
            rec["duration"] = time.time() - start
            rec["end_time"] = time.time()
            if status is not None:
                status.record_test_result(msg, 0, 1)
        except Exception as e:
            rec["state"] = "failed"
            rec["status"] = "failed"
            rec["exit_code"] = -1
            rec["errors"] = str(e)
            rec["duration"] = time.time() - start
            rec["end_time"] = time.time()
            if status is not None:
                status.record_test_result(str(e), 0, 1)
        finally:
            if status is not None:
                status.end_work()
            self._tasks.pop(run_id, None)

    def _init_record(self, run_id: str, test_name: str) -> None:
        self._records[run_id] = {
            "run_id": run_id,
            "name": test_name,
            "state": "pending",
            "status": "pending",
            "start_time": None,
            "end_time": None,
            "exit_code": None,
            "output": "",
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "errors": "",
            "duration": 0.0,
        }

    async def run_tests(
        self,
        test_name: str,
        args: list[str] | None = None,
        background: bool = False,
    ) -> str | dict[str, object]:
        """Run tests and return results or a run ID for background execution."""
        if self._status is not None and not self._status.is_accepting_work():
            raise ValueError("Server is waiting for edits_finished; not accepting new test runs.")
        if test_name not in self._tests:
            raise ValueError(f"Unknown test suite: {test_name!r}")
        spec = self._tests[test_name]
        run_id = str(uuid.uuid4())
        self._init_record(run_id, test_name)
        self._history.appendleft(run_id)

        if background:

            async def _go() -> None:
                await self._execute_test(run_id, spec, args)

            task = asyncio.create_task(
                _go(),
                name=f"squire-test-{test_name}-{run_id[:8]}",
            )
            self._tasks[run_id] = task
            return run_id

        await self._execute_test(run_id, spec, args)
        return self._result_dict(run_id)

    async def get_test_results(self, run_id: str) -> dict[str, object]:
        """Get results for a specific test run."""
        if run_id not in self._records:
            raise ValueError(f"Unknown run_id: {run_id!r}")
        return self._result_dict(run_id)

    async def get_latest_test_results(self, limit: int = 10) -> list[dict[str, object]]:
        """Get the most recent test run results."""
        out: list[dict[str, object]] = []
        for rid in self._history:
            if len(out) >= limit:
                break
            if rid in self._records:
                out.append(self._result_dict(rid))
        return out

    async def cancel_all(self) -> None:
        """Cancel all running tests."""
        ids = list(self._tasks.keys())
        for rid in ids:
            task = self._tasks.get(rid)
            if task is None or task.done():
                continue
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def cleanup(self) -> None:
        """Release resources held by the runner."""
        await self.cancel_all()

    def last_result_for_name(self, name: str) -> dict[str, object] | None:
        """Most recent record for suite *name*, if any."""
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
