"""Tests for the FastMCP application setup."""

import asyncio
from pathlib import Path

import yaml

from squire_mcp.config import SquireConfig
from squire_mcp.main import create_app, create_dashboard_http_app


class TestCreateApp:
    """Tests for create_app."""

    def test_creates_app_with_empty_config(self) -> None:
        app = create_app(SquireConfig())
        assert app is not None
        assert app.name == "squire"

    def test_tools_are_registered(self) -> None:
        app = create_app(SquireConfig())
        tools = asyncio.run(app.list_tools())
        tool_names = [t.name for t in tools]
        expected = [
            # Status / coordination
            "edits_start",
            "edits_finished",
            "workspace_status",
            "activate_workspace",
            # Build
            "trigger_build",
            "get_build_status",
            "get_latest_builds",
            "cancel_build",
            "list_builds",
            # Test
            "run_tests",
            "get_test_results",
            "get_latest_test_results",
            "list_test_suites",
            # Health
            "check_health",
            "get_system_health",
            "list_health_checks",
        ]
        for name in expected:
            assert name in tool_names, f"Missing tool: {name}"

    def test_activate_workspace_creates_config_with_slug(self, tmp_path: Path) -> None:
        ws = tmp_path / "my_project"
        ws.mkdir()

        app = create_app(SquireConfig())

        async def _call():
            return await app.call_tool("activate_workspace", {"workspace_path": str(ws)})

        _blocks, meta = asyncio.run(_call())
        assert meta["ok"] is True
        assert meta["created_new_config_file"] is True
        assert meta["workspace_slug"] == "my_project"
        assert meta["config_filename"] == ".squire/config.yml"
        yml = ws / ".squire" / "config.yml"
        assert yml.is_file()
        data = yaml.safe_load(yml.read_text(encoding="utf-8"))
        assert data["workspace_slug"] == "my_project"
        assert data["builds"] == []
        assert data["tests"] == []

    def test_activate_workspace_loads_existing_and_updates_process(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        ws_a = tmp_path / "a"
        ws_a.mkdir()
        dot_a = ws_a / ".squire"
        dot_a.mkdir()
        (dot_a / "config.yml").write_text(
            "workspace_slug: alpha\nbuilds:\n  - name: b1\n    command: [echo, a]\n"
            "tests: []\nhealth_checks: []\nmanaged_processes: []\n",
            encoding="utf-8",
        )
        ws_b = tmp_path / "b"
        ws_b.mkdir()
        dot_b = ws_b / ".squire"
        dot_b.mkdir()
        (dot_b / "config.yml").write_text(
            "workspace_slug: beta\nbuilds:\n  - name: b2\n    command: [echo, b]\n"
            "tests: []\nhealth_checks: []\nmanaged_processes: []\n",
            encoding="utf-8",
        )

        monkeypatch.chdir(tmp_path)
        app = create_app(SquireConfig())

        async def act(p: Path):
            return await app.call_tool("activate_workspace", {"workspace_path": str(p)})

        _, m1 = asyncio.run(act(ws_a))
        assert m1["ok"] is True
        assert m1["created_new_config_file"] is False
        assert m1["workspace_slug"] == "alpha"
        tools1 = asyncio.run(app.list_tools())
        # list_builds goes through closure — exercise it
        async def lb():
            return await app.call_tool("list_builds", {})

        _b, builds_meta = asyncio.run(lb())
        assert "b1" in builds_meta["result"]

        _, m2 = asyncio.run(act(ws_b))
        assert m2["workspace_slug"] == "beta"

        async def lb2():
            return await app.call_tool("list_builds", {})

        _b2, builds_meta2 = asyncio.run(lb2())
        assert "b2" in builds_meta2["result"]
        assert app._squire_config.workspace_slug == "beta"  # type: ignore[attr-defined]

    def test_activate_workspace_rejects_non_directory(self, tmp_path: Path) -> None:
        f = tmp_path / "not_a_dir"
        f.write_text("x", encoding="utf-8")
        app = create_app(SquireConfig())

        async def _call():
            return await app.call_tool("activate_workspace", {"workspace_path": str(f)})

        _blocks, meta = asyncio.run(_call())
        assert meta["ok"] is False
        assert meta["error"] == "path_is_not_a_directory"

    def test_resources_are_registered(self) -> None:
        app = create_app(SquireConfig())
        templates = asyncio.run(app.list_resource_templates())
        template_uris = [t.uriTemplate for t in templates]
        resources = asyncio.run(app.list_resources())
        resource_uris = [str(r.uri) for r in resources]

        all_uris = template_uris + resource_uris
        assert any("build" in u for u in all_uris), f"No build resource in: {all_uris}"
        assert any("tests" in u for u in all_uris), f"No tests resource in: {all_uris}"
        assert any("health" in u for u in all_uris), f"No health resource in: {all_uris}"
        assert any("config" in u for u in all_uris), f"No config resource in: {all_uris}"


class TestCombinedApp:
    """Tests for the combined ASGI app (MCP + dashboard)."""

    def test_combined_app_creates_starlette(self) -> None:
        from starlette.applications import Starlette

        combined = create_dashboard_http_app(SquireConfig())
        assert isinstance(combined, Starlette)

    def test_combined_app_has_routes(self) -> None:
        combined = create_dashboard_http_app(SquireConfig())
        route_paths = [r.path for r in combined.routes if hasattr(r, "path")]
        assert "/dashboard" in route_paths
