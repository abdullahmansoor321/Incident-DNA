from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from database import get_incidents_with_jobs

app = FastAPI(title="IncidentDNA")


@app.get("/api/incidents")
def list_incidents():
    incidents = get_incidents_with_jobs(limit=20)
    open_count = sum(1 for i in incidents if i["status"] == "OPEN")
    completed_jobs = sum(
        1
        for i in incidents
        for j in i["jobs"]
        if j["status"] == "COMPLETED"
    )
    return {
        "overall_status": "INCIDENT OPEN" if open_count > 0 else "HEALTHY",
        "open_incidents": open_count,
        "total_incidents": len(incidents),
        "completed_investigations": completed_jobs,
        "incidents": incidents,
    }


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>IncidentDNA — Live Investigation Dashboard</title>
  <style>
    :root {
      --bg: #0b1120;
      --card: #111827;
      --card-2: #1e293b;
      --border: #263244;
      --text: #e2e8f0;
      --muted: #94a3b8;
      --green: #22c55e;
      --red: #ef4444;
      --amber: #f59e0b;
      --blue: #3b82f6;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container { max-width: 1100px; margin: 0 auto; padding: 24px 20px 60px; }
    header {
      display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
      gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 18px; margin-bottom: 22px;
    }
    .brand h1 { margin: 0; font-size: 1.5rem; letter-spacing: -0.02em; }
    .brand p { margin: 4px 0 0; color: var(--muted); font-size: 0.9rem; }
    .status-pill {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 8px 14px; border-radius: 999px; font-weight: 600; font-size: 0.85rem;
      border: 1px solid var(--border); background: var(--card);
    }
    .dot { width: 9px; height: 9px; border-radius: 50%; }
    .dot.healthy { background: var(--green); box-shadow: 0 0 8px var(--green); }
    .dot.open { background: var(--red); box-shadow: 0 0 8px var(--red); animation: pulse 1.2s infinite; }
    @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }

    .stats {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 14px; margin-bottom: 26px;
    }
    .stat-card {
      background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px;
    }
    .stat-label { color: var(--muted); font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.04em; }
    .stat-value { font-size: 1.55rem; font-weight: 700; margin-top: 6px; }

    .section-title { font-size: 1.1rem; font-weight: 600; margin: 0 0 14px; display: flex; justify-content: space-between; align-items: center; }
    .refresh-note { font-size: 0.8rem; color: var(--muted); font-weight: 400; }

    .incident-card {
      background: var(--card); border: 1px solid var(--border); border-radius: 12px;
      padding: 18px; margin-bottom: 16px;
    }
    .incident-card.is-open { border-left: 4px solid var(--red); }
    .incident-card.is-resolved { border-left: 4px solid var(--green); }

    .inc-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }
    .inc-title { font-weight: 700; font-size: 1.05rem; }
    .badge {
      display: inline-block; padding: 3px 10px; border-radius: 999px;
      font-size: 0.75rem; font-weight: 700; letter-spacing: 0.03em;
    }
    .badge-open { background: rgba(239,68,68,0.16); color: #fca5a5; border: 1px solid rgba(239,68,68,0.35); }
    .badge-resolved { background: rgba(34,197,94,0.15); color: #86efac; border: 1px solid rgba(34,197,94,0.35); }
    .badge-pending { background: rgba(245,158,11,0.16); color: #fcd34d; border: 1px solid rgba(245,158,11,0.35); }
    .badge-running { background: rgba(59,130,246,0.18); color: #93c5fd; border: 1px solid rgba(59,130,246,0.4); }
    .badge-completed { background: rgba(34,197,94,0.15); color: #86efac; border: 1px solid rgba(34,197,94,0.35); }
    .badge-failed { background: rgba(239,68,68,0.16); color: #fca5a5; border: 1px solid rgba(239,68,68,0.35); }

    .meta {
      display: flex; flex-wrap: wrap; gap: 16px; margin-top: 8px;
      font-size: 0.85rem; color: var(--muted);
    }
    .error-box {
      margin-top: 10px; padding: 10px 12px; border-radius: 8px;
      background: #0f172a; border: 1px solid var(--border);
      font-family: Consolas, monospace; font-size: 0.83rem; color: #fda4af;
      word-break: break-word;
    }

    .jobs-wrap { margin-top: 14px; border-top: 1px solid var(--border); padding-top: 12px; }
    .job-box {
      background: var(--card-2); border: 1px solid var(--border); border-radius: 10px;
      padding: 12px 14px; margin-top: 10px;
    }
    .job-header {
      display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
      cursor: pointer;
    }
    .job-meta { font-size: 0.82rem; color: var(--muted); }
    .toggle-btn {
      background: transparent; border: 1px solid var(--border); color: var(--text);
      border-radius: 6px; padding: 4px 10px; font-size: 0.78rem; cursor: pointer;
    }
    .toggle-btn:hover { background: rgba(255,255,255,0.06); }
    .report-body {
      margin-top: 12px; padding: 14px; border-radius: 8px; background: #0b1120;
      border: 1px solid var(--border); font-size: 0.9rem; overflow-x: auto;
    }
    .report-body h1, .report-body h2, .report-body h3 { margin: 12px 0 6px; color: #f8fafc; font-size: 1rem; }
    .report-body table { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 0.84rem; }
    .report-body th, .report-body td { border: 1px solid var(--border); padding: 6px 8px; text-align: left; }
    .report-body th { background: #162033; }
    .report-body code { background: #1e293b; padding: 1px 5px; border-radius: 4px; font-size: 0.83rem; }
    .report-body ul { margin: 6px 0; padding-left: 20px; }
    .empty { text-align: center; color: var(--muted); padding: 40px; border: 1px dashed var(--border); border-radius: 12px; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>IncidentDNA</h1>
        <p>Autonomous Incident Detection &amp; Agentic Root-Cause Investigation</p>
      </div>
      <div class="status-pill" id="overall-pill">
        <span class="dot healthy"></span>
        <span>Loading...</span>
      </div>
    </header>

    <section class="stats">
      <div class="stat-card">
        <div class="stat-label">Monitored Target</div>
        <div class="stat-value" style="font-size:1.1rem;">Test Application</div>
        <div style="color:var(--muted);font-size:0.8rem;margin-top:4px;">localhost:8001/health</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Open Incidents</div>
        <div class="stat-value" id="stat-open">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Total Incidents</div>
        <div class="stat-value" id="stat-total">0</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">AI Investigations</div>
        <div class="stat-value" id="stat-jobs">0</div>
      </div>
    </section>

    <div class="section-title">
      <span>Live Incidents &amp; AI Investigation Reports</span>
      <span class="refresh-note" id="last-updated">Refreshing every 3s...</span>
    </div>

    <div id="incidents-list"></div>
  </div>

  <script>
    const expandedJobs = new Set();
    let initializedLatest = false;
    let lastRaw = "";

    function esc(str) {
      return String(str ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");
    }

    function fmtTime(iso) {
      if (!iso) return "—";
      return new Date(iso).toLocaleString();
    }

    function renderMarkdown(md) {
      const lines = esc(md).split(/\\r?\\n/);
      let html = "";
      let inList = false;
      let inTable = false;
      let tableHeadDone = false;

      const inlineFmt = (s) => s
        .replace(/\\*\\*(.+?)\\*\\*/g, "<strong>$1</strong>")
        .replace(/\\*(.+?)\\*/g, "<em>$1</em>")
        .replace(/`([^`]+)`/g, "<code>$1</code>");

      for (const raw of lines) {
        const line = raw.trim();
        if (line.startsWith("|") && line.endsWith("|")) {
          if (inList) { html += "</ul>"; inList = false; }
          const cells = line.slice(1, -1).split("|").map(c => c.trim());
          if (cells.every(c => /^:?-{2,}:?$/.test(c))) {
            tableHeadDone = true;
            continue;
          }
          if (!inTable) {
            html += "<table>";
            inTable = true;
            tableHeadDone = false;
          }
          const tag = !tableHeadDone ? "th" : "td";
          html += "<tr>" + cells.map(c => `<${tag}>${inlineFmt(c)}</${tag}>`).join("") + "</tr>";
          if (!tableHeadDone) tableHeadDone = true;
          continue;
        } else if (inTable) {
          html += "</table>";
          inTable = false;
        }

        if (line.startsWith("### ")) {
          if (inList) { html += "</ul>"; inList = false; }
          html += `<h3>${inlineFmt(line.slice(4))}</h3>`;
        } else if (line.startsWith("## ")) {
          if (inList) { html += "</ul>"; inList = false; }
          html += `<h2>${inlineFmt(line.slice(3))}</h2>`;
        } else if (line.startsWith("# ")) {
          if (inList) { html += "</ul>"; inList = false; }
          html += `<h1>${inlineFmt(line.slice(2))}</h1>`;
        } else if (line.startsWith("- ") || line.startsWith("* ")) {
          if (!inList) { html += "<ul>"; inList = true; }
          html += `<li>${inlineFmt(line.slice(2))}</li>`;
        } else if (line === "---") {
          if (inList) { html += "</ul>"; inList = false; }
          html += "<hr style='border:none;border-top:1px solid var(--border);margin:10px 0;'>";
        } else if (line === "") {
          if (inList) { html += "</ul>"; inList = false; }
        } else {
          if (inList) { html += "</ul>"; inList = false; }
          html += `<p style="margin:6px 0;">${inlineFmt(line)}</p>`;
        }
      }
      if (inList) html += "</ul>";
      if (inTable) html += "</table>";
      return html;
    }

    function toggleJob(jobId) {
      if (expandedJobs.has(jobId)) expandedJobs.delete(jobId);
      else expandedJobs.add(jobId);
      lastRaw = "";
      loadIncidents();
    }

    async function loadIncidents() {
      try {
        const res = await fetch("/api/incidents");
        const raw = await res.text();
        document.getElementById("last-updated").textContent =
          "Updated: " + new Date().toLocaleTimeString();

        if (raw === lastRaw) return;
        lastRaw = raw;

        const data = JSON.parse(raw);

        if (!initializedLatest && data.incidents.length > 0) {
          const firstJob = data.incidents[0].jobs[0];
          if (firstJob) expandedJobs.add(firstJob.id);
          initializedLatest = true;
        }

        const pill = document.getElementById("overall-pill");
        const isOpen = data.open_incidents > 0;
        pill.innerHTML = `
          <span class="dot ${isOpen ? "open" : "healthy"}"></span>
          <span>${esc(data.overall_status)}</span>
        `;

        document.getElementById("stat-open").textContent = data.open_incidents;
        document.getElementById("stat-total").textContent = data.total_incidents;
        document.getElementById("stat-jobs").textContent = data.completed_investigations;

        const list = document.getElementById("incidents-list");
        if (data.incidents.length === 0) {
          list.innerHTML = `<div class="empty">No incidents recorded yet. Monitoring is healthy.</div>`;
          return;
        }

        list.innerHTML = data.incidents.map(inc => {
          const isIncOpen = inc.status === "OPEN";
          const jobsHtml = inc.jobs.length === 0
            ? `<div class="job-meta">No investigation job yet.</div>`
            : inc.jobs.map(job => {
                const badgeClass = "badge-" + job.status.toLowerCase();
                const isExpanded = expandedJobs.has(job.id);
                const reportSection = job.report
                  ? (isExpanded ? `<div class="report-body">${renderMarkdown(job.report)}</div>` : "")
                  : (job.error_message
                      ? `<div class="error-box">Investigation failed: ${esc(job.error_message)}</div>`
                      : `<div class="job-meta" style="margin-top:6px;">AI Agent is ${job.status.toLowerCase()}...</div>`);

                return `
                  <div class="job-box">
                    <div class="job-header" onclick="toggleJob(${job.id})">
                      <div>
                        <strong>Investigation Job #${job.id}</strong>
                        <span class="badge ${badgeClass}" style="margin-left:8px;">${esc(job.status)}</span>
                        <span class="job-meta" style="margin-left:10px;">Started: ${fmtTime(job.created_at)}</span>
                      </div>
                      ${job.report ? `<button class="toggle-btn">${isExpanded ? "Hide Report" : "View Report"}</button>` : ""}
                    </div>
                    ${reportSection}
                  </div>
                `;
              }).join("");

          return `
            <div class="incident-card ${isIncOpen ? "is-open" : "is-resolved"}">
              <div class="inc-top">
                <div>
                  <span class="inc-title">Incident #${inc.id} — ${esc(inc.application_name)}</span>
                  <span class="badge ${isIncOpen ? "badge-open" : "badge-resolved"}" style="margin-left:8px;">${esc(inc.status)}</span>
                </div>
                <span class="job-meta">${esc(inc.health_url)}</span>
              </div>
              <div class="meta">
                <span><strong>Detected:</strong> ${fmtTime(inc.detected_at)}</span>
                <span><strong>Resolved:</strong> ${fmtTime(inc.resolved_at)}</span>
                <span><strong>Failures:</strong> ${inc.failure_count}</span>
              </div>
              <div class="error-box">${esc(inc.error)}</div>
              <div class="jobs-wrap">${jobsHtml}</div>
            </div>
          `;
        }).join("");
      } catch (err) {
        document.getElementById("last-updated").textContent = "Connection error — retrying...";
      }
    }

    loadIncidents();
    setInterval(loadIncidents, 3000);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD_HTML