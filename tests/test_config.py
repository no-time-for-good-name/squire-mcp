"""Tests for configuration loading."""

from pathlib import Path

from squire_mcp.config import (
    SquireConfig,
    initialize_squire_config_yml,
    resolve_squire_config_path_in_workspace,
    workspace_slug_from_path,
    write_new_squire_config_yml,
)


class TestLoadFromFile:
    """Tests for SquireConfig.load_from_file."""

    def test_load_valid_config(self, temp_workspace_with_squire_config: Path) -> None:
        cfg_path = temp_workspace_with_squire_config / ".squire" / "config.yaml"
        config = SquireConfig.load_from_file(cfg_path)
        assert len(config.builds) == 1
        assert config.builds[0].name == "test_build"
        assert config.builds[0].command == ["echo", "hello"]
        assert len(config.tests) == 1
        assert config.tests[0].name == "unit"

    def test_load_empty_file(self, tmp_path: Path) -> None:
        config_path = tmp_path / "squire_config.yaml"
        config_path.write_text("")
        config = SquireConfig.load_from_file(config_path)
        assert config.builds == []
        assert config.tests == []

    def test_load_defaults(self, tmp_path: Path) -> None:
        config_path = tmp_path / "squire_config.yaml"
        config_path.write_text("builds: []\n")
        config = SquireConfig.load_from_file(config_path)
        assert config.tests == []
        assert config.health_checks == []
        assert config.managed_processes == []
        assert config.on_edits_finished.run_tests is True
        assert config.on_edits_finished.run_builds is False


class TestFindAndLoad:
    """Tests for SquireConfig.find_and_load."""

    def test_finds_config_in_start_dir(self, temp_workspace_with_squire_config: Path) -> None:
        config = SquireConfig.find_and_load(start_dir=temp_workspace_with_squire_config)
        assert len(config.builds) == 1
        assert config.builds[0].name == "test_build"

    def test_returns_empty_when_not_found(self, tmp_path: Path) -> None:
        config = SquireConfig.find_and_load(start_dir=tmp_path / "nonexistent")
        assert config.builds == []
        assert config.tests == []

    def test_does_not_load_config_from_parent_directories(self, tmp_path: Path) -> None:
        dot = tmp_path / ".squire"
        dot.mkdir()
        (dot / "config.yaml").write_text("builds: []\n")
        nested = tmp_path / "a" / "b" / "c"
        nested.mkdir(parents=True)
        config = SquireConfig.find_and_load(start_dir=nested)
        assert config.builds == []

    def test_finds_dot_squire_config_yml(self, tmp_path: Path) -> None:
        dot = tmp_path / ".squire"
        dot.mkdir()
        (dot / "config.yml").write_text("builds: []\n")
        config = SquireConfig.find_and_load(start_dir=tmp_path)
        assert config.builds == []

    def test_find_config_file_and_workspace_root(self, tmp_path: Path) -> None:
        dot = tmp_path / ".squire"
        dot.mkdir()
        cfg = dot / "config.yml"
        cfg.write_text("workspace_slug: a\nbuilds: []\n")
        assert SquireConfig.find_config_file(tmp_path) == cfg
        assert SquireConfig.find_workspace_root(tmp_path) == tmp_path.resolve()

    def test_resolve_squire_config_path_in_workspace(self, tmp_path: Path) -> None:
        assert resolve_squire_config_path_in_workspace(tmp_path) is None
        dot = tmp_path / ".squire"
        dot.mkdir()
        (dot / "config.yaml").write_text("builds: []\n", encoding="utf-8")
        assert resolve_squire_config_path_in_workspace(tmp_path) == dot / "config.yaml"

    def test_resolve_prefers_config_yaml_over_config_yml(self, tmp_path: Path) -> None:
        dot = tmp_path / ".squire"
        dot.mkdir()
        (dot / "config.yml").write_text("workspace_slug: from_yml\nbuilds: []\n")
        (dot / "config.yaml").write_text("workspace_slug: from_yaml\nbuilds: []\n")
        p = resolve_squire_config_path_in_workspace(tmp_path)
        assert p == dot / "config.yaml"
        cfg = SquireConfig.find_and_load(start_dir=tmp_path)
        assert cfg.workspace_slug == "from_yaml"


class TestInitializeSquireConfigYml:
    """Tests for initialize_squire_config_yml."""

    def test_creates_empty_yml(self, tmp_path: Path) -> None:
        msg = initialize_squire_config_yml(tmp_path)
        yml = tmp_path / ".squire" / "config.yml"
        assert yml.is_file()
        assert yml.read_text(encoding="utf-8") == ""
        assert "Created empty" in msg
        assert "workspace" in msg

    def test_skips_when_yml_exists(self, tmp_path: Path) -> None:
        dot = tmp_path / ".squire"
        dot.mkdir()
        yml = dot / "config.yml"
        yml.write_text("builds: []\n", encoding="utf-8")
        msg = initialize_squire_config_yml(tmp_path)
        assert "config.yml already exists" in msg
        assert yml.read_text(encoding="utf-8") == "builds: []\n"

    def test_skips_when_yaml_exists(self, tmp_path: Path) -> None:
        dot = tmp_path / ".squire"
        dot.mkdir()
        (dot / "config.yaml").write_text("builds: []\n", encoding="utf-8")
        msg = initialize_squire_config_yml(tmp_path)
        assert "config.yaml already exists" in msg
        assert not (dot / "config.yml").exists()


class TestWriteNewSquireConfigYml:
    """Tests for write_new_squire_config_yml."""

    def test_writes_defaults_with_slug(self, tmp_path: Path) -> None:
        ws = tmp_path / "proj_name"
        ws.mkdir()
        path = write_new_squire_config_yml(ws)
        assert path == ws / ".squire" / "config.yml"
        cfg = SquireConfig.load_from_file(path)
        assert cfg.workspace_slug == "proj_name"
        assert cfg.builds == []
        assert cfg.tests == []
        assert cfg.on_edits_finished.run_tests is True
        assert cfg.on_edits_finished.run_builds is False


class TestWorkspaceSlugFromPath:
    """Tests for workspace_slug_from_path."""

    def test_uses_last_segment(self, tmp_path: Path) -> None:
        d = tmp_path / "segment"
        d.mkdir()
        assert workspace_slug_from_path(d) == "segment"


class TestConfigModels:
    """Tests for individual config models."""

    def test_build_command_defaults(self) -> None:
        from squire_mcp.config import BuildCommand

        bc = BuildCommand(name="test", command=["echo"])
        assert bc.working_dir is None
        assert bc.timeout_seconds == 300
        assert bc.watch_pattern is None

    def test_working_dir_accepts_working_dir_yaml_key(self, tmp_path: Path) -> None:
        p = tmp_path / "squire_config.yaml"
        p.write_text(
            "builds:\n"
            "  - name: b\n"
            "    command: [echo]\n"
            "    working_dir: sub\n"
            "tests: []\n"
        )
        cfg = SquireConfig.load_from_file(p)
        assert cfg.builds[0].working_dir == "sub"

    def test_working_dir_accepts_working_dir_camel_case(self, tmp_path: Path) -> None:
        p = tmp_path / "squire_config.yaml"
        p.write_text(
            "builds:\n"
            "  - name: b\n"
            "    command: [echo]\n"
            "    workingDir: nested/pkg\n"
            "tests: []\n"
            "health_checks:\n"
            "  - name: h\n"
            "    command: [echo, ok]\n"
            "    workingDir: tools\n"
            "managed_processes:\n"
            "  - name: p\n"
            "    command: [sleep, '999']\n"
            "    workingDir: svc\n"
        )
        cfg = SquireConfig.load_from_file(p)
        assert cfg.builds[0].working_dir == "nested/pkg"
        assert cfg.health_checks[0].working_dir == "tools"
        assert cfg.managed_processes[0].working_dir == "svc"

    def test_test_command_defaults(self) -> None:
        from squire_mcp.config import TestCommand

        tc = TestCommand(name="test", command=["pytest"])
        assert tc.working_dir is None
        assert tc.framework == "pytest"
        assert tc.timeout_seconds == 180

    def test_health_check_defaults(self) -> None:
        from squire_mcp.config import HealthCheck

        hc = HealthCheck(name="test")
        assert hc.type == "custom"
        assert hc.process_name is None
        assert hc.command is None
        assert hc.working_dir is None
