"""Build monitor — tracks build status and history."""

from __future__ import annotations

from squire_mcp.config import BuildCommand
from squire_mcp.server_status import StatusManager


class BuildMonitor:
    """Monitors build execution and stores results in memory."""

    def __init__(
        self, builds: list[BuildCommand], status: StatusManager | None = None
    ) -> None:
        self._builds = {b.name: b for b in builds}
        self._status = status

    async def trigger_build(
        self, build_name: str, args: list[str] | None = None
    ) -> str:
        """Trigger a build by name and return the build ID."""
        raise NotImplementedError

    async def get_build_status(self, build_id: str) -> dict[str, object]:
        """Get the status of a specific build."""
        raise NotImplementedError

    async def get_latest_builds(self, limit: int = 10) -> list[dict[str, object]]:
        """Get the most recent builds."""
        raise NotImplementedError

    async def cancel_build(self, build_id: str) -> bool:
        """Cancel a running build by ID."""
        raise NotImplementedError

    async def cancel_all(self) -> None:
        """Cancel all running builds."""
        raise NotImplementedError

    async def cleanup(self) -> None:
        """Release resources held by the monitor."""
