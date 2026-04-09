"""Tests for the FastMCP application setup."""

import asyncio
from pathlib import Path

from squire_mcp.config import SquireConfig
from squire_mcp.main import _ACTIVATE_PROJECT_GUIDE, create_app, create_dashboard_http_app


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
            "initialize_project",
            "activate_project",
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

    def test_activate_project_guide_mentions_core_tools(self) -> None:
        assert "edits_start" in _ACTIVATE_PROJECT_GUIDE
        assert "initialize_project" in _ACTIVATE_PROJECT_GUIDE
        assert "workspace_status" in _ACTIVATE_PROJECT_GUIDE

    def test_initialize_project_uses_startup_cwd_not_call_time_cwd(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        """initialize_project writes under the cwd at create_app(), not cwd when invoked."""

        nested = tmp_path / "nested"
        nested.mkdir()
        monkeypatch.chdir(tmp_path)
        app = create_app(SquireConfig())
        monkeypatch.chdir(nested)

        async def _call():
            return await app.call_tool("initialize_project", {})

        raw = asyncio.run(_call())
        blocks, _meta = raw
        text = blocks[0].text if blocks else ""
        yml_at_root = tmp_path / "squire_config.yml"
        yml_in_nested = nested / "squire_config.yml"
        assert yml_at_root.is_file(), text
        assert not yml_in_nested.exists()
        assert "workspace directory" in text
        assert str(tmp_path) not in text
        assert str(nested) not in text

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
