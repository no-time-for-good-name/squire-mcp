"""Health checker — monitors dev environment health."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import psutil

from squire_mcp.config import HealthCheck
from squire_mcp.core.subprocess_runner import resolve_working_dir, run_command


def _disk_root() -> str:
    return "C:\\" if sys.platform == "win32" else "/"


def _process_running(name_fragment: str) -> bool:
    needle = name_fragment.lower()
    for proc in psutil.process_iter(attrs=["name"]):
        try:
            pname = proc.info.get("name")
            if pname and needle in str(pname).lower():
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


class HealthChecker:
    """Runs health checks and reports system status."""

    def __init__(self, checks: list[HealthCheck], workspace_root: Path) -> None:
        self._checks = {c.name: c for c in checks}
        self._workspace_root = workspace_root

    async def check_health(self, check_name: str) -> dict[str, object]:
        """Run a specific health check."""
        if check_name not in self._checks:
            raise ValueError(f"Unknown health check: {check_name!r}")
        spec = self._checks[check_name]
        ts = time.time()
        if spec.type == "process":
            if not spec.process_name:
                return {
                    "healthy": False,
                    "message": "process_name is required for type=process",
                    "details": {},
                    "timestamp": ts,
                }
            ok = _process_running(spec.process_name)
            return {
                "healthy": ok,
                "message": f"Process matching {spec.process_name!r}: {'found' if ok else 'not found'}",
                "details": {"process_name": spec.process_name},
                "timestamp": ts,
            }
        # custom (default)
        if not spec.command:
            return {
                "healthy": False,
                "message": "command is required for custom health checks",
                "details": {},
                "timestamp": ts,
            }
        cwd = resolve_working_dir(spec.working_dir, self._workspace_root)
        try:
            code, output = await run_command(
                list(spec.command),
                cwd=cwd,
                timeout_seconds=60,
            )
            healthy = spec.healthy_when in output if spec.healthy_when is not None else code == 0
            snippet = output[-4000:] if len(output) > 4000 else output
            return {
                "healthy": healthy,
                "message": "exit code 0" if code == 0 else f"exit code {code}",
                "details": {"exit_code": code, "output_tail": snippet},
                "timestamp": ts,
            }
        except TimeoutError:
            return {
                "healthy": False,
                "message": "Health check command timed out",
                "details": {},
                "timestamp": ts,
            }

    async def get_system_health(self) -> dict[str, object]:
        """Get overall system health including CPU, memory, disk usage."""
        cpu = psutil.cpu_percent(interval=0.1)
        vm = psutil.virtual_memory()
        disk_path = _disk_root()
        try:
            du = psutil.disk_usage(disk_path)
            disk_usage = {
                "path": disk_path,
                "percent": du.percent,
                "free_gb": round(du.free / (1024**3), 2),
            }
        except OSError:
            disk_usage = {"path": disk_path, "percent": None, "free_gb": None}
        return {
            "cpu_percent": cpu,
            "memory_percent": vm.percent,
            "disk_usage": disk_usage,
            "checks": [],
        }

    async def list_health_checks(self) -> list[str]:
        """List all configured health check names."""
        return list(self._checks.keys())
