"""Squire MCP server entry point."""

import asyncio
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import yaml
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.routing import Mount

from squire_mcp.config import SquireConfig
from squire_mcp.core import BuildMonitor, HealthChecker, ProcessManager, TestRunner
from squire_mcp.dashboard import create_dashboard_app
from squire_mcp.server_status import ServerStatus, StatusManager

DASHBOARD_HOST = "127.0.0.1"
DASHBOARD_PORT = 8199


async def log_registered_mcp_surface_async(app: FastMCP) -> None:
    """Write tool and resource inventory to stderr (visible in MCP client logs)."""

    if os.environ.get("SQUIRE_MCP_LOG_BOOTSTRAP", "1").lower() in (
        "0",
        "false",
        "no",
    ):
        return

    tools = await app.list_tools()
    tool_names = sorted(t.name for t in tools)
    templates = await app.list_resource_templates()
    resources = await app.list_resources()
    resource_labels = sorted(t.uriTemplate for t in templates) + sorted(
        str(r.uri) for r in resources
    )

    print(
        f"[squire-mcp] Registered MCP tools ({len(tool_names)}): "
        + ", ".join(tool_names),
        file=sys.stderr,
        flush=True,
    )
    print(
        "[squire-mcp] Resources / templates: " + ", ".join(resource_labels),
        file=sys.stderr,
        flush=True,
    )


def create_app(config: SquireConfig | None = None) -> FastMCP:
    """Build and return a configured FastMCP application."""

    if config is None:
        config = SquireConfig.find_and_load()

    status_manager = StatusManager()
    build_monitor = BuildMonitor(config.builds, status=status_manager)
    test_runner = TestRunner(config.tests, status=status_manager)
    health_checker = HealthChecker(config.health_checks)
    _process_manager = ProcessManager(config.managed_processes)

    @asynccontextmanager
    async def lifespan(_app: FastMCP) -> AsyncIterator[None]:
        """Manage startup and shutdown of background resources."""
        yield
        await build_monitor.cleanup()
        await test_runner.cleanup()

    app = FastMCP(
        name="squire",
        instructions=(
            "Squire provides real-time build status, test results, "
            "and dev environment health for AI coding agents."
        ),
        lifespan=lifespan,
    )

    # --- Status / coordination tools ---

    @app.tool()
    async def edits_start() -> str:
        """Signal that code edits are about to begin.

        Sets server status to WAITING_EDITS_FINISHED, stops all running
        builds and tests, and prevents new ones from starting until
        edits_finished is called.
        """
        status_manager.set_status(ServerStatus.WAITING_EDITS_FINISHED)
        await build_monitor.cancel_all()
        await test_runner.cancel_all()
        return "Status set to waiting_edits_finished. All builds and tests stopped."

    @app.tool()
    async def edits_finished() -> str:
        """Signal that code edits are complete.

        Sets server status to BUSY and starts builds and tests execution.
        Server will transition to READY once all work completes.
        """
        status_manager.set_status(ServerStatus.BUSY)
        return "Status set to busy. Builds and tests execution started."

    @app.tool()
    async def workspace_status() -> dict[str, object]:
        """Get a structured snapshot of the current workspace state.

        Returns:
            A dict with server_status (ready/busy/waiting_edits_finished),
            last_build (output, exit_code, timestamp), and
            last_tests (output, passed, failed, timestamp).
        """
        return status_manager.workspace_status()

    # --- Build tools ---

    @app.tool()
    async def trigger_build(
        build_name: str, args: list[str] | None = None
    ) -> str:
        """Trigger a build by name and return the build ID.

        Args:
            build_name: Name of the build as configured in squire_config.yaml
            args: Optional additional arguments to pass to the build command

        Returns:
            Build ID for tracking status
        """
        return await build_monitor.trigger_build(build_name, args)

    @app.tool()
    async def get_build_status(build_id: str) -> dict[str, object]:
        """Get the status of a specific build.

        Args:
            build_id: Build ID returned from trigger_build

        Returns:
            BuildStatus with state, start_time, end_time, exit_code, output, errors
        """
        return await build_monitor.get_build_status(build_id)

    @app.tool()
    async def get_latest_builds(limit: int = 10) -> list[dict[str, object]]:
        """Get the most recent builds across all configured build commands.

        Args:
            limit: Maximum number of builds to return (default 10)

        Returns:
            List of BuildStatus objects, most recent first
        """
        return await build_monitor.get_latest_builds(limit)

    @app.tool()
    async def cancel_build(build_id: str) -> bool:
        """Cancel a running build by ID.

        Args:
            build_id: Build ID to cancel

        Returns:
            True if cancellation succeeded
        """
        return await build_monitor.cancel_build(build_id)

    @app.tool()
    async def list_builds() -> list[str]:
        """List all configured build names."""
        return list(build_monitor._builds.keys())

    # --- Test tools ---

    @app.tool()
    async def run_tests(
        test_name: str,
        args: list[str] | None = None,
        background: bool = False,
    ) -> str | dict[str, object]:
        """Run tests and return results or a run ID for background execution.

        Args:
            test_name: Name of the test suite as configured in squire_config.yaml
            args: Optional additional arguments to pass to the test command
            background: If True, run in background and return a run ID immediately

        Returns:
            TestResults if background=False, otherwise TestRunId
        """
        return await test_runner.run_tests(test_name, args, background)

    @app.tool()
    async def get_test_results(run_id: str) -> dict[str, object]:
        """Get results for a specific test run.

        Args:
            run_id: Test run ID returned from run_tests with background=True

        Returns:
            TestResults with status, passed, failed, skipped, errors, output, duration
        """
        return await test_runner.get_test_results(run_id)

    @app.tool()
    async def get_latest_test_results(
        limit: int = 10,
    ) -> list[dict[str, object]]:
        """Get the most recent test run results across all configured test suites.

        Args:
            limit: Maximum number of results to return (default 10)

        Returns:
            List of TestResults objects, most recent first
        """
        return await test_runner.get_latest_test_results(limit)

    @app.tool()
    async def list_test_suites() -> list[str]:
        """List all configured test suite names."""
        return list(test_runner._tests.keys())

    # --- Health tools ---

    @app.tool()
    async def check_health(check_name: str) -> dict[str, object]:
        """Run a specific health check.

        Args:
            check_name: Name of the health check as configured in squire_config.yaml

        Returns:
            HealthStatus with healthy, message, details, timestamp
        """
        return await health_checker.check_health(check_name)

    @app.tool()
    async def get_system_health() -> dict[str, object]:
        """Get overall system health including CPU, memory, disk usage.

        Returns:
            SystemHealth with cpu_percent, memory_percent, disk_usage, checks
        """
        return await health_checker.get_system_health()

    @app.tool()
    async def list_health_checks() -> list[str]:
        """List all configured health check names."""
        return await health_checker.list_health_checks()

    # --- Resources ---

    @app.resource("build://{build_name}")
    async def build_resource(build_name: str) -> str:
        """Get information about a configured build."""
        return f"Build: {build_name} (not yet implemented)"

    @app.resource("tests://{test_name}")
    async def test_resource(test_name: str) -> str:
        """Get information about a configured test suite."""
        return f"Test suite: {test_name} (not yet implemented)"

    @app.resource("health://system")
    async def health_system_resource() -> str:
        """Get system health summary."""
        return "System health check (not yet implemented)"

    @app.resource("config://current")
    async def config_resource() -> str:
        """Get the current Squire configuration."""
        return yaml.dump(config.model_dump(), default_flow_style=False)

    # Store refs for the combined app builder
    app._squire_status_manager = status_manager  # type: ignore[attr-defined]
    app._squire_config = config  # type: ignore[attr-defined]

    return app


def _starlette_dashboard_for_mcp(mcp_app: FastMCP) -> Starlette:
    """HTTP-only Starlette app; shares state with the given FastMCP instance."""
    status: StatusManager = mcp_app._squire_status_manager  # type: ignore[attr-defined]
    cfg: SquireConfig = mcp_app._squire_config  # type: ignore[attr-defined]

    dashboard = create_dashboard_app(
        status,
        num_builds=len(cfg.builds),
        num_test_suites=len(cfg.tests),
        num_health_checks=len(cfg.health_checks),
    )
    return Starlette(routes=[Mount("/dashboard", app=dashboard)])


def create_dashboard_http_app(config: SquireConfig | None = None) -> Starlette:
    """Starlette ASGI app for the HTTP dashboard only (not an MCP transport)."""
    return _starlette_dashboard_for_mcp(create_app(config))


async def run_stdio_with_dashboard() -> None:
    """Run MCP on stdio and serve the dashboard over HTTP in the same process."""
    import uvicorn

    mcp_app = create_app()
    await log_registered_mcp_surface_async(mcp_app)

    http_app = _starlette_dashboard_for_mcp(mcp_app)

    uvicorn_config = uvicorn.Config(
        http_app,
        host=DASHBOARD_HOST,
        port=DASHBOARD_PORT,
        log_level="warning",
    )
    server = uvicorn.Server(uvicorn_config)
    await asyncio.gather(
        server.serve(),
        mcp_app.run_stdio_async(),
    )


def main() -> None:
    """Entry point for the ``squire-mcp`` console script (stdio MCP + HTTP dashboard)."""
    asyncio.run(run_stdio_with_dashboard())


if __name__ == "__main__":
    main()
