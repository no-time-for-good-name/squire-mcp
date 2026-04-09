"""Server status tracking for Squire MCP."""

from __future__ import annotations

import enum
import time
from collections.abc import Callable


class ServerStatus(str, enum.Enum):
    """Possible states of the Squire server."""

    READY = "ready"
    BUSY = "busy"
    WAITING_EDITS_FINISHED = "waiting_edits_finished"


class StatusManager:
    """Tracks the current server status and latest results.

    State machine:
        READY → WAITING_EDITS_FINISHED  (via edits_start)
        WAITING_EDITS_FINISHED → READY  (via edits_finished; lock cleared)
        READY → BUSY                    (when a build or test run actually starts)
        BUSY → READY                    (when all work completes)
    """

    def __init__(
        self,
        on_change: Callable[[dict[str, object]], None] | None = None,
    ) -> None:
        self._on_change = on_change
        self._status = ServerStatus.READY
        self._work_refcount = 0
        self._last_build_output: str | None = None
        self._last_build_exit_code: int | None = None
        self._last_build_time: float | None = None
        self._last_test_output: str | None = None
        self._last_test_passed: int | None = None
        self._last_test_failed: int | None = None
        self._last_test_time: float | None = None

    def _notify(self) -> None:
        if self._on_change is not None:
            self._on_change(self.workspace_status())

    @property
    def status(self) -> ServerStatus:
        return self._status

    def set_status(self, status: ServerStatus) -> None:
        self._status = status
        self._notify()

    def is_accepting_work(self) -> bool:
        """Whether new builds/tests can be started (blocked during edits lock)."""
        return self._status != ServerStatus.WAITING_EDITS_FINISHED

    def begin_work(self) -> None:
        """Mark a build or test run as started."""
        self._work_refcount += 1
        if self._status == ServerStatus.READY:
            self._status = ServerStatus.BUSY
        self._notify()

    def end_work(self) -> None:
        """Mark a build or test run as finished; may transition BUSY → READY."""
        self._work_refcount = max(0, self._work_refcount - 1)
        if self._work_refcount == 0 and self._status == ServerStatus.BUSY:
            self._status = ServerStatus.READY
        self._notify()

    def reconcile_busy_state(self) -> None:
        """If BUSY but no work is active, return to READY (e.g. empty automation)."""
        if self._work_refcount <= 0 and self._status == ServerStatus.BUSY:
            self._work_refcount = 0
            self._status = ServerStatus.READY
        self._notify()

    # -- Build result tracking --

    def record_build_result(
        self, output: str, exit_code: int, timestamp: float | None = None
    ) -> None:
        self._last_build_output = output
        self._last_build_exit_code = exit_code
        self._last_build_time = timestamp or time.time()
        self._notify()

    # -- Test result tracking --

    def record_test_result(
        self,
        output: str,
        passed: int,
        failed: int,
        timestamp: float | None = None,
    ) -> None:
        self._last_test_output = output
        self._last_test_passed = passed
        self._last_test_failed = failed
        self._last_test_time = timestamp or time.time()
        self._notify()

    # -- Workspace status snapshot --

    def workspace_status(self) -> dict[str, object]:
        """Return a structured snapshot of the workspace state."""
        result: dict[str, object] = {
            "server_status": self._status.value,
        }

        if self._last_build_output is not None:
            result["last_build"] = {
                "output": self._last_build_output,
                "exit_code": self._last_build_exit_code,
                "timestamp": self._last_build_time,
            }
        else:
            result["last_build"] = None

        if self._last_test_output is not None:
            result["last_tests"] = {
                "output": self._last_test_output,
                "passed": self._last_test_passed,
                "failed": self._last_test_failed,
                "timestamp": self._last_test_time,
            }
        else:
            result["last_tests"] = None

        return result
