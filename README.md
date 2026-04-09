# Squire MCP

Armoring your AI agent with real-time project vitals. While your agent focuses on the quest (coding), Squire handles the dirty work: watching builds, running background tests, and keeping the dev environment alive. It provides the "proprioception" every autonomous agent needs to stay effective and error-free.

**Status:** Early alpha (see `Development Status` in `pyproject.toml`). The MCP server, YAML configuration, HTTP dashboard, async subprocess execution for builds/tests/health, managed processes, and MCP resources are implemented. Optional features such as `watch_pattern` (file watching) are not implemented yet.

## Implementation status

| Area | State |
|------|--------|
| Config discovery (`squire_config.yaml` / `squire_config.yml`, walk up from CWD) | Done |
| MCP tools registered (see below) | Done |
| `workspace_status` | Done (in-memory status + last build/tests) |
| `edits_start` | Done — cancels running builds/tests; sets `waiting_edits_finished` |
| `edits_finished` | Done — clears lock; runs `on_edits_finished` automation (see Configuration) |
| `list_builds`, `list_test_suites`, `list_health_checks` | Done (names from config) |
| `trigger_build`, `get_build_status`, `get_latest_builds`, `cancel_build` | Done |
| `run_tests`, `get_test_results`, `get_latest_test_results` | Done (foreground + background runs) |
| `check_health`, `get_system_health` | Done (`custom` command checks, `process` via psutil name match, system metrics) |
| MCP resource `config://current` | Done (serialized config) |
| MCP resources `build://…`, `tests://…`, `health://system` | Done (YAML summaries) |
| Shared **squire-daemon** (multi-workspace dashboard, default `http://127.0.0.1:8200/dashboard`) | Done — auto-started by `squire-mcp` unless `SQUIRE_DISABLE_DAEMON=1` |
| Legacy single-process dashboard (`create_dashboard_http_app`, for debugging) | Still available |
| `managed_processes` / `ProcessManager` | Done — started on server startup, stopped on shutdown (`edits_start` does not stop them) |

Bootstrapping logs which tools and resources registered to stderr unless `SQUIRE_MCP_LOG_BOOTSTRAP=0`.

## Installation

```bash
# Install with uv (recommended)
uv sync

# Or install with pip
pip install -e ".[dev]"
```

## Configuration

Create `squire_config.yaml` or `squire_config.yml` in your project root (or a parent directory; search walks up a few levels):

```yaml
# Optional: stable id for the daemon UI when using multiple workspaces
workspace_slug: my-app

builds:
  - name: build
    command: ["npm", "run", "build"]

tests:
  - name: unit
    command: ["pytest", "tests/"]

health_checks:
  - name: disk_space
    command: ["df", "-h", "/"]

managed_processes: []

# Optional: after the agent calls edits_finished, run all configured test suites
# (and/or builds). Defaults: run_tests true, run_builds false.
on_edits_finished:
  run_tests: true
  run_builds: false
```

See [`examples/squire_config_full.yaml`](examples/squire_config_full.yaml) for all schema options.

## Usage

The `squire-mcp` command runs the MCP server on **stdio**. It ensures a shared **Squire daemon** is running (or starts it) so you get a multi-workspace dashboard:

- **Dashboard:** `http://127.0.0.1:8200/dashboard` (all workspaces)
- **Workspace detail:** `http://127.0.0.1:8200/dashboard/w/{workspace_slug}`

Set `workspace_slug` in `squire_config.yml` (and keep a discoverable config file under your project cwd) so this MCP process registers and streams status to the daemon. Without a slug, the MCP tools still work; only dashboard registration and live snapshots are skipped.

Environment variables:

| Variable | Purpose |
|----------|---------|
| `SQUIRE_DISABLE_DAEMON` | If `1` / `true`, do not connect to or start the daemon (no auto-spawn). |
| `SQUIRE_DAEMON_URL` | Full base URL (e.g. `http://127.0.0.1:8200`). |
| `SQUIRE_DAEMON_HOST` / `SQUIRE_DAEMON_PORT` | Used when `SQUIRE_DAEMON_URL` is unset (defaults `127.0.0.1` / `8200`). |
| `SQUIRE_DAEMON_TOKEN` | If set, MCP and mutating daemon API calls must send `X-Squire-Token`. |

Run the daemon alone (optional; normally not required):

```bash
squire-daemon
# or
python -m squire_daemon
```

```bash
squire-mcp

# Or via Python module
python -m squire_mcp.main
```

### Claude Desktop Configuration

Add to your Claude Desktop MCP settings:

```json
{
  "mcpServers": {
    "squire": {
      "command": "squire-mcp"
    }
  }
}
```

## MCP tools

| Tool | Description |
|------|-------------|
| `edits_start` | Sets `waiting_edits_finished` and cancels running builds/tests |
| `edits_finished` | Sets `ready` (clears edits lock). Optional automation runs in the background; status is `busy` only while builds/tests are actually running, then `ready` when idle |
| `workspace_status` | Snapshot: `server_status`, last build/tests fields when recorded |
| `trigger_build` | Trigger a build by name (blocked while `waiting_edits_finished`) |
| `get_build_status` | Status of a specific build |
| `get_latest_builds` | Recent builds |
| `cancel_build` | Cancel a running build |
| `list_builds` | Configured build names |
| `run_tests` | Run a test suite (optional `background=true` returns a run id) |
| `get_test_results` | Results for a test run |
| `get_latest_test_results` | Recent test results |
| `list_test_suites` | Configured test suite names |
| `check_health` | Run a named health check |
| `get_system_health` | CPU/memory/disk-style summary |
| `list_health_checks` | Configured health check names |

## MCP resources

| URI pattern | Notes |
|-------------|--------|
| `config://current` | Loaded configuration as YAML |
| `build://{name}` | Build config plus last known run record, if any |
| `tests://{name}` | Test suite config plus last known run record, if any |
| `health://system` | `get_system_health()` as YAML |

## License

Apache 2.0
