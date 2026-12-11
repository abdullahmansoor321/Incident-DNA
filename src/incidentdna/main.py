import os
import time

import httpx
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from database import get_incidents_with_jobs

app = FastAPI(title="IncidentDNA")

TEST_APP_BASE_URL = os.getenv("TEST_APP_URL", "http://localhost:8001").rstrip("/")
ALLOWED_SIMULATOR_MODES = {
    "normal",
    "db_down",
    "bug_500",
    "slow",
    "auto_chaos_on",
    "auto_chaos_off",
}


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


@app.get("/api/simulator/status")
async def get_simulator_status():
    """Proxy live simulator state from the monitored test application."""
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(f"{TEST_APP_BASE_URL}/status")
        if resp.status_code != 200:
            return {
                "reachable": False,
                "target_url": f"{TEST_APP_BASE_URL}/health",
                "service": "order-service",
                "mode": "unknown",
                "auto_chaos": False,
                "error": f"Simulator returned HTTP {resp.status_code}",
            }
        data = resp.json()
        return {
            "reachable": True,
            "target_url": f"{TEST_APP_BASE_URL}/health",
            **data,
        }
    except httpx.RequestError as exc:
        return {
            "reachable": False,
            "target_url": f"{TEST_APP_BASE_URL}/health",
            "service": "order-service",
            "mode": "offline",
            "auto_chaos": False,
            "error": str(exc) or "Target unreachable",
        }


@app.get("/api/simulator/probe")
async def probe_simulator_health():
    """Run an on-demand /health probe against the monitored target and measure latency."""
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{TEST_APP_BASE_URL}/health")
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        try:
            body = resp.json()
        except ValueError:
            body = resp.text
        return {
            "reachable": True,
            "status_code": resp.status_code,
            "latency_ms": latency_ms,
            "body": body,
        }
    except httpx.RequestError as exc:
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "reachable": False,
            "status_code": None,
            "latency_ms": latency_ms,
            "error": str(exc) or type(exc).__name__,
        }


@app.post("/api/simulator/{mode}")
async def trigger_simulator_mode(mode: str):
    """Trigger a fault or recovery scenario on the monitored test application."""
    if mode not in ALLOWED_SIMULATOR_MODES:
        return JSONResponse(
            status_code=400,
            content={
                "ok": False,
                "error": f"Invalid mode '{mode}'. Choose from {sorted(ALLOWED_SIMULATOR_MODES)}.",
            },
        )

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(f"{TEST_APP_BASE_URL}/simulate/{mode}")
        if resp.status_code != 200:
            return JSONResponse(
                status_code=resp.status_code,
                content={"ok": False, "reachable": True, "error": resp.text},
            )
        return {
            "reachable": True,
            "target_url": f"{TEST_APP_BASE_URL}/health",
            **resp.json(),
        }
    except httpx.RequestError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "ok": False,
                "reachable": False,
                "error": f"Cannot reach test app at {TEST_APP_BASE_URL} ({type(exc).__name__}). Start test_app.py on port 8001.",
            },
        )


DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en" data-theme="obsidian">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>IncidentDNA — Incident Forensics &amp; Control Deck</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Geist+Mono:wght@400;500;600&family=Geist:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root,
    [data-theme="obsidian"] {
      --bg-canvas: #0a0c12;
      --bg-panel: #10131c;
      --bg-surface: #151926;
      --bg-elevated: #1b2131;
      --bg-hover: #1f2638;
      --bg-active: #1a243d;
      --bg-code: #080a0f;

      --line: rgba(148, 163, 184, 0.13);
      --line-strong: rgba(148, 163, 184, 0.24);
      --inset-highlight: inset 0 1px 0 rgba(255, 255, 255, 0.04);

      --ink-1: #f4f6fb;
      --ink-2: #b8c1d4;
      --ink-3: #7c879e;

      --accent: #3b82f6;
      --accent-bright: #60a5fa;
      --accent-ink: #93c5fd;
      --accent-bg: rgba(59, 130, 246, 0.13);
      --accent-line: rgba(96, 165, 250, 0.36);

      --ok: #10b981;
      --ok-ink: #6ee7b7;
      --ok-bg: rgba(16, 185, 129, 0.12);
      --ok-line: rgba(52, 211, 153, 0.34);

      --danger: #f43f5e;
      --danger-ink: #fda4af;
      --danger-bg: rgba(244, 63, 94, 0.13);
      --danger-line: rgba(251, 113, 133, 0.36);

      --warn: #f59e0b;
      --warn-ink: #fcd34d;
      --warn-bg: rgba(245, 158, 11, 0.13);
      --warn-line: rgba(251, 191, 36, 0.34);

      --ambient: radial-gradient(ellipse 70% 140px at 50% 0%, rgba(59, 130, 246, 0.09), transparent 72%);
      --shadow-overlay: 0 24px 64px rgba(0, 0, 0, 0.65);
      --selection-bg: rgba(59, 130, 246, 0.32);
      --selection-ink: #ffffff;
      --scroll-thumb: rgba(148, 163, 184, 0.22);
      --scroll-hover: rgba(148, 163, 184, 0.38);
    }

    [data-theme="porcelain"] {
      --bg-canvas: #eef1f6;
      --bg-panel: #f7f8fb;
      --bg-surface: #ffffff;
      --bg-elevated: #f1f4f9;
      --bg-hover: #e9eef6;
      --bg-active: #e4ecfc;
      --bg-code: #0f172a;

      --line: #dce1eb;
      --line-strong: #c4ccdc;
      --inset-highlight: inset 0 1px 0 rgba(255, 255, 255, 0.8);

      --ink-1: #0f172a;
      --ink-2: #334155;
      --ink-3: #64748b;

      --accent: #2563eb;
      --accent-bright: #1d4ed8;
      --accent-ink: #1d4ed8;
      --accent-bg: #eff6ff;
      --accent-line: #bfdbfe;

      --ok: #059669;
      --ok-ink: #065f46;
      --ok-bg: #ecfdf5;
      --ok-line: #a7f3d0;

      --danger: #e11d48;
      --danger-ink: #9f1239;
      --danger-bg: #fff1f2;
      --danger-line: #fecdd3;

      --warn: #d97706;
      --warn-ink: #92400e;
      --warn-bg: #fffbeb;
      --warn-line: #fde68a;

      --ambient: radial-gradient(ellipse 70% 140px at 50% 0%, rgba(37, 99, 235, 0.06), transparent 72%);
      --shadow-overlay: 0 24px 56px rgba(15, 23, 42, 0.18);
      --selection-bg: #dbeafe;
      --selection-ink: #0f172a;
      --scroll-thumb: #cbd5e1;
      --scroll-hover: #94a3b8;
    }

    :root {
      --font-sans: "Geist", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      --font-mono: "Geist Mono", "Cascadia Code", "SFMono-Regular", Consolas, monospace;
      --ease: cubic-bezier(0.16, 1, 0.3, 1);
    }

    *, *::before, *::after { box-sizing: border-box; }

    ::selection {
      background: var(--selection-bg);
      color: var(--selection-ink);
    }

    html, body {
      margin: 0;
      padding: 0;
      height: 100%;
      background: var(--bg-canvas);
      color: var(--ink-1);
      font-family: var(--font-sans);
      font-size: 13.5px;
      line-height: 1.48;
      font-feature-settings: "cv02", "cv03", "cv04", "cv11";
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
    }

    button, input {
      font-family: inherit;
      font-size: inherit;
      color: inherit;
    }

    :focus-visible {
      outline: 2px solid var(--accent-bright);
      outline-offset: 2px;
    }

    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: var(--scroll-thumb); border-radius: 999px; }
    ::-webkit-scrollbar-thumb:hover { background: var(--scroll-hover); }

    .mono {
      font-family: var(--font-mono);
      font-variant-numeric: tabular-nums;
    }

    .tabular {
      font-variant-numeric: tabular-nums;
    }

    /* Full-Viewport 3-Zone Engineering Cockpit */
    .cockpit {
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
      background-image: var(--ambient);
    }

    /* Top Header */
    .topbar {
      height: 48px;
      flex-shrink: 0;
      background: var(--bg-panel);
      border-bottom: 1px solid var(--line);
      box-shadow: var(--inset-highlight);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 14px;
      gap: 12px;
    }

    .topbar-left {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }

    .brand {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-weight: 600;
      font-size: 0.96rem;
      letter-spacing: -0.025em;
      color: var(--ink-1);
      white-space: nowrap;
    }

    .brand-icon {
      width: 24px;
      height: 24px;
      border-radius: 5px;
      background: var(--accent-bg);
      border: 1px solid var(--accent-line);
      display: grid;
      place-items: center;
      color: var(--accent-ink);
    }

    .endpoint-chip {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      height: 28px;
      padding: 0 9px;
      border-radius: 5px;
      background: var(--bg-canvas);
      border: 1px solid var(--line);
      font-size: 0.75rem;
      color: var(--ink-2);
      white-space: nowrap;
    }

    .osc-wrap {
      display: inline-flex;
      align-items: center;
      width: 42px;
      height: 14px;
      overflow: hidden;
    }

    .osc-path {
      fill: none;
      stroke-width: 1.7;
      stroke-linecap: round;
      stroke-linejoin: round;
    }

    @keyframes oscSlide {
      from { transform: translateX(0); }
      to { transform: translateX(-22px); }
    }

    .osc-animate { animation: oscSlide 1.35s linear infinite; }

    .cmd-btn {
      display: inline-flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
      height: 28px;
      padding: 0 10px;
      border-radius: 5px;
      border: 1px solid var(--line);
      background: var(--bg-canvas);
      color: var(--ink-3);
      font-size: 0.76rem;
      cursor: pointer;
      min-width: 235px;
      transition: border-color 140ms var(--ease), color 140ms var(--ease), background 140ms var(--ease);
    }

    .cmd-btn:hover {
      border-color: var(--line-strong);
      color: var(--ink-2);
      background: var(--bg-surface);
    }

    .kbd {
      font-family: var(--font-mono);
      font-size: 0.67rem;
      padding: 1px 5px;
      border-radius: 3px;
      border: 1px solid var(--line-strong);
      background: var(--bg-panel);
      color: var(--ink-2);
    }

    .topbar-right {
      display: flex;
      align-items: center;
      gap: 7px;
      flex-shrink: 0;
    }

    /* Unified Button Vocabulary */
    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 5px;
      height: 28px;
      padding: 0 10px;
      border-radius: 5px;
      border: 1px solid var(--line-strong);
      background: var(--bg-surface);
      color: var(--ink-1);
      font-size: 0.77rem;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
      transition: background 130ms var(--ease), border-color 130ms var(--ease), color 130ms var(--ease), transform 90ms var(--ease);
    }

    .btn:hover:not(:disabled) {
      background: var(--bg-hover);
      border-color: var(--ink-3);
    }

    .btn:active:not(:disabled) { transform: translateY(0.5px); }
    .btn:disabled { opacity: 0.44; cursor: not-allowed; }

    .btn-ghost {
      background: transparent;
      border-color: var(--line);
      color: var(--ink-2);
    }

    .btn-ghost:hover:not(:disabled) {
      background: var(--bg-surface);
      color: var(--ink-1);
    }

    .btn-xs {
      height: 24px;
      padding: 0 8px;
      font-size: 0.72rem;
    }

    .btn-fault {
      background: var(--danger-bg);
      border-color: var(--danger-line);
      color: var(--danger-ink);
    }

    .btn-fault:hover:not(:disabled) {
      background: rgba(244, 63, 94, 0.22);
      border-color: var(--danger);
    }

    .btn-fault.is-armed {
      background: var(--danger);
      border-color: var(--danger);
      color: #ffffff;
    }

    .btn-warn {
      background: var(--warn-bg);
      border-color: var(--warn-line);
      color: var(--warn-ink);
    }

    .btn-warn:hover:not(:disabled) {
      background: rgba(245, 158, 11, 0.22);
      border-color: var(--warn);
    }

    .btn-warn.is-armed {
      background: var(--warn);
      border-color: var(--warn);
      color: #090a0d;
    }

    .btn-ok {
      background: var(--ok-bg);
      border-color: var(--ok-line);
      color: var(--ok-ink);
    }

    .btn-ok:hover:not(:disabled) {
      background: rgba(16, 185, 129, 0.22);
      border-color: var(--ok);
    }

    .btn-ok.is-armed {
      background: var(--ok);
      border-color: var(--ok);
      color: #ffffff;
    }

    .btn-chaos.is-armed {
      background: var(--accent);
      border-color: var(--accent);
      color: #ffffff;
    }

    .dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      display: inline-block;
      flex-shrink: 0;
    }

    .dot-ok { background: var(--ok); }
    .dot-danger { background: var(--danger); }
    .dot-warn { background: var(--warn); }
    .dot-accent { background: var(--accent-bright); }
    .dot-muted { background: var(--ink-3); }

    @keyframes pulseOp { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
    .pulsing { animation: pulseOp 1.5s ease-in-out infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
    .spin { animation: spin 0.7s linear infinite; }

    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      height: 28px;
      padding: 0 10px;
      border-radius: 999px;
      font-size: 0.73rem;
      font-weight: 600;
      letter-spacing: 0.02em;
      border: 1px solid var(--line);
      background: var(--bg-surface);
    }

    .status-pill.is-healthy {
      background: var(--ok-bg);
      border-color: var(--ok-line);
      color: var(--ok-ink);
    }

    .status-pill.is-open {
      background: var(--danger-bg);
      border-color: var(--danger-line);
      color: var(--danger-ink);
    }

    /* Fault Injection & Detection Pipeline Strip */
    .control-strip {
      flex-shrink: 0;
      background: var(--bg-panel);
      border-bottom: 1px solid var(--line);
      padding: 8px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .control-group {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }

    .control-tag {
      font-size: 0.73rem;
      font-weight: 600;
      color: var(--ink-2);
      margin-right: 4px;
    }

    .pipeline-group {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 0.73rem;
      color: var(--ink-3);
      flex-wrap: wrap;
    }

    .pipe-node {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 8px;
      border-radius: 4px;
      border: 1px solid var(--line);
      background: var(--bg-canvas);
      color: var(--ink-3);
      font-weight: 500;
    }

    .pipe-node.is-ok { border-color: var(--ok-line); background: var(--ok-bg); color: var(--ok-ink); }
    .pipe-node.is-warn { border-color: var(--warn-line); background: var(--warn-bg); color: var(--warn-ink); }
    .pipe-node.is-danger { border-color: var(--danger-line); background: var(--danger-bg); color: var(--danger-ink); }
    .pipe-node.is-accent { border-color: var(--accent-line); background: var(--accent-bg); color: var(--accent-ink); }

    .notice-bar {
      flex-shrink: 0;
      padding: 5px 14px;
      background: var(--bg-canvas);
      border-bottom: 1px solid var(--line);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      font-size: 0.75rem;
      color: var(--ink-2);
    }

    .notice-bar.is-error { background: var(--danger-bg); color: var(--danger-ink); }
    .notice-bar.is-fault { background: var(--warn-bg); color: var(--warn-ink); }

    /* 3-Column Zero-Vacant-Space Grid */
    .grid-3 {
      flex: 1;
      min-height: 0;
      display: grid;
      grid-template-columns: 336px minmax(0, 1fr) 316px;
    }

    /* Column 1: Stream & KPI Matrix */
    .col-stream {
      background: var(--bg-panel);
      border-right: 1px solid var(--line);
      display: flex;
      flex-direction: column;
      min-height: 0;
    }

    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      border-bottom: 1px solid var(--line);
      flex-shrink: 0;
    }

    .kpi-cell {
      padding: 9px 12px;
      border-right: 1px solid var(--line);
      border-bottom: 1px solid var(--line);
    }

    .kpi-cell:nth-child(2n) { border-right: none; }
    .kpi-cell:nth-child(n+3) { border-bottom: none; }

    .kpi-k {
      font-size: 0.69rem;
      color: var(--ink-3);
      font-weight: 500;
    }

    .kpi-v {
      margin-top: 2px;
      font-size: 1.08rem;
      font-weight: 600;
      letter-spacing: -0.025em;
      color: var(--ink-1);
    }

    .kpi-v.is-danger { color: var(--danger-ink); }
    .kpi-v.is-ok { color: var(--ok-ink); }

    .stream-tabs {
      display: flex;
      align-items: center;
      padding: 0 10px;
      gap: 4px;
      border-bottom: 1px solid var(--line);
      flex-shrink: 0;
    }

    .tab-btn {
      position: relative;
      border: none;
      background: transparent;
      color: var(--ink-3);
      font-size: 0.77rem;
      font-weight: 500;
      padding: 8px 8px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      transition: color 130ms var(--ease);
    }

    .tab-btn:hover { color: var(--ink-1); }
    .tab-btn.is-active { color: var(--ink-1); }
    .tab-btn.is-active::after {
      content: "";
      position: absolute;
      left: 6px;
      right: 6px;
      bottom: 0;
      height: 2px;
      background: var(--accent-bright);
    }

    .tab-pill {
      font-family: var(--font-mono);
      font-size: 0.67rem;
      padding: 0 5px;
      border-radius: 999px;
      background: var(--bg-surface);
      border: 1px solid var(--line);
      color: var(--ink-2);
    }

    .stream-tools {
      padding: 7px 10px;
      border-bottom: 1px solid var(--line);
      background: var(--bg-canvas);
      display: flex;
      align-items: center;
      gap: 7px;
      flex-shrink: 0;
    }

    .seg {
      display: inline-flex;
      background: var(--bg-panel);
      border: 1px solid var(--line);
      border-radius: 5px;
      padding: 2px;
      gap: 2px;
      flex-shrink: 0;
    }

    .seg-btn {
      border: none;
      background: transparent;
      color: var(--ink-3);
      font-size: 0.7rem;
      font-weight: 500;
      padding: 3px 6px;
      border-radius: 3px;
      cursor: pointer;
    }

    .seg-btn:hover { color: var(--ink-1); }
    .seg-btn.is-active { background: var(--bg-elevated); color: var(--ink-1); }

    .search-box {
      position: relative;
      flex: 1;
      min-width: 0;
    }

    .search-box svg {
      position: absolute;
      left: 7px;
      top: 50%;
      transform: translateY(-50%);
      color: var(--ink-3);
      pointer-events: none;
    }

    .search-input {
      width: 100%;
      height: 26px;
      padding: 0 8px 0 24px;
      border-radius: 5px;
      border: 1px solid var(--line);
      background: var(--bg-panel);
      color: var(--ink-1);
      font-size: 0.75rem;
    }

    .search-input::placeholder { color: var(--ink-3); }
    .search-input:focus { outline: none; border-color: var(--accent-bright); }

    .stream-list {
      flex: 1;
      overflow-y: auto;
      min-height: 0;
    }

    .stream-row {
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: 4px;
      padding: 10px 12px;
      border: none;
      border-bottom: 1px solid var(--line);
      background: transparent;
      text-align: left;
      cursor: pointer;
      transition: background 110ms var(--ease);
    }

    .stream-row:hover { background: var(--bg-hover); }
    .stream-row.is-selected {
      background: var(--bg-active);
      box-shadow: inset 2px 0 0 var(--accent-bright);
    }

    .row-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      width: 100%;
    }

    .row-id {
      display: flex;
      align-items: center;
      gap: 6px;
      font-weight: 600;
      font-size: 0.81rem;
      color: var(--ink-1);
    }

    .row-err {
      font-family: var(--font-mono);
      font-size: 0.72rem;
      color: var(--ink-2);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      width: 100%;
    }

    .row-meta {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 0.7rem;
      color: var(--ink-3);
    }

    /* Stream Footer Diagnostics (eliminates bottom void when list is short) */
    .stream-footer {
      flex-shrink: 0;
      border-top: 1px solid var(--line);
      background: var(--bg-canvas);
      padding: 10px 12px;
      display: flex;
      flex-direction: column;
      gap: 7px;
      font-size: 0.72rem;
    }

    .dist-bar {
      height: 5px;
      border-radius: 999px;
      background: var(--bg-elevated);
      overflow: hidden;
      display: flex;
      gap: 1px;
    }

    .dist-seg-ok { background: var(--ok); }
    .dist-seg-run { background: var(--accent-bright); }
    .dist-seg-warn { background: var(--warn); }
    .dist-seg-fail { background: var(--danger); }

    .stream-footer-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      color: var(--ink-3);
    }

    /* Badges */
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      padding: 1px 6px;
      border-radius: 4px;
      font-size: 0.67rem;
      font-weight: 600;
      letter-spacing: 0.02em;
      border: 1px solid transparent;
      white-space: nowrap;
    }

    .badge-open, .badge-failed, .badge-offline {
      background: var(--danger-bg);
      color: var(--danger-ink);
      border-color: var(--danger-line);
    }

    .badge-resolved, .badge-completed, .badge-normal {
      background: var(--ok-bg);
      color: var(--ok-ink);
      border-color: var(--ok-line);
    }

    .badge-pending, .badge-slow {
      background: var(--warn-bg);
      color: var(--warn-ink);
      border-color: var(--warn-line);
    }

    .badge-running {
      background: var(--accent-bg);
      color: var(--accent-ink);
      border-color: var(--accent-line);
    }

    .badge-neutral {
      background: var(--bg-elevated);
      color: var(--ink-2);
      border-color: var(--line);
    }

    /* Column 2: Main Forensics & AI Report Stage (Full width, zero vacant margin) */
    .col-stage {
      background: var(--bg-canvas);
      overflow-y: auto;
      min-height: 0;
      display: flex;
      flex-direction: column;
    }

    .stage-inner {
      padding: 16px 18px 24px;
      width: 100%;
      display: flex;
      flex-direction: column;
      gap: 14px;
      flex: 1;
    }

    .stage-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      padding-bottom: 12px;
      border-bottom: 1px solid var(--line);
    }

    .stage-title {
      margin: 0;
      font-size: 1.18rem;
      font-weight: 600;
      letter-spacing: -0.025em;
      display: flex;
      align-items: center;
      gap: 9px;
      flex-wrap: wrap;
    }

    .stage-sub {
      margin-top: 3px;
      font-size: 0.78rem;
      color: var(--ink-3);
      display: flex;
      align-items: center;
      gap: 7px;
      flex-wrap: wrap;
    }

    .fact-matrix {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--bg-panel);
      box-shadow: var(--inset-highlight);
      overflow: hidden;
    }

    .fact-cell {
      padding: 9px 12px;
      border-right: 1px solid var(--line);
      min-width: 0;
    }

    .fact-cell:last-child { border-right: none; }
    .fact-k { font-size: 0.69rem; color: var(--ink-3); font-weight: 500; }
    .fact-v { margin-top: 2px; font-size: 0.8rem; font-weight: 600; color: var(--ink-1); word-break: break-word; }

    .error-frame {
      border: 1px solid var(--danger-line);
      background: var(--danger-bg);
      border-radius: 6px;
      padding: 9px 12px;
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
    }

    .error-text {
      font-family: var(--font-mono);
      font-size: 0.78rem;
      color: var(--danger-ink);
      word-break: break-word;
      line-height: 1.45;
    }

    /* AI Report Panel fills stage seamlessly */
    .report-panel {
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--bg-panel);
      box-shadow: var(--inset-highlight);
      overflow: hidden;
      display: flex;
      flex-direction: column;
    }

    .report-bar {
      padding: 9px 12px;
      background: var(--bg-surface);
      border-bottom: 1px solid var(--line);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
    }

    .report-bar-left {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      font-size: 0.8rem;
      font-weight: 600;
    }

    .report-bar-right {
      display: flex;
      align-items: center;
      gap: 6px;
    }

    .report-body {
      padding: 16px 18px;
      color: var(--ink-2);
      font-size: 0.86rem;
      line-height: 1.62;
      width: 100%;
    }

    .report-body h1,
    .report-body h2,
    .report-body h3 {
      color: var(--ink-1);
      font-weight: 600;
      letter-spacing: -0.02em;
      margin: 18px 0 6px;
      line-height: 1.3;
    }

    .report-body h1:first-child,
    .report-body h2:first-child,
    .report-body h3:first-child { margin-top: 0; }
    .report-body h1 { font-size: 1.04rem; }
    .report-body h2 { font-size: 0.94rem; }
    .report-body h3 { font-size: 0.87rem; }
    .report-body p { margin: 5px 0 9px; }
    .report-body ul, .report-body ol { margin: 5px 0 11px; padding-left: 20px; }
    .report-body li { margin: 3px 0; }
    .report-body strong { color: var(--ink-1); font-weight: 600; }

    .report-body code {
      font-family: var(--font-mono);
      font-size: 0.81em;
      background: var(--bg-elevated);
      border: 1px solid var(--line);
      padding: 1px 5px;
      border-radius: 4px;
      color: var(--ink-1);
    }

    .report-body pre {
      background: var(--bg-code);
      border: 1px solid var(--line);
      color: #e2e8f0;
      border-radius: 5px;
      padding: 11px 13px;
      overflow-x: auto;
      font-family: var(--font-mono);
      font-size: 0.77rem;
      line-height: 1.5;
      margin: 8px 0;
    }

    .report-body pre code {
      background: transparent;
      border: none;
      padding: 0;
      color: inherit;
      font-size: inherit;
    }

    .report-body blockquote {
      margin: 8px 0;
      padding: 6px 12px;
      border-left: 2px solid var(--accent-bright);
      background: var(--bg-surface);
      color: var(--ink-2);
    }

    .report-body table {
      width: 100%;
      border-collapse: collapse;
      margin: 8px 0 12px;
      font-size: 0.78rem;
    }

    .report-body th, .report-body td {
      border: 1px solid var(--line);
      padding: 6px 9px;
      text-align: left;
      vertical-align: top;
    }

    .report-body th {
      background: var(--bg-surface);
      color: var(--ink-1);
      font-weight: 600;
    }

    .raw-md {
      margin: 0;
      padding: 14px 16px;
      background: var(--bg-code);
      color: #dbe3ef;
      font-family: var(--font-mono);
      font-size: 0.76rem;
      line-height: 1.52;
      white-space: pre-wrap;
      word-break: break-word;
      overflow-x: auto;
    }

    /* Scenario Grid when 0 incidents exist */
    .scenario-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }

    .scenario-tile {
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--bg-panel);
      padding: 13px 14px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 10px;
    }

    .scenario-tile-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-weight: 600;
      font-size: 0.86rem;
    }

    .scenario-tile-desc {
      font-size: 0.77rem;
      color: var(--ink-2);
      line-height: 1.45;
    }

    .scenario-sig {
      font-family: var(--font-mono);
      font-size: 0.71rem;
      color: var(--ink-3);
      background: var(--bg-canvas);
      border: 1px solid var(--line);
      border-radius: 4px;
      padding: 6px 8px;
      word-break: break-word;
    }

    /* Column 3: Right Forensics Rail (Lifecycle + Live Probe + Session Log) */
    .col-rail {
      background: var(--bg-panel);
      border-left: 1px solid var(--line);
      display: flex;
      flex-direction: column;
      min-height: 0;
      overflow-y: auto;
    }

    .rail-section {
      padding: 12px 14px;
      border-bottom: 1px solid var(--line);
      display: flex;
      flex-direction: column;
      gap: 9px;
    }

    .rail-section:last-child {
      border-bottom: none;
      flex: 1;
    }

    .rail-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }

    .rail-title {
      margin: 0;
      font-size: 0.78rem;
      font-weight: 600;
      color: var(--ink-1);
      letter-spacing: -0.01em;
    }

    .tl-item {
      display: grid;
      grid-template-columns: 14px minmax(0, 1fr);
      gap: 8px;
      padding-bottom: 10px;
    }

    .tl-item:last-child { padding-bottom: 0; }
    .tl-rail { display: flex; flex-direction: column; align-items: center; }
    .tl-line { width: 1px; flex: 1; background: var(--line-strong); margin-top: 4px; }
    .tl-item:last-child .tl-line { display: none; }
    .tl-title { font-size: 0.76rem; font-weight: 600; color: var(--ink-1); line-height: 1.3; }
    .tl-time { font-size: 0.69rem; color: var(--ink-3); margin-top: 1px; }
    .tl-desc { font-size: 0.72rem; color: var(--ink-2); margin-top: 2px; line-height: 1.38; }

    .probe-box {
      border: 1px solid var(--line);
      border-radius: 5px;
      background: var(--bg-canvas);
      padding: 8px 10px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .probe-json {
      margin: 0;
      font-family: var(--font-mono);
      font-size: 0.7rem;
      color: var(--ink-2);
      white-space: pre-wrap;
      word-break: break-word;
      line-height: 1.4;
    }

    .event-item {
      padding: 6px 0;
      border-bottom: 1px solid var(--line);
      display: flex;
      flex-direction: column;
      gap: 3px;
    }

    .event-item:last-child { border-bottom: none; }

    .event-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }

    .event-msg {
      font-size: 0.72rem;
      color: var(--ink-2);
      line-height: 1.35;
      word-break: break-word;
    }

    /* Command Palette */
    dialog.cmd-dialog {
      border: 1px solid var(--line-strong);
      border-radius: 8px;
      background: var(--bg-panel);
      color: var(--ink-1);
      padding: 0;
      width: min(560px, calc(100vw - 24px));
      box-shadow: var(--shadow-overlay);
      overflow: hidden;
    }

    dialog.cmd-dialog::backdrop {
      background: rgba(0, 0, 0, 0.58);
      backdrop-filter: blur(2px);
    }

    .cmd-input-row {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 11px 14px;
      border-bottom: 1px solid var(--line);
    }

    .cmd-input {
      flex: 1;
      border: none;
      background: transparent;
      color: var(--ink-1);
      font-size: 0.88rem;
      outline: none;
    }

    .cmd-input::placeholder { color: var(--ink-3); }
    .cmd-results { max-height: 360px; overflow-y: auto; padding: 6px; }

    .cmd-item {
      width: 100%;
      border: none;
      background: transparent;
      color: var(--ink-1);
      padding: 8px 10px;
      border-radius: 5px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      cursor: pointer;
      text-align: left;
      font-size: 0.8rem;
    }

    .cmd-item:hover { background: var(--bg-hover); }
    .cmd-item-hint { font-size: 0.7rem; color: var(--ink-3); }

    .empty-inline {
      padding: 22px 14px;
      text-align: center;
      color: var(--ink-3);
      font-size: 0.78rem;
    }

    /* Responsive Breakpoints */
    @media (max-width: 1220px) {
      .grid-3 {
        grid-template-columns: 320px minmax(0, 1fr);
      }
      .col-rail {
        grid-column: 1 / -1;
        border-left: none;
        border-top: 1px solid var(--line);
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
      }
      .rail-section {
        border-bottom: none;
        border-right: 1px solid var(--line);
      }
      .rail-section:last-child { border-right: none; }
    }

    @media (max-width: 900px) {
      .cockpit {
        height: auto;
        min-height: 100vh;
        overflow: visible;
      }
      .grid-3 {
        grid-template-columns: 1fr;
      }
      .col-stream {
        border-right: none;
        border-bottom: 1px solid var(--line);
      }
      .stream-list {
        max-height: 320px;
      }
      .col-rail {
        grid-template-columns: 1fr;
      }
      .rail-section {
        border-right: none;
        border-bottom: 1px solid var(--line);
      }
      .cmd-btn { min-width: auto; }
      .cmd-label { display: none; }
      .scenario-grid { grid-template-columns: 1fr; }
    }

    @media (max-width: 600px) {
      .topbar { height: auto; padding: 8px 12px; flex-wrap: wrap; }
      .endpoint-chip { display: none; }
      .control-strip, .notice-bar { padding: 8px 12px; }
      .stage-inner { padding: 12px; }
      .fact-matrix { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .fact-cell:nth-child(2n) { border-right: none; }
      .fact-cell:nth-child(-n+2) { border-bottom: 1px solid var(--line); }
    }
  </style>
</head>
<body>
  <div class="cockpit">
    <!-- Top Command Bar -->
    <header class="topbar">
      <div class="topbar-left">
        <div class="brand">
          <span class="brand-icon" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline>
            </svg>
          </span>
          <span>IncidentDNA</span>
        </div>

        <div class="endpoint-chip" title="Live telemetry from monitored Order Service">
          <span class="osc-wrap" aria-hidden="true">
            <svg width="66" height="14" viewBox="0 0 66 14">
              <path id="osc-path" class="osc-path osc-animate" stroke="var(--ok)" d="M0 7 L6 7 L8 2 L11 12 L14 7 L22 7 L28 7 L30 2 L33 12 L36 7 L44 7 L50 7 L52 2 L55 12 L58 7 L66 7" />
            </svg>
          </span>
          <span class="mono">localhost:8001/health</span>
          <span class="badge badge-neutral mono" id="top-sim-mode">—</span>
        </div>
      </div>

      <button class="cmd-btn" onclick="openCmdPalette()" title="Command palette (Ctrl+K)">
        <span style="display:inline-flex;align-items:center;gap:6px;">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
          <span class="cmd-label">Invoke event or jump to incident...</span>
        </span>
        <span class="kbd">Ctrl K</span>
      </button>

      <div class="topbar-right">
        <button class="btn btn-ghost btn-xs" id="poll-btn" onclick="togglePolling()" title="Pause or resume 3s sync">
          <span class="dot dot-ok pulsing" id="poll-dot"></span>
          <span id="poll-text">3s</span>
          <span class="mono" id="sync-clock" style="color:var(--ink-3);">—</span>
        </button>

        <button class="btn btn-ghost btn-xs" id="refresh-btn" onclick="refreshAll(true)" title="Sync now">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"></polyline><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg>
        </button>

        <button class="btn btn-ghost btn-xs" onclick="toggleTheme()" title="Switch Obsidian / Porcelain theme">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"></path></svg>
          <span id="theme-label">Porcelain</span>
        </button>

        <div class="status-pill is-healthy" id="overall-pill">
          <span class="dot dot-ok"></span>
          <span>HEALTHY</span>
        </div>
      </div>
    </header>

    <!-- Event / Fault Invocation Deck -->
    <section class="control-strip" aria-label="Invoke events and incidents">
      <div class="control-group">
        <span class="control-tag">Invoke Event</span>
        <button class="btn btn-fault" data-sim-btn="db_down" onclick="triggerScenario('db_down')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"></ellipse><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"></path></svg>
          <span>DB Down · 503</span>
        </button>
        <button class="btn btn-fault" data-sim-btn="bug_500" onclick="triggerScenario('bug_500')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>
          <span>Bug 500 · KeyError</span>
        </button>
        <button class="btn btn-warn" data-sim-btn="slow" onclick="triggerScenario('slow')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>
          <span>Slow · 2.6s</span>
        </button>
        <button class="btn btn-ok" data-sim-btn="normal" onclick="triggerScenario('normal')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>
          <span>Restore · 200</span>
        </button>
        <button class="btn btn-chaos" id="chaos-btn" onclick="toggleChaos()">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>
          <span id="chaos-btn-label">Auto-Chaos</span>
        </button>
        <button class="btn btn-ghost" id="probe-btn" onclick="runHealthProbe()">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>
          <span>Ping /health</span>
        </button>
      </div>

      <div class="pipeline-group" aria-label="Detection pipeline">
        <span class="pipe-node" id="pipe-1">1. Service</span>
        <span aria-hidden="true">→</span>
        <span class="pipe-node" id="pipe-2">2. Monitor (3× fail)</span>
        <span aria-hidden="true">→</span>
        <span class="pipe-node" id="pipe-3">3. AI Agent</span>
      </div>
    </section>

    <div class="notice-bar" id="feedback-bar" aria-live="polite">
      <span>Connecting to target application at <span class="mono">localhost:8001</span>...</span>
      <span class="mono" style="color:var(--ink-3);">/api/incidents · 3s sync</span>
    </div>

    <!-- 3-Column Dense Workbench -->
    <div class="grid-3">
      <!-- Column 1: Telemetry & Stream -->
      <aside class="col-stream" aria-label="Metrics and incident stream">
        <div class="kpi-grid">
          <div class="kpi-cell">
            <div class="kpi-k">Open Incidents</div>
            <div class="kpi-v" id="stat-open">0</div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-k">Recent Incidents</div>
            <div class="kpi-v" id="stat-total">0</div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-k">Completed Reports</div>
            <div class="kpi-v" id="stat-jobs">0</div>
          </div>
          <div class="kpi-cell">
            <div class="kpi-k">Target Mode</div>
            <div class="kpi-v mono" id="stat-mode" style="font-size:0.92rem;">—</div>
          </div>
        </div>

        <div class="stream-tabs" role="tablist">
          <button class="tab-btn is-active" data-tab="incidents" onclick="setStreamTab('incidents')">
            <span>Incidents</span>
            <span class="tab-pill" id="tab-inc-count">0</span>
          </button>
          <button class="tab-btn" data-tab="jobs" onclick="setStreamTab('jobs')">
            <span>Jobs</span>
            <span class="tab-pill" id="tab-job-count">0</span>
          </button>
        </div>

        <div class="stream-tools">
          <div class="seg" id="filter-seg">
            <button class="seg-btn is-active" data-filter="ALL" onclick="setFilter('ALL')">All</button>
            <button class="seg-btn" data-filter="OPEN" onclick="setFilter('OPEN')">Open</button>
            <button class="seg-btn" data-filter="RESOLVED" onclick="setFilter('RESOLVED')">Resolved</button>
          </div>
          <div class="search-box">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
            <input type="search" class="search-input" id="stream-search" placeholder="Filter ( / )" oninput="onStreamSearch(this.value)" />
          </div>
        </div>

        <div class="stream-list" id="stream-list"></div>

        <div class="stream-footer" id="stream-footer">
          <div class="stream-footer-row">
            <span>Job Distribution</span>
            <span class="mono" id="dist-summary">0 jobs</span>
          </div>
          <div class="dist-bar" id="dist-bar"></div>
          <div class="stream-footer-row mono" style="font-size:0.68rem;">
            <span>Monitor: 5s / 3 fails</span>
            <span>Worker: 2s queue</span>
          </div>
        </div>
      </aside>

      <!-- Column 2: Main Forensics & AI Report Stage -->
      <main class="col-stage" aria-label="Incident details and root-cause report">
        <div class="stage-inner" id="stage-inner"></div>
      </main>

      <!-- Column 3: Forensics Rail (Lifecycle + Live Probe + Session Log) -->
      <aside class="col-rail" aria-label="Lifecycle, live probe, and session log">
        <section class="rail-section">
          <div class="rail-head">
            <h2 class="rail-title">Incident Lifecycle</h2>
            <span class="mono" style="font-size:0.7rem;color:var(--ink-3);" id="tl-inc-id">—</span>
          </div>
          <div id="rail-timeline"></div>
        </section>

        <section class="rail-section">
          <div class="rail-head">
            <h2 class="rail-title">Live Health Probe</h2>
            <button class="btn btn-ghost btn-xs" onclick="runHealthProbe()">Ping</button>
          </div>
          <div id="rail-probe"></div>
        </section>

        <section class="rail-section">
          <div class="rail-head">
            <h2 class="rail-title">Session Event Log</h2>
            <span class="mono" style="font-size:0.7rem;color:var(--ink-3);" id="evt-count-lbl">0</span>
          </div>
          <div id="rail-events"></div>
        </section>
      </aside>
    </div>
  </div>

  <!-- Command Palette -->
  <dialog class="cmd-dialog" id="cmd-dialog" onclick="if (event.target === this) closeCmdPalette()">
    <div class="cmd-input-row">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
      <input type="text" class="cmd-input" id="cmd-input" placeholder="Invoke fault mode, ping /health, or jump to incident..." oninput="renderCmdResults()" />
      <span class="kbd">ESC</span>
    </div>
    <div class="cmd-results" id="cmd-results"></div>
  </dialog>

  <script>
    const state = {
      theme: localStorage.getItem("idna_theme_v2") || "obsidian",
      streamTab: "incidents",
      filter: "ALL",
      search: "",
      incidentsData: null,
      lastIncidentsRaw: "",
      simData: { reachable: false, mode: "unknown", auto_chaos: false, target_url: "localhost:8001/health" },
      lastSimRaw: "",
      selectedIncidentId: null,
      expandedJobs: new Set(),
      rawReportJobs: new Set(),
      initialized: false,
      pollingActive: true,
      simBusy: false,
      lastFeedback: null,
      lastFeedbackError: false,
      lastProbe: null,
      sessionEvents: [],
    };

    document.documentElement.setAttribute("data-theme", state.theme);
    document.getElementById("theme-label").textContent = state.theme === "obsidian" ? "Porcelain" : "Obsidian";

    function toggleTheme() {
      state.theme = state.theme === "obsidian" ? "porcelain" : "obsidian";
      localStorage.setItem("idna_theme_v2", state.theme);
      document.documentElement.setAttribute("data-theme", state.theme);
      document.getElementById("theme-label").textContent = state.theme === "obsidian" ? "Porcelain" : "Obsidian";
    }

    function esc(str) {
      return String(str ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
    }

    function fmtTime(iso) {
      if (!iso) return "—";
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return "—";
      return d.toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
    }

    function fmtRelative(iso) {
      if (!iso) return "";
      const diff = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
      if (Number.isNaN(diff) || diff < 0) return "";
      if (diff < 60) return `${diff}s ago`;
      const m = Math.floor(diff / 60);
      if (m < 60) return `${m}m ago`;
      const h = Math.floor(m / 60);
      if (h < 24) return `${h}h ago`;
      return `${Math.floor(h / 24)}d ago`;
    }

    function fmtDuration(startIso, endIso) {
      if (!startIso || !endIso) return "—";
      const ms = new Date(endIso).getTime() - new Date(startIso).getTime();
      if (Number.isNaN(ms) || ms < 0) return "—";
      const s = Math.round(ms / 1000);
      if (s < 60) return `${s}s`;
      const m = Math.floor(s / 60);
      if (m < 60) return `${m}m ${s % 60}s`;
      return `${Math.floor(m / 60)}h ${m % 60}m`;
    }

    function renderMarkdown(md) {
      const lines = esc(md || "").split(/\r?\n/);
      let html = "";
      let inUl = false;
      let inOl = false;
      let inTable = false;
      let tableHeadDone = false;
      let inCode = false;
      let codeLines = [];

      const closeLists = () => {
        if (inUl) { html += "</ul>"; inUl = false; }
        if (inOl) { html += "</ol>"; inOl = false; }
      };
      const closeTable = () => {
        if (inTable) { html += "</table>"; inTable = false; tableHeadDone = false; }
      };

      const inlineFmt = (s) => s
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+?)\*/g, "<em>$1</em>");

      for (const raw of lines) {
        const trimmed = raw.trim();

        if (trimmed.startsWith("```")) {
          closeLists();
          closeTable();
          if (!inCode) {
            inCode = true;
            codeLines = [];
          } else {
            html += `<pre><code>${codeLines.join("\n")}</code></pre>`;
            inCode = false;
            codeLines = [];
          }
          continue;
        }
        if (inCode) {
          codeLines.push(raw);
          continue;
        }

        if (trimmed.startsWith("|") && trimmed.endsWith("|")) {
          closeLists();
          const cells = trimmed.slice(1, -1).split("|").map(c => c.trim());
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
        } else {
          closeTable();
        }

        if (trimmed.startsWith("### ")) {
          closeLists();
          html += `<h3>${inlineFmt(trimmed.slice(4))}</h3>`;
        } else if (trimmed.startsWith("## ")) {
          closeLists();
          html += `<h2>${inlineFmt(trimmed.slice(3))}</h2>`;
        } else if (trimmed.startsWith("# ")) {
          closeLists();
          html += `<h1>${inlineFmt(trimmed.slice(2))}</h1>`;
        } else if (trimmed.startsWith("&gt; ")) {
          closeLists();
          html += `<blockquote>${inlineFmt(trimmed.slice(5))}</blockquote>`;
        } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
          if (inOl) { html += "</ol>"; inOl = false; }
          if (!inUl) { html += "<ul>"; inUl = true; }
          html += `<li>${inlineFmt(trimmed.slice(2))}</li>`;
        } else if (/^\d+\.\s+/.test(trimmed)) {
          if (inUl) { html += "</ul>"; inUl = false; }
          if (!inOl) { html += "<ol>"; inOl = true; }
          html += `<li>${inlineFmt(trimmed.replace(/^\d+\.\s+/, ""))}</li>`;
        } else if (trimmed === "---" || trimmed === "***") {
          closeLists();
          html += "<hr style='border:none;border-top:1px solid var(--line);margin:10px 0;'>";
        } else if (trimmed === "") {
          closeLists();
        } else {
          closeLists();
          html += `<p>${inlineFmt(trimmed)}</p>`;
        }
      }

      if (inCode) html += `<pre><code>${codeLines.join("\n")}</code></pre>`;
      closeLists();
      closeTable();
      return html;
    }

    /* Stream & Selection */
    function setStreamTab(tab) {
      state.streamTab = tab;
      document.querySelectorAll(".tab-btn[data-tab]").forEach(btn => {
        btn.classList.toggle("is-active", btn.dataset.tab === tab);
      });
      document.getElementById("filter-seg").style.display = tab === "incidents" ? "inline-flex" : "none";
      renderStream();
    }

    function setFilter(f) {
      state.filter = f;
      document.querySelectorAll("#filter-seg .seg-btn").forEach(btn => {
        btn.classList.toggle("is-active", btn.dataset.filter === f);
      });
      renderStream();
    }

    function onStreamSearch(val) {
      state.search = val.trim().toLowerCase();
      renderStream();
    }

    function selectIncident(id) {
      state.selectedIncidentId = id;
      const inc = (state.incidentsData?.incidents || []).find(i => i.id === id);
      if (inc && inc.jobs.length > 0) state.expandedJobs.add(inc.jobs[0].id);
      renderStream();
      renderStage();
      renderRail();
    }

    function toggleJob(jobId) {
      if (state.expandedJobs.has(jobId)) state.expandedJobs.delete(jobId);
      else state.expandedJobs.add(jobId);
      renderStage();
    }

    function toggleRawReport(jobId, ev) {
      if (ev) ev.stopPropagation();
      if (state.rawReportJobs.has(jobId)) state.rawReportJobs.delete(jobId);
      else state.rawReportJobs.add(jobId);
      state.expandedJobs.add(jobId);
      renderStage();
    }

    async function copyText(text, btnId) {
      try {
        await navigator.clipboard.writeText(text);
        const btn = document.getElementById(btnId);
        if (btn) {
          const orig = btn.textContent;
          btn.textContent = "Copied";
          setTimeout(() => { btn.textContent = orig; }, 1200);
        }
      } catch (_) {}
    }

    function copyReport(jobId, ev) {
      if (ev) ev.stopPropagation();
      const inc = (state.incidentsData?.incidents || []).find(i => i.id === state.selectedIncidentId);
      const job = inc?.jobs?.find(j => j.id === jobId);
      if (job?.report) copyText(job.report, `copy-rep-${jobId}`);
    }

    function copyError() {
      const inc = (state.incidentsData?.incidents || []).find(i => i.id === state.selectedIncidentId);
      if (inc?.error) copyText(inc.error, "copy-err-btn");
    }

    /* Data Fetching */
    async function loadIncidents() {
      const res = await fetch("/api/incidents");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const raw = await res.text();
      document.getElementById("sync-clock").textContent = new Date().toLocaleTimeString([], {
        hour: "2-digit", minute: "2-digit", second: "2-digit"
      });
      if (raw === state.lastIncidentsRaw) return false;
      state.lastIncidentsRaw = raw;
      const data = JSON.parse(raw);
      state.incidentsData = data;

      if (!state.initialized && data.incidents.length > 0) {
        state.selectedIncidentId = data.incidents[0].id;
        if (data.incidents[0].jobs.length > 0) {
          state.expandedJobs.add(data.incidents[0].jobs[0].id);
        }
        state.initialized = true;
      } else if (
        data.incidents.length > 0 &&
        !data.incidents.some(i => i.id === state.selectedIncidentId)
      ) {
        state.selectedIncidentId = data.incidents[0].id;
      }
      return true;
    }

    async function loadSimulator(force = false) {
      const res = await fetch("/api/simulator/status");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const raw = await res.text();
      if (!force && raw === state.lastSimRaw) return false;
      state.lastSimRaw = raw;
      state.simData = JSON.parse(raw);
      return true;
    }

    async function refreshAll(manual = false) {
      const icon = document.querySelector("#refresh-btn svg");
      if (manual && icon) icon.classList.add("spin");
      try {
        const [a, b] = await Promise.all([loadIncidents(), loadSimulator(manual)]);
        if (a || b || manual) renderAll();
      } catch (_) {
        document.getElementById("sync-clock").textContent = "err";
      } finally {
        if (manual && icon) setTimeout(() => icon.classList.remove("spin"), 240);
      }
    }

    function togglePolling() {
      state.pollingActive = !state.pollingActive;
      const dot = document.getElementById("poll-dot");
      const text = document.getElementById("poll-text");
      if (state.pollingActive) {
        dot.className = "dot dot-ok pulsing";
        text.textContent = "3s";
        refreshAll(true);
      } else {
        dot.className = "dot dot-muted";
        text.textContent = "Paused";
      }
    }

    /* Simulator Actions */
    async function triggerScenario(mode) {
      if (state.simBusy) return;
      state.simBusy = true;
      state.lastFeedbackError = false;
      state.lastFeedback = `Dispatching "${mode}" to order-service...`;
      renderControls();
      renderBanner();

      try {
        const res = await fetch(`/api/simulator/${encodeURIComponent(mode)}`, { method: "POST" });
        const data = await res.json();
        if (!res.ok || data.ok === false) {
          state.lastFeedbackError = true;
          state.lastFeedback = data.error || `Request failed (${res.status})`;
        } else {
          state.lastFeedbackError = false;
          const msgMap = {
            db_down: "Injected db_down (HTTP 503). Monitor opens an incident after 3 consecutive failed checks (~15s).",
            bug_500: "Injected bug_500 (HTTP 500 KeyError). Monitor opens an incident after 3 consecutive failed checks (~15s).",
            slow: "Injected slow mode (2.6s latency, HTTP 200 degraded). Warning logged without opening an outage.",
            normal: "Restored healthy baseline (HTTP 200). Open incidents resolve on the next healthy probe.",
            auto_chaos_on: "Auto-chaos enabled — cycling db_down, normal, bug_500, and slow every 25s.",
            auto_chaos_off: "Auto-chaos disabled and service restored to normal.",
          };
          state.lastFeedback = msgMap[mode] || `Mode updated to ${mode}.`;
          state.sessionEvents.unshift({
            time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
            type: mode,
            detail: state.lastFeedback,
          });
          state.sessionEvents = state.sessionEvents.slice(0, 25);
        }
      } catch (_) {
        state.lastFeedbackError = true;
        state.lastFeedback = "Unable to reach IncidentDNA simulator proxy.";
      } finally {
        state.simBusy = false;
        await loadSimulator(true).catch(() => {});
        renderAll();
      }
    }

    function toggleChaos() {
      const next = state.simData?.auto_chaos ? "auto_chaos_off" : "auto_chaos_on";
      triggerScenario(next);
    }

    async function runHealthProbe() {
      const btn = document.getElementById("probe-btn");
      if (btn) btn.disabled = true;
      try {
        const res = await fetch("/api/simulator/probe");
        const probe = await res.json();
        state.lastProbe = {
          time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
          ...probe,
        };
        state.sessionEvents.unshift({
          time: state.lastProbe.time,
          type: probe.reachable ? `GET /health → ${probe.status_code}` : "GET /health → offline",
          detail: probe.reachable
            ? `Latency ${probe.latency_ms}ms · ${JSON.stringify(probe.body)}`
            : `Probe error: ${probe.error}`,
        });
        state.sessionEvents = state.sessionEvents.slice(0, 25);
        renderAll();
      } catch (_) {
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    /* Rendering */
    function renderTopAndKPI() {
      const data = state.incidentsData || {
        overall_status: "HEALTHY",
        open_incidents: 0,
        total_incidents: 0,
        completed_investigations: 0,
        incidents: [],
      };
      const isOpen = data.open_incidents > 0;
      const sim = state.simData;
      const reachable = Boolean(sim.reachable);

      const oscPath = document.getElementById("osc-path");
      const topSimMode = document.getElementById("top-sim-mode");
      if (!reachable) {
        oscPath.setAttribute("stroke", "var(--ink-3)");
        oscPath.classList.remove("osc-animate");
        oscPath.setAttribute("d", "M0 7 L66 7");
        topSimMode.className = "badge badge-offline mono";
        topSimMode.textContent = "offline";
      } else if (sim.mode === "normal") {
        oscPath.setAttribute("stroke", "var(--ok)");
        oscPath.classList.add("osc-animate");
        oscPath.setAttribute("d", "M0 7 L6 7 L8 2 L11 12 L14 7 L22 7 L28 7 L30 2 L33 12 L36 7 L44 7 L50 7 L52 2 L55 12 L58 7 L66 7");
        topSimMode.className = "badge badge-normal mono";
        topSimMode.textContent = "normal";
      } else if (sim.mode === "slow") {
        oscPath.setAttribute("stroke", "var(--warn)");
        oscPath.classList.add("osc-animate");
        oscPath.setAttribute("d", "M0 7 L7 7 L10 4 L14 10 L18 7 L25 7 L29 7 L32 4 L36 10 L40 7 L47 7 L51 7 L54 4 L58 10 L62 7 L66 7");
        topSimMode.className = "badge badge-slow mono";
        topSimMode.textContent = "slow";
      } else {
        oscPath.setAttribute("stroke", "var(--danger)");
        oscPath.classList.add("osc-animate");
        oscPath.setAttribute("d", "M0 7 L4 2 L8 12 L12 3 L16 11 L20 7 L24 7 L28 2 L32 12 L36 3 L40 11 L44 7 L48 7 L52 2 L56 12 L60 3 L64 11");
        topSimMode.className = "badge badge-open mono";
        topSimMode.textContent = sim.mode;
      }

      const pill = document.getElementById("overall-pill");
      pill.className = `status-pill ${isOpen ? "is-open" : "is-healthy"}`;
      pill.innerHTML = `<span class="dot ${isOpen ? "dot-danger pulsing" : "dot-ok"}"></span><span>${esc(data.overall_status)}</span>`;

      const statOpen = document.getElementById("stat-open");
      statOpen.textContent = data.open_incidents;
      statOpen.className = `kpi-v ${isOpen ? "is-danger" : "is-ok"}`;

      document.getElementById("stat-total").textContent = data.total_incidents;
      document.getElementById("stat-jobs").textContent = data.completed_investigations;

      const statMode = document.getElementById("stat-mode");
      statMode.textContent = reachable ? sim.mode : "offline";
      statMode.className = `kpi-v mono ${!reachable ? "is-danger" : (sim.mode === "normal" ? "is-ok" : "is-danger")}`;

      const allJobs = data.incidents.flatMap(i => i.jobs);
      document.getElementById("tab-inc-count").textContent = data.incidents.length;
      document.getElementById("tab-job-count").textContent = allJobs.length;

      // Footer distribution bar
      const completed = allJobs.filter(j => j.status === "COMPLETED").length;
      const running = allJobs.filter(j => j.status === "RUNNING").length;
      const pending = allJobs.filter(j => j.status === "PENDING").length;
      const failed = allJobs.filter(j => j.status === "FAILED").length;
      document.getElementById("dist-summary").textContent = `${completed} ok · ${running + pending} active · ${failed} fail`;
      const bar = document.getElementById("dist-bar");
      if (allJobs.length === 0) {
        bar.innerHTML = "";
      } else {
        const pct = (n) => ((n / allJobs.length) * 100).toFixed(1) + "%";
        bar.innerHTML = [
          completed ? `<span class="dist-seg-ok" style="width:${pct(completed)}"></span>` : "",
          running ? `<span class="dist-seg-run" style="width:${pct(running)}"></span>` : "",
          pending ? `<span class="dist-seg-warn" style="width:${pct(pending)}"></span>` : "",
          failed ? `<span class="dist-seg-fail" style="width:${pct(failed)}"></span>` : "",
        ].join("");
      }
    }

    function renderControls() {
      const sim = state.simData;
      const reachable = Boolean(sim.reachable);

      document.querySelectorAll("[data-sim-btn]").forEach(btn => {
        const m = btn.dataset.simBtn;
        btn.disabled = state.simBusy || !reachable;
        btn.classList.toggle("is-armed", reachable && sim.mode === m);
      });

      const chaosBtn = document.getElementById("chaos-btn");
      const chaosLabel = document.getElementById("chaos-btn-label");
      chaosBtn.disabled = state.simBusy || !reachable;
      chaosBtn.classList.toggle("is-armed", reachable && Boolean(sim.auto_chaos));
      chaosLabel.textContent = sim.auto_chaos ? "Chaos: On" : "Auto-Chaos";

      const probeBtn = document.getElementById("probe-btn");
      if (probeBtn) probeBtn.disabled = !reachable;

      const p1 = document.getElementById("pipe-1");
      const p2 = document.getElementById("pipe-2");
      const p3 = document.getElementById("pipe-3");
      const data = state.incidentsData;
      const openInc = data?.incidents?.find(i => i.status === "OPEN");
      const latestJob = openInc?.jobs?.[0] || data?.incidents?.[0]?.jobs?.[0];

      if (!reachable) {
        p1.className = "pipe-node is-danger";
        p1.textContent = "1. Target Offline";
      } else if (sim.mode === "db_down" || sim.mode === "bug_500") {
        p1.className = "pipe-node is-danger";
        p1.textContent = `1. Fault: ${sim.mode}`;
      } else if (sim.mode === "slow") {
        p1.className = "pipe-node is-warn";
        p1.textContent = "1. Slow: 2.6s";
      } else {
        p1.className = "pipe-node is-ok";
        p1.textContent = "1. Healthy: 200";
      }

      if (openInc) {
        p2.className = "pipe-node is-danger";
        p2.textContent = `2. Incident #${openInc.id} OPEN`;
      } else if (reachable && (sim.mode === "db_down" || sim.mode === "bug_500")) {
        p2.className = "pipe-node is-warn";
        p2.textContent = "2. Probing (3× ~15s)";
      } else {
        p2.className = "pipe-node";
        p2.textContent = "2. Monitor (3× fail)";
      }

      if (latestJob && (latestJob.status === "PENDING" || latestJob.status === "RUNNING")) {
        p3.className = "pipe-node is-accent";
        p3.textContent = `3. Job #${latestJob.id} ${latestJob.status}`;
      } else if (latestJob && latestJob.status === "COMPLETED") {
        p3.className = "pipe-node is-ok";
        p3.textContent = `3. Report #${latestJob.id} Ready`;
      } else {
        p3.className = "pipe-node";
        p3.textContent = "3. AI Agent";
      }
    }

    function renderBanner() {
      const bar = document.getElementById("feedback-bar");
      const sim = state.simData;
      const openCount = state.incidentsData?.open_incidents || 0;

      let cls = "notice-bar";
      let left = "";
      let right = "";

      if (state.lastFeedbackError && state.lastFeedback) {
        cls += " is-error";
        left = `<span>${esc(state.lastFeedback)}</span>`;
      } else if (!sim.reachable) {
        cls += " is-error";
        left = `<span>Target <span class="mono">localhost:8001</span> is offline. Run <span class="mono">uvicorn test_app:app --port 8001</span> to invoke fault scenarios.</span>`;
        right = `<button class="btn btn-xs" onclick="refreshAll(true)">Retry</button>`;
      } else if (state.lastFeedback) {
        if (sim.mode === "db_down" || sim.mode === "bug_500") cls += " is-fault";
        left = `<span>${esc(state.lastFeedback)}</span>`;
      } else if (sim.mode === "db_down" || sim.mode === "bug_500") {
        cls += " is-fault";
        left = openCount > 0
          ? `<span>Fault <span class="mono">${esc(sim.mode)}</span> active — ${openCount} open incident tracked.</span>`
          : `<span>Fault <span class="mono">${esc(sim.mode)}</span> active — awaiting 3 failed monitor probes (~15s).</span>`;
      } else {
        left = `<span>Connected to <span class="mono">${esc(sim.service || "order-service")}</span> · mode <span class="mono">${esc(sim.mode)}</span>${sim.auto_chaos ? " · auto-chaos active" : ""}</span>`;
      }

      if (!right) {
        right = `<span class="mono" style="color:var(--ink-3);">/api/incidents · 3s poll</span>`;
      }

      bar.className = cls;
      bar.innerHTML = `${left}${right}`;
    }

    function renderStream() {
      const el = document.getElementById("stream-list");
      const incidents = state.incidentsData?.incidents || [];

      if (state.streamTab === "jobs") {
        const jobs = [];
        for (const inc of incidents) {
          for (const j of inc.jobs) jobs.push({ inc, j });
        }
        jobs.sort((a, b) => b.j.id - a.j.id);

        const filtered = jobs.filter(({ inc, j }) => {
          if (!state.search) return true;
          return [String(j.id), String(inc.id), j.status, inc.error, j.report || ""]
            .join(" ").toLowerCase().includes(state.search);
        });

        if (filtered.length === 0) {
          el.innerHTML = `<div class="empty-inline">No investigation jobs found.</div>`;
          return;
        }

        el.innerHTML = filtered.map(({ inc, j }) => {
          const isSel = inc.id === state.selectedIncidentId;
          const bClass = `badge-${j.status.toLowerCase()}`;
          return `
            <button class="stream-row ${isSel ? "is-selected" : ""}" onclick="selectIncident(${inc.id})">
              <div class="row-top">
                <span class="row-id"><span class="mono">Job #${j.id}</span><span style="color:var(--ink-3);font-weight:400;">· Inc #${inc.id}</span></span>
                <span class="badge ${bClass}">${esc(j.status)}</span>
              </div>
              <div class="row-err">${esc(inc.error)}</div>
              <div class="row-meta">
                <span class="tabular">${esc(fmtRelative(j.created_at) || fmtTime(j.created_at))}</span>
                <span class="mono">${esc(fmtDuration(j.created_at, j.completed_at))}</span>
              </div>
            </button>
          `;
        }).join("");
        return;
      }

      const filtered = incidents.filter(inc => {
        if (state.filter !== "ALL" && inc.status !== state.filter) return false;
        if (!state.search) return true;
        const hay = [
          String(inc.id),
          inc.application_name,
          inc.error,
          inc.status,
          ...inc.jobs.map(j => j.report || j.error_message || ""),
        ].join(" ").toLowerCase();
        return hay.includes(state.search);
      });

      if (incidents.length === 0) {
        el.innerHTML = `<div class="empty-inline">No incidents yet. Trigger a scenario from the deck to start monitoring.</div>`;
        return;
      }

      if (filtered.length === 0) {
        el.innerHTML = `<div class="empty-inline">No matching incidents. <button class="btn btn-xs" style="margin-left:6px;" onclick="clearStreamFilters()">Reset</button></div>`;
        return;
      }

      el.innerHTML = filtered.map(inc => {
        const isOpen = inc.status === "OPEN";
        const isSel = inc.id === state.selectedIncidentId;
        const topJob = inc.jobs[0];
        return `
          <button class="stream-row ${isSel ? "is-selected" : ""}" onclick="selectIncident(${inc.id})">
            <div class="row-top">
              <span class="row-id">
                <span class="dot ${isOpen ? "dot-danger pulsing" : "dot-ok"}"></span>
                <span class="mono">#${inc.id}</span>
                <span>${esc(inc.application_name)}</span>
              </span>
              <span class="badge ${isOpen ? "badge-open" : "badge-resolved"}">${esc(inc.status)}</span>
            </div>
            <div class="row-err">${esc(inc.error)}</div>
            <div class="row-meta">
              <span class="tabular" title="${esc(fmtTime(inc.detected_at))}">${esc(fmtRelative(inc.detected_at) || fmtTime(inc.detected_at))}</span>
              <span class="tabular">${inc.failure_count} fails · ${topJob ? `Job #${topJob.id} ${topJob.status}` : "no job"}</span>
            </div>
          </button>
        `;
      }).join("");
    }

    function clearStreamFilters() {
      state.filter = "ALL";
      state.search = "";
      document.getElementById("stream-search").value = "";
      document.querySelectorAll("#filter-seg .seg-btn").forEach(btn => {
        btn.classList.toggle("is-active", btn.dataset.filter === "ALL");
      });
      renderStream();
    }

    function renderStage() {
      const stage = document.getElementById("stage-inner");
      const inc = (state.incidentsData?.incidents || []).find(i => i.id === state.selectedIncidentId);

      if (!inc) {
        const reachable = Boolean(state.simData?.reachable);
        stage.innerHTML = `
          <div class="stage-head">
            <div>
              <h1 class="stage-title">Scenario Readiness &amp; Fault Launcher</h1>
              <div class="stage-sub">No incidents recorded in database — invoke any scenario below to observe live detection &amp; AI root-cause investigation.</div>
            </div>
          </div>

          <div class="scenario-grid">
            <div class="scenario-tile">
              <div>
                <div class="scenario-tile-head"><span>Database Pool Exhausted</span><span class="badge badge-open mono">HTTP 503</span></div>
                <div class="scenario-tile-desc" style="margin-top:5px;">Exhausts PostgreSQL connections on /health. Opens an incident after 3 consecutive monitor failures (~15s).</div>
              </div>
              <div class="scenario-sig">PostgreSQL connection pool exhausted: timeout after 3000ms (active=20/20)</div>
              <div><button class="btn btn-fault" ${reachable ? "" : "disabled"} onclick="triggerScenario('db_down')">Invoke DB Down</button></div>
            </div>

            <div class="scenario-tile">
              <div>
                <div class="scenario-tile-head"><span>Unhandled Runtime KeyError</span><span class="badge badge-open mono">HTTP 500</span></div>
                <div class="scenario-tile-desc" style="margin-top:5px;">Raises KeyError for missing STRIPE_WEBHOOK_SECRET in /health readiness check. Opens an incident after 3 probes.</div>
              </div>
              <div class="scenario-sig">KeyError: Missing STRIPE_WEBHOOK_SECRET in runtime config</div>
              <div><button class="btn btn-fault" ${reachable ? "" : "disabled"} onclick="triggerScenario('bug_500')">Invoke Bug 500</button></div>
            </div>

            <div class="scenario-tile">
              <div>
                <div class="scenario-tile-head"><span>High Latency Degradation</span><span class="badge badge-slow mono">HTTP 200 · 2.6s</span></div>
                <div class="scenario-tile-desc" style="margin-top:5px;">Injects a 2.6s query delay and warning log while returning HTTP 200 degraded.</div>
              </div>
              <div class="scenario-sig">High latency detected on order_items query: execution took 2600ms (threshold=2000ms)</div>
              <div><button class="btn btn-warn" ${reachable ? "" : "disabled"} onclick="triggerScenario('slow')">Invoke Slow Mode</button></div>
            </div>

            <div class="scenario-tile">
              <div>
                <div class="scenario-tile-head"><span>Autonomous Chaos Loop</span><span class="badge badge-running mono">25s CYCLE</span></div>
                <div class="scenario-tile-desc" style="margin-top:5px;">Cycles db_down → normal → bug_500 → normal → slow → normal every 25 seconds automatically.</div>
              </div>
              <div class="scenario-sig">POST /simulate/auto_chaos_on</div>
              <div><button class="btn btn-chaos" ${reachable ? "" : "disabled"} onclick="toggleChaos()">${state.simData?.auto_chaos ? "Stop Auto-Chaos" : "Start Auto-Chaos"}</button></div>
            </div>
          </div>
        `;
        return;
      }

      const isOpen = inc.status === "OPEN";
      const dur = inc.resolved_at ? fmtDuration(inc.detected_at, inc.resolved_at) : "Ongoing";

      const jobsHtml = inc.jobs.length === 0
        ? `<div class="report-panel"><div class="empty-inline">No investigation job queued for this incident yet.</div></div>`
        : inc.jobs.map(job => {
            const expanded = state.expandedJobs.has(job.id);
            const rawMode = state.rawReportJobs.has(job.id);
            const bClass = `badge-${job.status.toLowerCase()}`;
            let bodyHtml = "";

            if (job.report && expanded) {
              bodyHtml = rawMode
                ? `<pre class="raw-md">${esc(job.report)}</pre>`
                : `<div class="report-body">${renderMarkdown(job.report)}</div>`;
            } else if (!job.report && job.error_message) {
              bodyHtml = `<div style="padding:12px;"><div class="error-frame"><div class="error-text">Investigation failed: ${esc(job.error_message)}</div></div></div>`;
            } else if (!job.report) {
              bodyHtml = `<div class="empty-inline">Worker status: ${esc(job.status)} — awaiting Agno report completion...</div>`;
            }

            return `
              <div class="report-panel">
                <div class="report-bar" onclick="toggleJob(${job.id})" style="cursor:pointer;">
                  <div class="report-bar-left">
                    <span class="mono">Investigation Job #${job.id}</span>
                    <span class="badge ${bClass}">${esc(job.status)}</span>
                    <span class="tabular" style="font-weight:400;font-size:0.74rem;color:var(--ink-3);">Started ${esc(fmtTime(job.created_at))}</span>
                    ${job.completed_at ? `<span class="mono" style="font-weight:400;font-size:0.73rem;color:var(--ink-3);">(${esc(fmtDuration(job.created_at, job.completed_at))})</span>` : ""}
                  </div>
                  <div class="report-bar-right">
                    ${job.report ? `<button class="btn btn-ghost btn-xs" onclick="toggleRawReport(${job.id}, event)">${rawMode ? "Rendered" : "Raw MD"}</button>` : ""}
                    ${job.report ? `<button class="btn btn-ghost btn-xs" id="copy-rep-${job.id}" onclick="copyReport(${job.id}, event)">Copy MD</button>` : ""}
                    ${job.report ? `<button class="btn btn-xs">${expanded ? "Collapse" : "Expand"}</button>` : ""}
                  </div>
                </div>
                ${bodyHtml}
              </div>
            `;
          }).join("");

      stage.innerHTML = `
        <div class="stage-head">
          <div>
            <h1 class="stage-title">
              <span class="mono">Incident #${inc.id}</span>
              <span class="badge ${isOpen ? "badge-open" : "badge-resolved"}">${esc(inc.status)}</span>
            </h1>
            <div class="stage-sub">
              <span>${esc(inc.application_name)}</span>
              <span>·</span>
              <span class="mono">${esc(inc.health_url)}</span>
            </div>
          </div>
          ${isOpen ? `<button class="btn btn-ok btn-xs" onclick="triggerScenario('normal')">Restore Healthy</button>` : ""}
        </div>

        <div class="fact-matrix">
          <div class="fact-cell">
            <div class="fact-k">Detected</div>
            <div class="fact-v tabular">${esc(fmtTime(inc.detected_at))}</div>
          </div>
          <div class="fact-cell">
            <div class="fact-k">Resolved</div>
            <div class="fact-v tabular">${esc(fmtTime(inc.resolved_at))}</div>
          </div>
          <div class="fact-cell">
            <div class="fact-k">Duration</div>
            <div class="fact-v mono">${esc(dur)}</div>
          </div>
          <div class="fact-cell">
            <div class="fact-k">Failed Probes</div>
            <div class="fact-v mono">${inc.failure_count}</div>
          </div>
        </div>

        <div class="error-frame">
          <div class="error-text">${esc(inc.error)}</div>
          <button class="btn btn-ghost btn-xs" id="copy-err-btn" onclick="copyError()">Copy</button>
        </div>

        ${jobsHtml}
      `;
    }

    function renderRail() {
      const inc = (state.incidentsData?.incidents || []).find(i => i.id === state.selectedIncidentId);
      const tlEl = document.getElementById("rail-timeline");
      const tlId = document.getElementById("tl-inc-id");

      if (!inc) {
        tlId.textContent = "—";
        tlEl.innerHTML = `<div style="font-size:0.75rem;color:var(--ink-3);">Select an incident to trace its timeline.</div>`;
      } else {
        tlId.textContent = `#${inc.id}`;
        const items = [
          {
            dot: "dot-danger",
            title: "Incident Opened",
            time: fmtTime(inc.detected_at),
            desc: `${inc.failure_count} failed probes (${inc.error})`,
          },
          ...inc.jobs.slice().reverse().map(j => ({
            dot: j.status === "COMPLETED" ? "dot-ok" : j.status === "FAILED" ? "dot-danger" : j.status === "RUNNING" ? "dot-accent pulsing" : "dot-warn",
            title: `Job #${j.id} · ${j.status}`,
            time: fmtTime(j.completed_at || j.created_at),
            desc: j.completed_at ? `Completed in ${fmtDuration(j.created_at, j.completed_at)}` : "Queued for Agno investigator",
          })),
        ];
        if (inc.status !== "OPEN" && inc.resolved_at) {
          items.push({
            dot: "dot-ok",
            title: "Incident Resolved",
            time: fmtTime(inc.resolved_at),
            desc: "Health check returned HTTP 200",
          });
        }

        tlEl.innerHTML = items.map(it => `
          <div class="tl-item">
            <div class="tl-rail">
              <span class="dot ${it.dot}" style="margin-top:4px;"></span>
              <span class="tl-line"></span>
            </div>
            <div>
              <div class="tl-title">${esc(it.title)}</div>
              <div class="tl-time tabular">${esc(it.time)}</div>
              <div class="tl-desc">${esc(it.desc)}</div>
            </div>
          </div>
        `).join("");
      }

      // Live Probe box
      const probeEl = document.getElementById("rail-probe");
      if (state.lastProbe) {
        const p = state.lastProbe;
        probeEl.innerHTML = `
          <div class="probe-box">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span class="badge ${p.reachable && p.status_code === 200 ? "badge-normal" : "badge-open"} mono">
                ${p.reachable ? `HTTP ${p.status_code} · ${p.latency_ms}ms` : "OFFLINE"}
              </span>
              <span class="mono" style="font-size:0.69rem;color:var(--ink-3);">${esc(p.time)}</span>
            </div>
            <pre class="probe-json">${esc(p.reachable ? JSON.stringify(p.body, null, 2) : p.error)}</pre>
          </div>
        `;
      } else {
        const sim = state.simData;
        probeEl.innerHTML = `
          <div class="probe-box">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
              <span class="badge ${sim.reachable ? (sim.mode === "normal" ? "badge-normal" : "badge-open") : "badge-offline"} mono">
                ${sim.reachable ? `mode: ${sim.mode}` : "offline"}
              </span>
              <span class="mono" style="font-size:0.69rem;color:var(--ink-3);">:8001/health</span>
            </div>
            <div style="font-size:0.73rem;color:var(--ink-3);">Click Ping to run an on-demand GET /health check and inspect response latency.</div>
          </div>
        `;
      }

      // Session Event Log
      const evtEl = document.getElementById("rail-events");
      document.getElementById("evt-count-lbl").textContent = String(state.sessionEvents.length);
      if (state.sessionEvents.length === 0) {
        evtEl.innerHTML = `<div style="font-size:0.74rem;color:var(--ink-3);">Invoked faults and live pings from this session appear here.</div>`;
      } else {
        evtEl.innerHTML = state.sessionEvents.slice(0, 8).map(ev => `
          <div class="event-item">
            <div class="event-top">
              <span class="badge badge-neutral mono">${esc(ev.type)}</span>
              <span class="mono" style="font-size:0.68rem;color:var(--ink-3);">${esc(ev.time)}</span>
            </div>
            <div class="event-msg">${esc(ev.detail)}</div>
          </div>
        `).join("");
      }
    }

    function renderAll() {
      renderTopAndKPI();
      renderControls();
      renderBanner();
      renderStream();
      renderStage();
      renderRail();
    }

    /* Command Palette */
    function openCmdPalette() {
      const dlg = document.getElementById("cmd-dialog");
      const inp = document.getElementById("cmd-input");
      inp.value = "";
      renderCmdResults();
      dlg.showModal();
      inp.focus();
    }

    function closeCmdPalette() {
      const dlg = document.getElementById("cmd-dialog");
      if (dlg.open) dlg.close();
    }

    function runCmd(action) {
      closeCmdPalette();
      action();
    }

    function renderCmdResults() {
      const q = (document.getElementById("cmd-input").value || "").trim().toLowerCase();
      const commands = [
        { label: "Invoke: DB Pool Exhausted (HTTP 503)", hint: "db_down", fn: () => triggerScenario("db_down") },
        { label: "Invoke: Runtime KeyError (HTTP 500)", hint: "bug_500", fn: () => triggerScenario("bug_500") },
        { label: "Invoke: High Latency (2.6s)", hint: "slow", fn: () => triggerScenario("slow") },
        { label: "Restore: Healthy Baseline (HTTP 200)", hint: "normal", fn: () => triggerScenario("normal") },
        { label: state.simData?.auto_chaos ? "Disable Auto-Chaos Loop" : "Enable Auto-Chaos Loop", hint: "chaos", fn: () => toggleChaos() },
        { label: "Run Live /health Probe", hint: "ping", fn: () => runHealthProbe() },
        { label: `Switch Theme (${state.theme === "obsidian" ? "Porcelain" : "Obsidian"})`, hint: "theme", fn: () => toggleTheme() },
        { label: state.pollingActive ? "Pause 3s Auto-Sync" : "Resume 3s Auto-Sync", hint: "poll", fn: () => togglePolling() },
      ];

      for (const inc of (state.incidentsData?.incidents || [])) {
        commands.push({
          label: `Incident #${inc.id} — ${inc.error}`,
          hint: inc.status,
          fn: () => { setStreamTab("incidents"); selectIncident(inc.id); },
        });
      }

      const matches = commands.filter(c =>
        !q || c.label.toLowerCase().includes(q) || c.hint.toLowerCase().includes(q)
      ).slice(0, 12);

      const box = document.getElementById("cmd-results");
      if (matches.length === 0) {
        box.innerHTML = `<div class="empty-inline">No matching commands or incidents</div>`;
        return;
      }

      window._cmdActions = matches.map(m => m.fn);
      box.innerHTML = matches.map((m, idx) => `
        <button class="cmd-item" onclick="runCmd(window._cmdActions[${idx}])">
          <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(m.label)}</span>
          <span class="cmd-item-hint mono">${esc(m.hint)}</span>
        </button>
      `).join("");
    }

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        const dlg = document.getElementById("cmd-dialog");
        if (dlg.open) closeCmdPalette();
        else openCmdPalette();
        return;
      }
      if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
        e.preventDefault();
        document.getElementById("stream-search")?.focus();
      }
    });

    /* Init */
    renderAll();
    refreshAll(true);
    setInterval(() => {
      if (state.pollingActive) refreshAll(false);
    }, 3000);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD_HTML