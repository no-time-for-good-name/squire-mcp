"""HTML dashboard pages for the Squire daemon (multi-workspace)."""

from __future__ import annotations

# Shared dark theme (aligned with legacy single-workspace dashboard)
COMMON_CSS = """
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
  a { color: var(--accent); text-decoration: none; }
  a:hover { text-decoration: underline; }
  header { display: flex; align-items: center; gap: 1rem; margin-bottom: 2rem; flex-wrap: wrap; }
  header h1 { font-size: 1.5rem; font-weight: 600; letter-spacing: -0.02em; }
  header h1 span { color: var(--accent); }
  .badge {
    display: inline-flex; align-items: center; gap: 0.4rem;
    padding: 0.3rem 0.75rem; border-radius: 999px;
    font-size: 0.8rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: 0.04em;
  }
  .badge::before { content: ''; width: 8px; height: 8px; border-radius: 50%; }
  .badge.ready { background: rgba(61,214,140,0.15); color: var(--green); }
  .badge.ready::before { background: var(--green); }
  .badge.busy { background: rgba(240,199,94,0.15); color: var(--yellow); }
  .badge.busy::before { background: var(--yellow); animation: pulse 1.2s infinite; }
  .badge.waiting_edits_finished { background: rgba(240,136,62,0.15); color: var(--orange); }
  .badge.waiting_edits_finished::before { background: var(--orange); animation: pulse 1.8s infinite; }
  @keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.35} }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }
  @media (max-width: 768px) { .grid { grid-template-columns: 1fr; } }
  .card {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 1.5rem;
  }
  .card h2 {
    font-size: 0.85rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: 0.06em; color: var(--muted); margin-bottom: 1rem;
  }
  .card.full-width { grid-column: 1 / -1; }
  .stat-row {
    display: flex; justify-content: space-between; padding: 0.5rem 0;
    border-bottom: 1px solid var(--border);
  }
  .stat-row:last-child { border-bottom: none; }
  .stat-label { color: var(--muted); font-size: 0.9rem; }
  .stat-value { font-weight: 500; font-variant-numeric: tabular-nums; }
  .stat-value.success { color: var(--green); }
  .stat-value.failure { color: var(--red); }
  .output-box {
    background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
    padding: 1rem;
    font-family: 'SF Mono', 'Cascadia Code', 'Fira Code', monospace;
    font-size: 0.82rem; line-height: 1.6; white-space: pre-wrap;
    word-break: break-word; max-height: 260px; overflow-y: auto; color: var(--muted);
  }
  .output-box.has-content { color: var(--text); }
  table { width: 100%; border-collapse: collapse; }
  th, td { text-align: left; padding: 0.6rem 0.5rem; border-bottom: 1px solid var(--border); }
  th { color: var(--muted); font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.05em; }
  footer { margin-top: 2rem; text-align: center; color: var(--muted); font-size: 0.8rem; }
  .pill-group { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.5rem; }
  .pill {
    display: inline-flex; align-items: center; gap: 0.3rem;
    padding: 0.25rem 0.6rem; background: var(--bg);
    border: 1px solid var(--border); border-radius: 6px; font-size: 0.8rem;
  }
  .pill .count { font-weight: 600; }
  .pill .count.pass { color: var(--green); }
  .pill .count.fail { color: var(--red); }
"""

INDEX_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Squire — Workspaces</title>
<style>""" + COMMON_CSS + """</style>
</head>
<body>
<header>
  <h1><span>Squire</span> Daemon</h1>
  <span style="color:var(--muted);font-size:0.9rem;">Workspaces</span>
</header>
<div class="card full-width">
  <h2>Registered workspaces</h2>
  <table>
    <thead><tr><th>Slug</th><th>Root</th><th>Status</th><th>Last seen</th></tr></thead>
    <tbody id="rows"><tr><td colspan="4" class="stat-label">Loading…</td></tr></tbody>
  </table>
</div>
<footer>Squire daemon &middot; <a href="/dashboard">index</a></footer>
<script>
async function load() {
  try {
    const r = await fetch("/api/v1/workspaces");
    const list = await r.json();
    const tb = document.getElementById("rows");
    if (!list.length) {
      tb.innerHTML = '<tr><td colspan="4" class="stat-label">No workspaces yet (start squire-mcp with workspace_slug set)</td></tr>';
      return;
    }
    tb.innerHTML = list.map(function(w) {
      const st = (w.last_snapshot && w.last_snapshot.server_status) || "—";
      const seen = w.last_seen ? new Date(w.last_seen * 1000).toLocaleString() : "—";
      return "<tr><td><a href=\\"/dashboard/w/" + encodeURIComponent(w.slug) + "\\">" + w.slug + "</a></td><td class=\\"stat-label\\">" + (w.root || "") + "</td><td>" + st + "</td><td class=\\"stat-label\\">" + seen + "</td></tr>";
    }).join("");
  } catch (e) {
    document.getElementById("rows").innerHTML = '<tr><td colspan="4">Failed to load</td></tr>';
  }
}
load();
setInterval(load, 5000);
</script>
</body>
</html>
"""

DETAIL_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Squire — Workspace</title>
<style>""" + COMMON_CSS + """</style>
</head>
<body>
<header>
  <h1><span>Squire</span> <span id="slug-title">…</span></h1>
  <span id="status-badge" class="badge ready">Ready</span>
  <a href="/dashboard" style="margin-left:auto;">All workspaces</a>
</header>
<p id="root-path" style="color:var(--muted);margin-bottom:1.5rem;font-size:0.9rem;"></p>

<div class="grid">
  <div class="card">
    <h2>Server status</h2>
    <div class="stat-row">
      <span class="stat-label">State</span>
      <span id="server-state" class="stat-value">—</span>
    </div>
    <div class="stat-row">
      <span class="stat-label">Updated</span>
      <span id="last-updated" class="stat-value">—</span>
    </div>
  </div>
  <div class="card">
    <h2>Last build</h2>
    <div class="stat-row">
      <span class="stat-label">Exit code</span>
      <span id="build-exit" class="stat-value">—</span>
    </div>
    <div class="stat-row">
      <span class="stat-label">Finished</span>
      <span id="build-time" class="stat-value">—</span>
    </div>
  </div>
  <div class="card">
    <h2>Last tests</h2>
    <div class="stat-row">
      <span class="stat-label">Results</span>
      <span id="test-results" class="stat-value">—</span>
    </div>
    <div class="stat-row">
      <span class="stat-label">Finished</span>
      <span id="test-time" class="stat-value">—</span>
    </div>
  </div>
  <div class="card">
    <h2>Configuration</h2>
    <div class="stat-row">
      <span class="stat-label">Builds</span>
      <span id="cfg-builds" class="stat-value">0</span>
    </div>
    <div class="stat-row">
      <span class="stat-label">Test suites</span>
      <span id="cfg-tests" class="stat-value">0</span>
    </div>
    <div class="stat-row">
      <span class="stat-label">Health checks</span>
      <span id="cfg-health" class="stat-value">0</span>
    </div>
  </div>
  <div class="card full-width">
    <h2>Build output</h2>
    <div id="build-output" class="output-box">No build output yet.</div>
  </div>
  <div class="card full-width">
    <h2>Test output</h2>
    <div id="test-output" class="output-box">No test output yet.</div>
  </div>
</div>
<footer>Live updates via SSE &middot; <span id="sse-state" style="color:var(--muted)"></span></footer>
<script>
const SLUG = ___SLUG___;
const STATUS_LABELS = { ready: "Ready", busy: "Busy", waiting_edits_finished: "Waiting for Edits" };
function fmtTs(ts) {
  if (!ts) return "\\u2014";
  return new Date(ts * 1000).toLocaleString();
}
function render(data) {
  const st = data.server_status || "ready";
  const badge = document.getElementById("status-badge");
  badge.className = "badge " + st;
  badge.textContent = STATUS_LABELS[st] || st;
  document.getElementById("server-state").textContent = STATUS_LABELS[st] || st;
  document.getElementById("last-updated").textContent = new Date().toLocaleTimeString();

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
  const c = data.config_summary;
  if (c) {
    document.getElementById("cfg-builds").textContent = c.builds;
    document.getElementById("cfg-tests").textContent = c.test_suites;
    document.getElementById("cfg-health").textContent = c.health_checks;
  }
}
async function initial() {
  document.getElementById("slug-title").textContent = SLUG;
  try {
    const r = await fetch("/api/v1/workspaces/" + encodeURIComponent(SLUG));
    if (!r.ok) { document.getElementById("root-path").textContent = "Workspace not found."; return; }
    const w = await r.json();
    document.getElementById("root-path").textContent = w.root || "";
    if (w.last_snapshot) render(w.last_snapshot);
  } catch (e) {}
}
initial();
const ev = new EventSource("/api/v1/stream");
ev.onmessage = function(ev) {
  try {
    const msg = JSON.parse(ev.data);
    if (msg.type === "snapshot" && msg.slug === SLUG && msg.payload) {
      render(msg.payload);
      document.getElementById("sse-state").textContent = "connected";
    }
  } catch (e) {}
};
ev.onerror = function() { document.getElementById("sse-state").textContent = "reconnecting…"; };
</script>
</body>
</html>
"""
