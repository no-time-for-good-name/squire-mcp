"""Tests for HealthChecker."""

import sys
from pathlib import Path

import pytest

from squire_mcp.config import HealthCheck
from squire_mcp.core.health_check import HealthChecker


@pytest.mark.asyncio
async def test_custom_check_command_success() -> None:
    hc = HealthChecker(
        [
            HealthCheck(
                name="ok",
                type="custom",
                command=[sys.executable, "-c", "print('ok')"],
            )
        ],
        Path.cwd(),
    )
    r = await hc.check_health("ok")
    assert r["healthy"] is True


@pytest.mark.asyncio
async def test_custom_check_command_failure() -> None:
    hc = HealthChecker(
        [
            HealthCheck(
                name="bad",
                type="custom",
                command=[sys.executable, "-c", "raise SystemExit(1)"],
            )
        ],
        Path.cwd(),
    )
    r = await hc.check_health("bad")
    assert r["healthy"] is False


@pytest.mark.asyncio
async def test_get_system_health_shape() -> None:
    hc = HealthChecker([], Path.cwd())
    r = await hc.get_system_health()
    assert "cpu_percent" in r
    assert "memory_percent" in r
    assert "disk_usage" in r
    assert r["checks"] == []
