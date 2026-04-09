"""Configuration models for Squire MCP."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class BuildCommand(BaseModel):
    """A configurable build command."""

    name: str
    command: list[str]
    working_dir: str = "."
    timeout_seconds: int = 300
    watch_pattern: str | None = None


class TestCommand(BaseModel):
    """A configurable test suite command."""

    name: str
    command: list[str]
    working_dir: str = "."
    framework: str = "pytest"
    timeout_seconds: int = 180


class HealthCheck(BaseModel):
    """A configurable health check."""

    name: str
    type: str = "custom"
    process_name: str | None = None
    command: list[str] | None = None
    healthy_when: str | None = None


class ManagedProcess(BaseModel):
    """A long-running process managed by Squire."""

    name: str
    command: list[str]
    working_dir: str = "."
    auto_restart: bool = False
    port: int | None = None


class SquireConfig(BaseModel):
    """Top-level Squire MCP configuration."""

    builds: list[BuildCommand] = Field(default_factory=list)
    tests: list[TestCommand] = Field(default_factory=list)
    health_checks: list[HealthCheck] = Field(default_factory=list)
    managed_processes: list[ManagedProcess] = Field(default_factory=list)

    @classmethod
    def load_from_file(cls, path: Path) -> "SquireConfig":
        """Load configuration from a YAML file."""
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data is None:
            return cls()
        return cls(**data)

    @classmethod
    def find_and_load(cls, start_dir: Path | None = None) -> "SquireConfig":
        """Search upward from *start_dir* (defaults to CWD) for ``squire_config.yaml`` or ``squire_config.yml``."""
        current = (start_dir or Path.cwd()).resolve()
        for _ in range(10):
            for name in ("squire_config.yaml", "squire_config.yml"):
                config_path = current / name
                if config_path.is_file():
                    return cls.load_from_file(config_path)
            if current.parent == current:
                break
            current = current.parent
        return cls()
