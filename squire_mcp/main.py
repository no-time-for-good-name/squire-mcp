"""Squire MCP server entry point."""

import asyncio
import os
import sys
from pathlib import Path
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager, suppress
from typing import Any

import yaml
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette
from starlette.routing import Mount

from squire_mcp.config import (
    SQUIRE_CONFIG_SUBDIR,
    SquireConfig,
    resolve_squire_config_path_in_workspace,
    write_new_squire_config_yml,
    workspace_slug_from_path,
)
from squire_mcp.core import BuildMonitor, HealthChecker, ProcessManager, TestRunner
from squire_mcp.daemon_client import DaemonHttpClient
from squire_mcp.daemon_lifecycle import ensure_daemon_running, resolve_daemon_endpoint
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
        f"[squire-mcp] Registered MCP tools ({len(tool_names)}): " + ", ".join(tool_names),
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

    # IDE workspace: initial load from process cwd; use ``activate_workspace`` to switch.
    ide_workspace_root = Path.cwd().resolve()

    if config is None:
        config = SquireConfig.find_and_load_in_workspace(ide_workspace_root)

    use_daemon = os.environ.get("SQUIRE_DISABLE_DAEMON", "").lower() not in (
        "1",
        "true",
        "yes",
    )
    active_workspace_root = SquireConfig.find_workspace_root(ide_workspace_root)
    commands_workspace_root = (
        active_workspace_root if active_workspace_root is not None else ide_workspace_root
    )
    config_summary: dict[str, int] = {
        "builds": len(config.builds),
        "test_suites": len(config.tests),
        "health_checks": len(config.health_checks),
    }
    daemon_sink: dict[str, Any] = {"client": None, "slug": None}

    def _daemon_on_change(snapshot: dict[str, object]) -> None:
        client = daemon_sink.get("client")
        slug = daemon_sink.get("slug")
        if client is None or not slug:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        payload = dict(snapshot)
        payload["config_summary"] = dict(config_summary)
        loop.create_task(client.post_snapshot(str(slug), payload))

    publish_to_daemon = bool(
        use_daemon and config.workspace_slug and active_workspace_root is not None
    )
    if use_daemon and not publish_to_daemon:
        print(
            "[squire-mcp] Daemon enabled: call `activate_workspace` with your project folder, "
            "or set `workspace_slug` and keep `.squire/config.yml` (or `config.yaml`) next to "
            "the process cwd at startup to register on the dashboard.",
            file=sys.stderr,
            flush=True,
        )

    status_manager = StatusManager(on_change=_daemon_on_change)
    build_monitor = BuildMonitor(
        config.builds, commands_workspace_root, status=status_manager
    )
    test_runner = TestRunner(config.tests, commands_workspace_root, status=status_manager)
    health_checker = HealthChecker(config.health_checks, commands_workspace_root)
    process_manager = ProcessManager(config.managed_processes, commands_workspace_root)

    # Fire-and-forget tasks must be cancelled before MCP lifespan tears down,
    # or the event loop can log pending async_generator_athrow / orphan tasks.
    background_tasks: set[asyncio.Task[None]] = set()

    def _spawn_background(
        coro: Coroutine[Any, Any, None], *, name: str | None = None
    ) -> None:
        task = asyncio.create_task(coro, name=name or "squire-background")
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)

    @asynccontextmanager
    async def lifespan(_app: FastMCP) -> AsyncIterator[None]:
        """Manage startup and shutdown of background resources."""
        await process_manager.start_all()

        daemon_client: DaemonHttpClient | None = None
        daemon_session_id: str | None = None
        ping_task: asyncio.Task[None] | None = None

        if use_daemon:
            await ensure_daemon_running()
            base_url, _, _ = resolve_daemon_endpoint()
            daemon_client = DaemonHttpClient(base_url)
            daemon_session_id = await daemon_client.create_session()
            if daemon_session_id is None:
                print(
                    "[squire-mcp] Warning: could not open a daemon session; "
                    "dashboard session tracking may be inaccurate.",
                    file=sys.stderr,
                    flush=True,
                )
            else:

                async def _ping_loop() -> None:
                    assert daemon_client is not None
                    assert daemon_session_id is not None
                    while True:
                        await asyncio.sleep(10.0)
                        await daemon_client.ping_session(daemon_session_id)

                ping_task = asyncio.create_task(_ping_loop(), name="squire-daemon-ping")

            if publish_to_daemon and daemon_client is not None:
                assert active_workspace_root is not None
                assert config.workspace_slug is not None
                registered = await daemon_client.register_workspace(
                    config.workspace_slug,
                    str(active_workspace_root),
                    {
                        "builds": config_summary["builds"],
                        "test_suites": config_summary["test_suites"],
                        "health_checks": config_summary["health_checks"],
                    },
                )
                if registered:
                    daemon_sink["client"] = daemon_client
                    daemon_sink["slug"] = config.workspace_slug
                    init_snap = dict(status_manager.workspace_status())
                    init_snap["config_summary"] = dict(config_summary)
                    await daemon_client.post_snapshot(config.workspace_slug, init_snap)
                else:
                    print(
                        "[squire-mcp] Warning: daemon rejected workspace registration.",
                        file=sys.stderr,
                        flush=True,
                    )

        try:
            yield
        finally:
            if ping_task is not None:
                ping_task.cancel()
                with suppress(asyncio.CancelledError):
                    await ping_task
            if daemon_client is not None:
                if daemon_session_id is not None:
                    await daemon_client.delete_session(daemon_session_id)
                await daemon_client.aclose()
            daemon_sink["client"] = None
            daemon_sink["slug"] = None

            for t in list(background_tasks):
                if not t.done():
                    t.cancel()
            if background_tasks:
                await asyncio.gather(*background_tasks, return_exceptions=True)
            await build_monitor.cleanup()
            await test_runner.cleanup()
            await process_manager.stop_all()

    app = FastMCP(
        name="squire",
        instructions=(
            "Squire provides real-time build status, test results, "
            "and dev environment health for AI coding agents. "
            "Call activate_workspace with the project root path to load or create "
            ".squire/config.yml and apply configuration for this session."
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

        Sets status to READY (clears the edits lock). If ``on_edits_finished``
        runs builds or tests, status becomes BUSY only when that work actually
        starts (via the shared work counter), then READY again when idle.
        """
        off = config.on_edits_finished
        status_manager.set_status(ServerStatus.READY)
        if not off.run_tests and not off.run_builds:
            return "Edits finished; no automation configured (status: ready)."

        async def _edits_finished_batch() -> None:
            try:
                if off.run_builds:
                    for bname in list(build_monitor._builds.keys()):
                        bid = await build_monitor.trigger_build(bname)
                        await build_monitor.wait_for_build(bid)
                if off.run_tests:
                    for tname in list(test_runner._tests.keys()):
                        await test_runner.run_tests(tname, background=False)
            finally:
                status_manager.reconcile_busy_state()

        _spawn_background(
            _edits_finished_batch(),
            name="squire-edits-finished-batch",
        )
        return (
            "Edits finished (status: ready). Configured builds/tests will run "
            "in the background; status becomes busy while they execute."
        )

    @app.tool()
    async def workspace_status() -> dict[str, object]:
        """Get a structured snapshot of the current workspace state.

        Returns:
            A dict with server_status (ready/busy/waiting_edits_finished),
            last_build (output, exit_code, timestamp), and
            last_tests (output, passed, failed, timestamp).
        """
        return status_manager.workspace_status()

    @app.tool()
    async def activate_workspace(workspace_path: str) -> dict[str, object]:
        """Point Squire at a workspace folder: load config or create ``.squire/config.yml``.

        If neither ``.squire/config.yaml`` nor ``.squire/config.yml`` exists under the given
        directory, creates ``.squire/config.yml`` with ``workspace_slug`` set to the folder
        name and empty ``builds``, ``tests``, ``health_checks``, and ``managed_processes``
        sections (plus default ``on_edits_finished``).

        If a config file already exists, it is loaded and applied to this MCP process
        (builds, tests, health checks, managed processes, daemon registration, and
        ``config://current``). Running builds and tests are cancelled; managed processes
        are restarted to match the new config.

        Args:
            workspace_path: Absolute or relative path to the workspace root directory.

        Returns:
            A structured result with ``ok``, ``created_new_config_file``, counts, and
            ``workspace_slug`` (or ``error`` / ``message`` on failure).
        """
        nonlocal config, ide_workspace_root, active_workspace_root
        nonlocal build_monitor, test_runner, health_checker, process_manager
        nonlocal commands_workspace_root

        root_path = Path(workspace_path).expanduser()
        if not root_path.is_absolute():
            root_path = Path.cwd() / root_path
        root_path = root_path.resolve()
        if not root_path.is_dir():
            return {
                "ok": False,
                "error": "path_is_not_a_directory",
                "message": "workspace_path must be an existing directory.",
            }

        existing_cfg = resolve_squire_config_path_in_workspace(root_path)
        created = False
        if existing_cfg is None:
            slug = workspace_slug_from_path(root_path)
            new_cfg_path = write_new_squire_config_yml(root_path, workspace_slug=slug)
            created = True
            new_config = SquireConfig.load_from_file(new_cfg_path)
        else:
            new_config = SquireConfig.load_from_file(existing_cfg)

        await build_monitor.cleanup()
        await test_runner.cleanup()
        await process_manager.stop_all()

        ide_workspace_root = root_path
        active_workspace_root = SquireConfig.find_workspace_root(root_path)
        commands_workspace_root = (
            active_workspace_root if active_workspace_root is not None else ide_workspace_root
        )
        config = new_config
        config_summary.clear()
        config_summary.update(
            {
                "builds": len(config.builds),
                "test_suites": len(config.tests),
                "health_checks": len(config.health_checks),
            }
        )

        build_monitor = BuildMonitor(
            config.builds, commands_workspace_root, status=status_manager
        )
        test_runner = TestRunner(config.tests, commands_workspace_root, status=status_manager)
        health_checker = HealthChecker(config.health_checks, commands_workspace_root)
        process_manager = ProcessManager(config.managed_processes, commands_workspace_root)
        await process_manager.start_all()

        app._squire_config = config  # type: ignore[attr-defined]

        client = daemon_sink.get("client")
        daemon_sink["slug"] = None
        if (
            use_daemon
            and client is not None
            and config.workspace_slug
            and active_workspace_root is not None
        ):
            registered = await client.register_workspace(
                config.workspace_slug,
                str(active_workspace_root),
                {
                    "builds": config_summary["builds"],
                    "test_suites": config_summary["test_suites"],
                    "health_checks": config_summary["health_checks"],
                },
            )
            if registered:
                daemon_sink["slug"] = config.workspace_slug
                init_snap = dict(status_manager.workspace_status())
                init_snap["config_summary"] = dict(config_summary)
                await client.post_snapshot(config.workspace_slug, init_snap)

        if created:
            cfg_name = f"{SQUIRE_CONFIG_SUBDIR}/config.yml"
        else:
            try:
                cfg_name = existing_cfg.resolve().relative_to(root_path).as_posix()
            except ValueError:
                cfg_name = existing_cfg.name
        return {
            "ok": True,
            "created_new_config_file": created,
            "config_filename": cfg_name,
            "workspace_slug": config.workspace_slug,
            "builds": len(config.builds),
            "test_suites": len(config.tests),
            "health_checks": len(config.health_checks),
            "managed_processes": len(config.managed_processes),
        }

    # --- Build tools ---

    @app.tool()
    async def trigger_build(build_name: str, args: list[str] | None = None) -> str:
        """Trigger a build by name and return the build ID.

        Args:
            build_name: Name of the build as configured in ``.squire/config.yml``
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
            test_name: Name of the test suite as configured in ``.squire/config.yml``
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
            check_name: Name of the health check as configured in ``.squire/config.yml``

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
        if build_name not in build_monitor._builds:
            return str(
                yaml.dump(
                    {"error": f"Unknown build: {build_name}"},
                    default_flow_style=False,
                )
            )
        spec = build_monitor._builds[build_name]
        last = build_monitor.last_status_for_name(build_name)
        return str(
            yaml.dump(
                {"config": spec.model_dump(), "last_run": last},
                default_flow_style=False,
            )
        )

    @app.resource("tests://{test_name}")
    async def test_resource(test_name: str) -> str:
        """Get information about a configured test suite."""
        if test_name not in test_runner._tests:
            return str(
                yaml.dump(
                    {"error": f"Unknown test suite: {test_name}"},
                    default_flow_style=False,
                )
            )
        spec = test_runner._tests[test_name]
        last = test_runner.last_result_for_name(test_name)
        return str(
            yaml.dump(
                {"config": spec.model_dump(), "last_run": last},
                default_flow_style=False,
            )
        )

    @app.resource("health://system")
    async def health_system_resource() -> str:
        """Get system health summary."""
        data = await health_checker.get_system_health()
        return str(yaml.dump(data, default_flow_style=False))

    @app.resource("config://current")
    async def config_resource() -> str:
        """Get the current Squire configuration."""
        return str(yaml.dump(config.model_dump(), default_flow_style=False))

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


async def run_stdio_mcp() -> None:
    """Run MCP on stdio; shared daemon serves the multi-workspace dashboard."""
    mcp_app = create_app()
    await log_registered_mcp_surface_async(mcp_app)
    await mcp_app.run_stdio_async()


def main() -> None:
    """Entry point for the ``squire-mcp`` console script (stdio MCP)."""
    asyncio.run(run_stdio_mcp())


if __name__ == "__main__":
    main()
