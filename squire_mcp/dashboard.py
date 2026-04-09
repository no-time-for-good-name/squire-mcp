"""Web dashboard for Squire MCP server status."""

from __future__ import annotations

from collections.abc import Callable, Awaitable

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from squire_mcp.server_status import StatusManager

DASHBOARD_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Squire MCP — Dashboard</title>
<style>
  :root {
    --bg: #0f1117;
    --card: #1a1d27;
    --border: #2a2d3a;
    --text: #e1e4ed;
    --muted: #8b8fa3;
    --accent: #6c8cff;
    --green: #3dd68c;
    --red: #ff6b6b;
    --yellow: #f0c75e;
    --orange: #f0883e;
  }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    padding: 2rem;
  }
  header {
    display: flex;
    align-items: center;
    gap: 1rem;
    margin-bottom: 2rem;
  }
  header h1 {
    font-size: 1.5rem;
    font-weight: 600;
    letter-spacing: -0.02em;
  }
  header h1 span { color: var(--accent); }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.3rem 0.75rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .badge::before {
    content: '';
    width: 8px;
    height: 8px;
    border-radius: 50%;
  }
  .badge.ready { background: rgba(61,214,140,0.15); color: var(--green); }
  .badge.ready::before { background: var(--green); }
  .badge.busy { background: rgba(240,199,94,0.15); color: var(--yellow); }
  .badge.busy::before { background: var(--yellow); animation: pulse 1.2s infinite; }
  .badge.waiting_edits_finished { background: rgba(240,136,62,0.15); color: var(--orange); }
  .badge.waiting_edits_finished::before { background: var(--orange); animation: pulse 1.8s infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.35} }
  .grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.5rem;
  }
  @media (max-width: 768px) { .grid { grid-template-columns: 1fr; } }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1.5rem;
  }
  .card h2 {
    font-size: 0.85rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }
  .card h2 .icon { font-size: 1.1rem; }
  .card.full-width { grid-column: 1 / -1; }
  .stat-row {
    display: flex;
    justify-content: space-between;
    padding: 0.5rem 0;
    border-bottom: 1px solid var(--border);
  }
  .stat-row:last-child { border-bottom: none; }
  .stat-label { color: var(--muted); font-size: 0.9rem; }
  .stat-value { font-weight: 500; font-variant-numeric: tabular-nums; }
  .stat-value.success { color: var(--green); }
  .stat-value.failure { color: var(--red); }
  .output-box {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem;
    font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
    font-size: 0.82rem;
    line-height: 1.6;
    white-space: pre-wrap;
    word-break: break-word;
    max-height: 260px;
    overflow-y: auto;
    color: var(--muted);
  }
  .output-box.has-content { color: var(--text); }
  .empty-state {
    text-align: center;
    color: var(--muted);
    padding: 2rem 1rem;
    font-size: 0.9rem;
  }
  .pill-group { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.5rem; }
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.25rem 0.6rem;
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 6px;
    font-size: 0.8rem;
  }
  .pill .count { font-weight: 600; }
  .pill .count.pass { color: var(--green); }
  .pill .count.fail { color: var(--red); }
  footer {
    margin-top: 2rem;
    text-align: center;
    color: var(--muted);
    font-size: 0.8rem;
  }
</style>
</head>
<body>

<header>
  <h1><span>Squire</span> MCP</h1>
  <span id="status-badge" class="badge ready">Ready</span>
</header>

<div class="grid">
  <!-- Server Status Card -->
  <div class="card">
    <h2><span class="icon">&#9881;</span> Server Status</h2>
    <div class="stat-row">
      <span class="stat-label">State</span>
      <span id="server-state" class="stat-value">Ready</span>
    </div>
    <div class="stat-row">
      <span class="stat-label">Last Updated</span>
      <span id="last-updated" class="stat-value">—</span>
    </div>
  </div>

  <!-- Last Build Card -->
  <div class="card">
    <h2><span class="icon">&#9881;</span> Last Build</h2>
    <div id="build-details">
      <div class="stat-row">
        <span class="stat-label">Exit Code</span>
        <span id="build-exit" class="stat-value">—</span>
      </div>
      <div class="stat-row">
        <span class="stat-label">Finished At</span>
        <span id="build-time" class="stat-value">—</span>
      </div>
    </div>
  </div>

  <!-- Last Tests Card -->
  <div class="card">
    <h2><span class="icon">&#10003;</span> Last Tests</h2>
    <div id="test-details">
      <div class="stat-row">
        <span class="stat-label">Results</span>
        <span id="test-results" class="stat-value">—</span>
      </div>
      <div class="stat-row">
        <span class="stat-label">Finished At</span>
        <span id="test-time" class="stat-value">—</span>
      </div>
    </div>
  </div>

  <!-- Config Card -->
  <div class="card">
    <h2><span class="icon">&#9881;</span> Configuration</h2>
    <div id="config-details">
      <div class="stat-row">
        <span class="stat-label">Builds</span>
        <span id="cfg-builds" class="stat-value">0</span>
      </div>
      <div class="stat-row">
        <span class="stat-label">Test Suites</span>
        <span id="cfg-tests" class="stat-value">0</span>
      </div>
      <div class="stat-row">
        <span class="stat-label">Health Checks</span>
        <span id="cfg-health" class="stat-value">0</span>
      </div>
    </div>
  </div>

  <!-- Build Output -->
  <div class="card full-width">
    <h2><span class="icon">&#128196;</span> Build Output</h2>
    <div id="build-output" class="output-box">No build output yet.</div>
  </div>

  <!-- Test Output -->
  <div class="card full-width">
    <h2><span class="icon">&#128196;</span> Test Output</h2>
    <div id="test-output" class="output-box">No test output yet.</div>
  </div>
</div>

<footer>Squire MCP &middot; Auto-refreshes every 3 s</footer>

<script>
const STATUS_LABELS = {
  ready: "Ready",
  busy: "Busy",
  waiting_edits_finished: "Waiting for Edits",
};

function fmtTs(ts) {
  if (!ts) return "\\u2014";
  return new Date(ts * 1000).toLocaleString();
}

async function refresh() {
  try {
    const resp = await fetch("/dashboard/api/status");
    const data = await resp.json();
    render(data);
  } catch { /* ignore fetch errors */ }
}

function render(data) {
  // Server status badge
  const st = data.server_status || "ready";
  const badge = document.getElementById("status-badge");
  badge.className = "badge " + st;
  badge.textContent = STATUS_LABELS[st] || st;
  document.getElementById("server-state").textContent = STATUS_LABELS[st] || st;
  document.getElementById("last-updated").textContent = new Date().toLocaleTimeString();

  // Build
  const b = data.last_build;
  if (b) {
    const exitEl = document.getElementById("build-exit");
    exitEl.textContent = b.exit_code;
    exitEl.className = "stat-value " + (b.exit_code === 0 ? "success" : "failure");
    document.getElementById("build-time").textContent = fmtTs(b.timestamp);
    const bo = document.getElementById("build-output");
    bo.textContent = b.output || "(no output)";
    bo.className = "output-box has-content";
  }

  // Tests
  const t = data.last_tests;
  if (t) {
    document.getElementById("test-results").innerHTML =
      '<span class="pill-group">' +
      '<span class="pill"><span class="count pass">' + t.passed + '</span> passed</span>' +
      '<span class="pill"><span class="count fail">' + t.failed + '</span> failed</span>' +
      '</span>';
    document.getElementById("test-time").textContent = fmtTs(t.timestamp);
    const to = document.getElementById("test-output");
    to.textContent = t.output || "(no output)";
    to.className = "output-box has-content";
  }

  // Config
  const c = data.config_summary;
  if (c) {
    document.getElementById("cfg-builds").textContent = c.builds;
    document.getElementById("cfg-tests").textContent = c.test_suites;
    document.getElementById("cfg-health").textContent = c.health_checks;
  }
}

refresh();
setInterval(refresh, 3000);
</script>
</body>
</html>
"""


def _make_api_handler(
    status_manager: StatusManager,
    num_builds: int = 0,
    num_test_suites: int = 0,
    num_health_checks: int = 0,
) -> Callable[[Request], Awaitable[JSONResponse]]:
    """Return an async handler bound to the given StatusManager."""

    async def api_status(_request: Request) -> JSONResponse:
        payload = status_manager.workspace_status()
        payload["config_summary"] = {
            "builds": num_builds,
            "test_suites": num_test_suites,
            "health_checks": num_health_checks,
        }
        return JSONResponse(payload)

    return api_status


async def dashboard_page(_request: Request) -> HTMLResponse:
    """Serve the single-page dashboard HTML."""
    return HTMLResponse(DASHBOARD_HTML)


def create_dashboard_app(
    status_manager: StatusManager,
    *,
    num_builds: int = 0,
    num_test_suites: int = 0,
    num_health_checks: int = 0,
) -> Starlette:
    """Build a Starlette app serving the dashboard."""
    routes = [
        Route("/", dashboard_page),
        Route(
            "/api/status",
            _make_api_handler(
                status_manager,
                num_builds=num_builds,
                num_test_suites=num_test_suites,
                num_health_checks=num_health_checks,
            ),
        ),
    ]
    return Starlette(routes=routes)
