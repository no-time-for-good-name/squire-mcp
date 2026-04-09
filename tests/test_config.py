"""Tests for configuration loading."""

from pathlib import Path

from squire_mcp.config import SquireConfig


class TestLoadFromFile:
    """Tests for SquireConfig.load_from_file."""

    def test_load_valid_config(self, temp_config_file: Path) -> None:
        config = SquireConfig.load_from_file(temp_config_file)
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


class TestFindAndLoad:
    """Tests for SquireConfig.find_and_load."""

    def test_finds_config_in_start_dir(self, temp_config_file: Path) -> None:
        config = SquireConfig.find_and_load(start_dir=temp_config_file.parent)
        assert len(config.builds) == 1
        assert config.builds[0].name == "test_build"

    def test_returns_empty_when_not_found(self, tmp_path: Path) -> None:
        config = SquireConfig.find_and_load(start_dir=tmp_path / "nonexistent")
        assert config.builds == []
        assert config.tests == []

    def test_walks_up_directories(self, tmp_path: Path) -> None:
        config_path = tmp_path / "squire_config.yaml"
        config_path.write_text("builds: []\n")
        nested = tmp_path / "a" / "b" / "c"
        nested.mkdir(parents=True)
        config = SquireConfig.find_and_load(start_dir=nested)
        assert config.builds == []

    def test_finds_squire_config_yml(self, tmp_path: Path) -> None:
        (tmp_path / "squire_config.yml").write_text("builds: []\n")
        config = SquireConfig.find_and_load(start_dir=tmp_path)
        assert config.builds == []


class TestConfigModels:
    """Tests for individual config models."""

    def test_build_command_defaults(self) -> None:
        from squire_mcp.config import BuildCommand

        bc = BuildCommand(name="test", command=["echo"])
        assert bc.working_dir == "."
        assert bc.timeout_seconds == 300
        assert bc.watch_pattern is None

    def test_test_command_defaults(self) -> None:
        from squire_mcp.config import TestCommand

        tc = TestCommand(name="test", command=["pytest"])
        assert tc.framework == "pytest"
        assert tc.timeout_seconds == 180

    def test_health_check_defaults(self) -> None:
        from squire_mcp.config import HealthCheck

        hc = HealthCheck(name="test")
        assert hc.type == "custom"
        assert hc.process_name is None
        assert hc.command is None
