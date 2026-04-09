"""Process manager — manages long-running dev processes."""

from __future__ import annotations

from squire_mcp.config import ManagedProcess


class ProcessManager:
    """Starts, stops, and monitors long-running processes."""

    def __init__(self, processes: list[ManagedProcess]) -> None:
        self._processes = {p.name: p for p in processes}

    async def start_all(self) -> None:
        """Start all managed processes."""
        raise NotImplementedError

    async def stop_all(self) -> None:
        """Stop all managed processes."""
        raise NotImplementedError
