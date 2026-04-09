"""Shared test fixtures."""

from pathlib import Path

import pytest

from squire_mcp.config import BuildCommand, HealthCheck, SquireConfig, TestCommand


@pytest.fixture()
def sample_config() -> SquireConfig:
    """Provide a sample configuration for testing."""
    return SquireConfig(
        builds=[
            BuildCommand(name="test_build", command=["echo", "hello"]),
        ],
        tests=[
            TestCommand(name="unit", command=["pytest", "tests/"]),
        ],
        health_checks=[
            HealthCheck(name="disk", command=["df", "-h"]),
        ],
    )


@pytest.fixture()
def temp_config_file(tmp_path: Path) -> Path:
    """Create a temporary config file and return its path."""
    config_path = tmp_path / "squire_config.yaml"
    config_path.write_text(
        "builds:\n"
        "  - name: test_build\n"
        "    command: ['echo', 'hello']\n"
        "tests:\n"
        "  - name: unit\n"
        "    command: ['pytest', 'tests/']\n"
        "health_checks: []\n"
        "managed_processes: []\n"
    )
    return config_path
