# Squire MCP

Armoring your AI agent with real-time project vitals. While your agent focuses on the quest (coding), Squire handles the dirty work: watching builds, running background tests, and keeping the dev environment alive. It provides the "proprioception" every autonomous agent needs to stay effective and error-free.

**Status:** Early alpha (see `Development Status` in `pyproject.toml`). The MCP server, YAML configuration, and HTTP dashboard are integrated; **build, test, and health execution are not implemented yet** (core modules still raise `NotImplementedError`). This section is a roadmap and an honest snapshot of what works today.

## Implementation status

| Area | State |
|------|--------|
| Config discovery (`squire_config.yaml` / `squire_config.yml`, walk up from CWD) | Done |
| MCP tools registered (see below) | Done (surface) |
| `workspace_status`, `edits_finished` | Usable (in-memory status) |
| `list_builds`, `list_test_suites`, `list_health_checks` | Usable (names from config) |
| `trigger_build`, `get_*` build APIs, `cancel_*` | Stub |
| `run_tests`, `get_test_results`, `get_latest_test_results` | Stub |
| `check_health`, `get_system_health` | Stub |
| `edits_start` | Calls build/test `cancel_all` (stub) — will error until monitors are implemented |
| MCP resource `config://current` | Usable (serialized config) |
| MCP resources `build://…`, `tests://…`, `health://system` | Placeholder text |
| HTTP dashboard (`127.0.0.1:8199`) | Usable |
| `managed_processes` / `ProcessManager` | Not implemented (config accepted only) |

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
```

See [`examples/squire_config_full.yaml`](examples/squire_config_full.yaml) for all schema options.

## Usage

The `squire-mcp` command runs the MCP server on **stdio** and, in the same process, serves the dashboard over HTTP:

- Dashboard: `http://127.0.0.1:8199/dashboard`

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

Tools are registered for the full planned surface; behavior matches the [implementation status](#implementation-status) above.

| Tool | Description |
|------|-------------|
| `edits_start` | Intended: pause work and cancel running builds/tests (blocked on stub backends) |
| `edits_finished` | Mark edits complete (`server_status` → busy) |
| `workspace_status` | Snapshot: `server_status`, last build/tests fields when recorded |
| `trigger_build` | Trigger a build by name |
| `get_build_status` | Status of a specific build |
| `get_latest_builds` | Recent builds |
| `cancel_build` | Cancel a running build |
| `list_builds` | Configured build names |
| `run_tests` | Run a test suite (optional background mode) |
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
| `build://{name}`, `tests://{name}`, `health://system` | Placeholders until implemented |

## License

Apache 2.0
