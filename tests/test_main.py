"""Tests for the FastMCP application setup."""

import asyncio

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
