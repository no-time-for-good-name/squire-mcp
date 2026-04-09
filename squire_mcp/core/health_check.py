"""Health checker — monitors dev environment health."""

from __future__ import annotations

from squire_mcp.config import HealthCheck


class HealthChecker:
    """Runs health checks and reports system status."""

    def __init__(self, checks: list[HealthCheck]) -> None:
        self._checks = {c.name: c for c in checks}

    async def check_health(self, check_name: str) -> dict[str, object]:
        """Run a specific health check."""
        raise NotImplementedError

    async def get_system_health(self) -> dict[str, object]:
        """Get overall system health including CPU, memory, disk usage."""
        raise NotImplementedError

    async def list_health_checks(self) -> list[str]:
        """List all configured health check names."""
        return list(self._checks.keys())
