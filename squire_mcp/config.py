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


class OnEditsFinished(BaseModel):
    """Optional automation when the agent calls ``edits_finished``."""

    run_tests: bool = True
    run_builds: bool = False


def resolve_squire_config_path_in_workspace(workspace_root: Path) -> Path | None:
    """Return the path to a Squire config file inside *workspace_root* only.

    Parent directories are not searched. This is the single resolver used for MCP
    sandboxing: config must live next to the IDE workspace root, not above it.

    Precedence: ``squire_config.yaml`` then ``squire_config.yml`` (same as prior
    per-directory lookup).
    """
    root = workspace_root.resolve()
    for name in ("squire_config.yaml", "squire_config.yml"):
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


class SquireConfig(BaseModel):
    """Top-level Squire MCP configuration."""

    workspace_slug: str | None = None
    builds: list[BuildCommand] = Field(default_factory=list)
    tests: list[TestCommand] = Field(default_factory=list)
    health_checks: list[HealthCheck] = Field(default_factory=list)
    managed_processes: list[ManagedProcess] = Field(default_factory=list)
    on_edits_finished: OnEditsFinished = Field(default_factory=OnEditsFinished)

    @classmethod
    def load_from_file(cls, path: Path) -> "SquireConfig":
        """Load configuration from a YAML file."""
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data is None:
            return cls()
        return cls(**data)

    @classmethod
    def find_config_file(cls, start_dir: Path | None = None) -> Path | None:
        """Return the config path inside the workspace directory only.

        *start_dir* is the workspace root (typically the IDE folder). Parent folders
        are not searched. Defaults to the process current working directory when omitted.
        """
        root = (start_dir or Path.cwd()).resolve()
        return resolve_squire_config_path_in_workspace(root)

    @classmethod
    def find_workspace_root(cls, start_dir: Path | None = None) -> Path | None:
        """Workspace directory if a config file exists there, else *None*."""
        p = cls.find_config_file(start_dir)
        return p.parent.resolve() if p else None

    @classmethod
    def find_and_load(cls, start_dir: Path | None = None) -> "SquireConfig":
        """Load config from ``squire_config.yaml`` or ``.yml`` in the workspace directory only."""
        path = cls.find_config_file(start_dir)
        if path is not None:
            return cls.load_from_file(path)
        return cls()

    @classmethod
    def find_and_load_in_workspace(cls, workspace_root: Path) -> "SquireConfig":
        """Same as :meth:`find_and_load` with an explicit workspace root (MCP / IDE folder)."""
        return cls.find_and_load(start_dir=workspace_root)


def initialize_squire_config_yml(workspace_root: Path | None = None) -> str:
    """Create an empty ``squire_config.yml`` in *workspace_root* when no config file is there.

    Looks only at the given directory (not parent folders). If ``workspace_root`` is
    omitted, uses the current working directory (resolved).

    Return messages intentionally omit filesystem paths so callers (for example the
    MCP ``initialize_project`` tool) do not expose host directory layout.

    Returns:
        A short human-readable status message.
    """
    root = (workspace_root or Path.cwd()).resolve()
    existing = resolve_squire_config_path_in_workspace(root)
    if existing is not None:
        if existing.name == "squire_config.yml":
            return "squire_config.yml already exists in the workspace directory."
        return (
            "squire_config.yaml already exists in the workspace directory; "
            "not creating squire_config.yml."
        )
    yml = root / "squire_config.yml"
    yml.write_text("", encoding="utf-8")
    return "Created empty squire_config.yml in the workspace directory."
