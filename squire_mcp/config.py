"""Configuration models for Squire MCP."""

from pathlib import Path

import yaml
from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class BuildCommand(BaseModel):
    """A configurable build command."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    command: list[str]
    working_dir: str | None = Field(
        default=None,
        validation_alias=AliasChoices("workingDir", "working_dir"),
    )
    timeout_seconds: int = 300
    watch_pattern: str | None = None


class TestCommand(BaseModel):
    """A configurable test suite command."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    command: list[str]
    working_dir: str | None = Field(
        default=None,
        validation_alias=AliasChoices("workingDir", "working_dir"),
    )
    framework: str = "pytest"
    timeout_seconds: int = 180


class HealthCheck(BaseModel):
    """A configurable health check."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    type: str = "custom"
    process_name: str | None = None
    command: list[str] | None = None
    healthy_when: str | None = None
    working_dir: str | None = Field(
        default=None,
        validation_alias=AliasChoices("workingDir", "working_dir"),
    )


class ManagedProcess(BaseModel):
    """A long-running process managed by Squire."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    command: list[str]
    working_dir: str | None = Field(
        default=None,
        validation_alias=AliasChoices("workingDir", "working_dir"),
    )
    auto_restart: bool = False
    port: int | None = None


class OnEditsFinished(BaseModel):
    """Optional automation when the agent calls ``edits_finished``."""

    run_tests: bool = True
    run_builds: bool = False


# Config file lives at ``<workspace_root>/.squire/config.yml`` (or ``config.yaml``).
SQUIRE_CONFIG_SUBDIR = ".squire"


def resolve_squire_config_path_in_workspace(workspace_root: Path) -> Path | None:
    """Return the path to a Squire config file inside *workspace_root* only.

    Parent directories are not searched. This is the single resolver used for MCP
    sandboxing: config must live under the IDE workspace root, not above it.

    Precedence: ``.squire/config.yaml`` then ``.squire/config.yml``.
    """
    root = workspace_root.resolve()
    dot = root / SQUIRE_CONFIG_SUBDIR
    for name in ("config.yaml", "config.yml"):
        candidate = dot / name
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
        """Workspace directory if a config file exists under *start_dir*, else *None*."""
        p = cls.find_config_file(start_dir)
        if p is None:
            return None
        # Config path is workspace_root/.squire/config.{yaml,yml}
        return p.parent.parent.resolve()

    @classmethod
    def find_and_load(cls, start_dir: Path | None = None) -> "SquireConfig":
        """Load config from ``.squire/config.yaml`` or ``config.yml`` in the workspace only."""
        path = cls.find_config_file(start_dir)
        if path is not None:
            return cls.load_from_file(path)
        return cls()

    @classmethod
    def find_and_load_in_workspace(cls, workspace_root: Path) -> "SquireConfig":
        """Same as :meth:`find_and_load` with an explicit workspace root (MCP / IDE folder)."""
        return cls.find_and_load(start_dir=workspace_root)


def workspace_slug_from_path(workspace_root: Path) -> str:
    """Derive a default ``workspace_slug`` from the last path segment (non-empty)."""
    name = workspace_root.resolve().name
    return name if name else "workspace"


def write_new_squire_config_yml(workspace_root: Path, workspace_slug: str | None = None) -> Path:
    """Write ``.squire/config.yml`` with default empty sections and return the file path.

    Creates ``.squire`` when needed. Does not overwrite an existing config file; callers must check first.
    """
    root = workspace_root.resolve()
    slug = workspace_slug if workspace_slug is not None else workspace_slug_from_path(root)
    cfg = SquireConfig(workspace_slug=slug)
    dot = root / SQUIRE_CONFIG_SUBDIR
    dot.mkdir(parents=True, exist_ok=True)
    path = dot / "config.yml"
    path.write_text(
        yaml.dump(
            cfg.model_dump(mode="python", exclude_none=True),
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return path


def initialize_squire_config_yml(workspace_root: Path | None = None) -> str:
    """Create an empty ``.squire/config.yml`` in *workspace_root* when no config file is there.

    Looks only at the given directory (not parent folders). If ``workspace_root`` is
    omitted, uses the current working directory (resolved).

    Return messages intentionally omit filesystem paths so callers (for example
    ``activate_workspace``) do not expose host directory layout.

    Returns:
        A short human-readable status message.
    """
    root = (workspace_root or Path.cwd()).resolve()
    existing = resolve_squire_config_path_in_workspace(root)
    if existing is not None:
        if existing.name == "config.yml":
            return "Squire config.yml already exists in the workspace."
        return "Squire config.yaml already exists; not creating config.yml."
    dot = root / SQUIRE_CONFIG_SUBDIR
    dot.mkdir(parents=True, exist_ok=True)
    yml = dot / "config.yml"
    yml.write_text("", encoding="utf-8")
    return "Created empty Squire config.yml in the workspace."
