"""Test runner — executes test suites in the background."""

from __future__ import annotations

from squire_mcp.config import TestCommand
from squire_mcp.server_status import StatusManager


class TestRunner:
    """Runs test suites and stores results in memory."""

    def __init__(
        self, tests: list[TestCommand], status: StatusManager | None = None
    ) -> None:
        self._tests = {t.name: t for t in tests}
        self._status = status

    async def run_tests(
        self,
        test_name: str,
        args: list[str] | None = None,
        background: bool = False,
    ) -> str | dict[str, object]:
        """Run tests and return results or a run ID for background execution."""
        raise NotImplementedError

    async def get_test_results(self, run_id: str) -> dict[str, object]:
        """Get results for a specific test run."""
        raise NotImplementedError

    async def get_latest_test_results(
        self, limit: int = 10
    ) -> list[dict[str, object]]:
        """Get the most recent test run results."""
        raise NotImplementedError

    async def cancel_all(self) -> None:
        """Cancel all running tests."""
        raise NotImplementedError

    async def cleanup(self) -> None:
        """Release resources held by the runner."""
