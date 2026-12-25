#!/usr/bin/env python3
"""Inspect and visualize NanoC6 Thread hub JSONL logs.

Zero external dependencies (Python standard library only). Generates a
self-contained interactive HTML report with charts, session filtering,
hover tooltips, and dropout/event diagnostics, and prints a CLI summary.

Usage:
    python3 tools/view_logs.py                     # uses latest file in logs/
    python3 tools/view_logs.py logs/soak_check.jsonl
    python3 tools/view_logs.py logs/soak_check.jsonl --open
"""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import webbrowser


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Thread Sensor PoC — Log Viewer</title>
<style>
  :root {
    --bg: #0f1218;
    --card: #171c26;
    --border: #262e3d;
    --text: #e6ecf5;
    --muted: #8b97ad;
    --accent: #4ea1ff;
    --ok: #38c976;
    --warn: #f5b942;
    --err: #f25f5c;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }
  header {
    padding: 18px 24px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: center;
    justify-content: space-between;
    background: #121620;
  }
  header h1 { margin: 0; font-size: 18px; font-weight: 600; }
  header .meta { color: var(--muted); font-size: 13px; }
  .controls { display: flex; gap: 10px; align-items: center; }
  select {
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
  }
  main { max-width: 1320px; margin: 0 auto; padding: 20px 24px 48px; }
  .cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 14px;
    margin-bottom: 20px;
  }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  .card h2 {
    margin: 0 0 8px;
    font-size: 14px;
    font-weight: 600;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .swatch {
    width: 10px; height: 10px; border-radius: 50%; display: inline-block;
  }
  .kv {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 4px 12px;
    font-size: 13px;
  }
  .kv .k { color: var(--muted); }
  .kv .v { font-variant-numeric: tabular-nums; font-weight: 500; }
  .badge {
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 999px;
    font-weight: 600;
  }
  .badge.ok { background: rgba(56,201,118,0.16); color: var(--ok); }
  .badge.warn { background: rgba(245,185,66,0.16); color: var(--warn); }
  .badge.err { background: rgba(242,95,92,0.16); color: var(--err); }
  .charts {
    display: grid;
    grid-template-columns: 1fr;
    gap: 16px;
  }
  .chart-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px 10px;
    position: relative;
  }
  .chart-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    flex-wrap: wrap;
    gap: 8px;
  }
  .chart-head h3 { margin: 0; font-size: 14px; font-weight: 600; }
  .legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 12px; color: var(--muted); }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  canvas { width: 100%; height: 220px; display: block; cursor: crosshair; }
  .tooltip {
    position: fixed;
    pointer-events: none;
    background: rgba(15,18,24,0.95);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 12px;
    color: var(--text);
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
    display: none;
    z-index: 20;
    font-variant-numeric: tabular-nums;
    max-width: 300px;
  }
  .events {
    margin-top: 20px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }
  .events h3 { margin: 0 0 10px; font-size: 14px; }
  table {
    width: 100%;
    border-collapse: collapse;
    font-size: 12.5px;
    font-variant-numeric: tabular-nums;
  }
  th, td {
    text-align: left;
    padding: 6px 8px;
    border-bottom: 1px solid var(--border);
  }
  th { color: var(--muted); font-weight: 600; }
  .empty { color: var(--muted); font-size: 13px; }
</style>
</head>
<body>
<header>
  <div>
    <h1>Thread Sensor PoC — Log Viewer</h1>
    <div class="meta" id="fileMeta"></div>
  </div>
  <div class="controls">
    <label for="sessionSel" style="font-size:13px;color:var(--muted)">Session:</label>
    <select id="sessionSel"></select>
  </div>
</header>

<main>
  <section class="cards" id="summaryCards"></section>
  <section class="charts" id="chartsContainer"></section>
  <section class="events">
    <h3>Notable Events (Boots, Reboots, Gaps &gt; 60s, Sensor Errors)</h3>
    <div id="eventsTable"></div>
  </section>
</main>
<div class="tooltip" id="tooltip"></div>

<script>
const DATA = __DATA_JSON__;
const PALETTE = ["#4ea1ff", "#38c976", "#f5b942", "#c084fc", "#fb7185", "#2dd4bf", "#f97316"];
const HUB_COLOR = "#94a3b8";

const sessionSel = document.getElementById("sessionSel");
const summaryCards = document.getElementById("summaryCards");
const chartsContainer = document.getElementById("chartsContainer");
const eventsTable = document.getElementById("eventsTable");
const tooltip = document.getElementById("tooltip");

document.getElementById("fileMeta").textContent =
  `${DATA.file} — ${DATA.total_lines} lines across ${DATA.sessions.length} hub session(s)`;

DATA.sessions.forEach((s, idx) => {
  const opt = document.createElement("option");
  opt.value = idx;
  opt.textContent = `Session ${idx + 1} — ${fmtDur(s.duration_s)} (${s.lines} lines, reset=${s.reset || "?"})`;
  sessionSel.appendChild(opt);
});

// Default to the longest session
let bestIdx = 0;
DATA.sessions.forEach((s, i) => {
  if (s.duration_s > DATA.sessions[bestIdx].duration_s) bestIdx = i;
});
sessionSel.value = bestIdx;
sessionSel.addEventListener("change", () => render(Number(sessionSel.value)));
window.addEventListener("resize", () => render(Number(sessionSel.value)));

function fmtDur(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2,"0")}m`;
  if (m > 0) return `${m}m ${String(s).padStart(2,"0")}s`;
  return `${s}s`;
}

function fmtAxisTime(sec) {
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  if (h > 0) return `${h}h${String(m).padStart(2,"0")}`;
  return `${m}m`;
}

function render(idx) {
  const sess = DATA.sessions[idx];
  if (!sess) return;

  const nodeIds = Object.keys(sess.nodes).sort();
  const colorOf = {};
  nodeIds.forEach((id, i) => colorOf[id] = PALETTE[i % PALETTE.length]);

  // --- Summary Cards ---
  summaryCards.innerHTML = "";
  const hubCard = document.createElement("div");
  hubCard.className = "card";
  const fsPct = sess.fs_total ? ((sess.fs_end / sess.fs_total) * 100).toFixed(1) : "0";
  hubCard.innerHTML = `
    <h2><span class="swatch" style="background:${HUB_COLOR}"></span>Hub (${sess.role || "?"})
      <span class="badge ok">${fmtDur(sess.duration_s)}</span>
    </h2>
    <div class="kv">
      <span class="k">Reset reason</span><span class="v">${sess.reset || "n/a"}</span>
      <span class="k">Heartbeats</span><span class="v">${sess.hub_points.length}</span>
      <span class="k">Hub neighbors</span><span class="v">${sess.hub_nbr_range}</span>
      <span class="k">Hub CPU temp</span><span class="v">${sess.hub_cpu_range}</span>
      <span class="k">Hub free heap</span><span class="v">${sess.hub_heap_range}</span>
      <span class="k">Flash used</span><span class="v">${(sess.fs_end/1024).toFixed(0)} / ${(sess.fs_total/1024).toFixed(0)} KB (${fsPct}%)</span>
    </div>`;
  summaryCards.appendChild(hubCard);

  nodeIds.forEach(id => {
    const n = sess.nodes[id];
    const badgeClass = n.loss_pct < 5 ? "ok" : (n.loss_pct < 20 ? "warn" : "err");
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      <h2><span class="swatch" style="background:${colorOf[id]}"></span>Node ${id}
        <span class="badge ${badgeClass}">${(100 - n.loss_pct).toFixed(1)}% rx</span>
      </h2>
      <div class="kv">
        <span class="k">Packets / Missed</span><span class="v">${n.rx} / ${n.missed} (max gap ${fmtDur(n.max_gap_s)})</span>
        <span class="k">Temperature</span><span class="v">${n.temp_range}</span>
        <span class="k">Humidity</span><span class="v">${n.rh_range}</span>
        <span class="k">RSSI (avg)</span><span class="v">${n.rssi_range}</span>
        <span class="k">CPU temp</span><span class="v">${n.cpu_range}</span>
        <span class="k">Roles / Neighbors</span><span class="v">${n.roles.join(", ")} (${n.nbr_range})</span>
        <span class="k">Reboots / AHT err</span><span class="v">${n.reboots} / ${n.aht_err}</span>
        <span class="k">TX retry / err</span><span class="v">${n.tx_retry} / ${n.tx_err}</span>
      </div>`;
    summaryCards.appendChild(card);
  });

  // --- Charts ---
  chartsContainer.innerHTML = "";
  const xMax = Math.max(60, sess.duration_s);

  const chartSpecs = [
    {
      title: "Temperature (°C)",
      unit: "°C",
      series: nodeIds.map(id => ({
        name: id, color: colorOf[id],
        pts: sess.nodes[id].points.filter(p => p.temp_c !== null).map(p => ({ x: p.t, y: p.temp_c, raw: p }))
      }))
    },
    {
      title: "Relative Humidity (%)",
      unit: "%",
      series: nodeIds.map(id => ({
        name: id, color: colorOf[id],
        pts: sess.nodes[id].points.filter(p => p.rh !== null).map(p => ({ x: p.t, y: p.rh, raw: p }))
      }))
    },
    {
      title: "Link RSSI (dBm) — higher is stronger",
      unit: " dBm",
      yMinHint: -105, yMaxHint: -20,
      series: nodeIds.map(id => ({
        name: id, color: colorOf[id],
        pts: sess.nodes[id].points.filter(p => p.rssi !== null).map(p => ({ x: p.t, y: p.rssi, raw: p }))
      }))
    },
    {
      title: "Mesh Neighbor Count (Hub + Sensors)",
      unit: "",
      stepped: true, yMinHint: 0,
      series: [
        {
          name: "Hub", color: HUB_COLOR,
          pts: sess.hub_points.map(p => ({ x: p.t, y: p.neighbors, raw: p }))
        },
        ...nodeIds.map(id => ({
          name: id, color: colorOf[id],
          pts: sess.nodes[id].points.map(p => ({ x: p.t, y: p.neighbors, raw: p }))
        }))
      ]
    },
    {
      title: "CPU Die Temperature (°C)",
      unit: "°C",
      series: [
        {
          name: "Hub", color: HUB_COLOR,
          pts: sess.hub_points.filter(p => p.cpu_c !== null).map(p => ({ x: p.t, y: p.cpu_c, raw: p }))
        },
        ...nodeIds.map(id => ({
          name: id, color: colorOf[id],
          pts: sess.nodes[id].points.filter(p => p.cpu_c !== null).map(p => ({ x: p.t, y: p.cpu_c, raw: p }))
        }))
      ]
    }
  ];

  chartSpecs.forEach(spec => drawChartCard(spec, xMax));

  // --- Events Table ---
  if (!sess.events.length) {
    eventsTable.innerHTML = `<div class="empty">No dropouts, reboots, or sensor errors in this session.</div>`;
  } else {
    const rows = sess.events.map(ev => `
      <tr>
        <td>${fmtDur(ev.t)}</td>
        <td><span class="badge ${ev.level}">${ev.kind}</span></td>
        <td>${ev.source}</td>
        <td>${ev.detail}</td>
      </tr>`).join("");
    eventsTable.innerHTML = `
      <table>
        <thead><tr><th>Hub Time</th><th>Type</th><th>Source</th><th>Details</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>`;
  }
}

function drawChartCard(spec, xMax) {
  const card = document.createElement("div");
  card.className = "chart-card";
  const legendHtml = spec.series.map(s =>
    `<span><i class="swatch" style="background:${s.color}"></i>${s.name}</span>`
  ).join("");
  card.innerHTML = `
    <div class="chart-head">
      <h3>${spec.title}</h3>
      <div class="legend">${legendHtml}</div>
    </div>
    <canvas></canvas>`;
  chartsContainer.appendChild(card);

  const canvas = card.querySelector("canvas");
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 800;
  const cssH = 220;
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssH * dpr);
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);

  const pad = { l: 54, r: 16, t: 10, b: 26 };
  const plotW = cssW - pad.l - pad.r;
  const plotH = cssH - pad.t - pad.b;

  let yMin = Infinity, yMax = -Infinity;
  spec.series.forEach(s => s.pts.forEach(p => {
    if (p.y < yMin) yMin = p.y;
    if (p.y > yMax) yMax = p.y;
  }));
  if (!isFinite(yMin)) { yMin = 0; yMax = 1; }
  if (spec.yMinHint !== undefined) yMin = Math.min(yMin, spec.yMinHint);
  if (spec.yMaxHint !== undefined) yMax = Math.max(yMax, spec.yMaxHint);
  if (yMax === yMin) { yMin -= 1; yMax += 1; }
  const yPad = (yMax - yMin) * 0.08;
  if (!spec.stepped) { yMin -= yPad; yMax += yPad; } else { yMax += 0.5; }

  const xToPx = x => pad.l + (x / xMax) * plotW;
  const yToPx = y => pad.t + plotH - ((y - yMin) / (yMax - yMin)) * plotH;

  function renderPlot(hoverX) {
    ctx.clearRect(0, 0, cssW, cssH);

    // Grid & Y labels
    ctx.strokeStyle = "#232b3a";
    ctx.lineWidth = 1;
    ctx.fillStyle = "#8b97ad";
    ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    const yTicks = 4;
    for (let i = 0; i <= yTicks; i++) {
      const val = yMin + (i / yTicks) * (yMax - yMin);
      const py = yToPx(val);
      ctx.beginPath(); ctx.moveTo(pad.l, py); ctx.lineTo(cssW - pad.r, py); ctx.stroke();
      const label = spec.stepped ? val.toFixed(0) : val.toFixed(1);
      ctx.fillText(label, pad.l - 8, py);
    }

    // X labels
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const xTicks = 6;
    for (let i = 0; i <= xTicks; i++) {
      const t = (i / xTicks) * xMax;
      const px = xToPx(t);
      ctx.beginPath(); ctx.moveTo(px, pad.t); ctx.lineTo(px, cssH - pad.b); ctx.stroke();
      ctx.fillText(fmtAxisTime(t), px, cssH - pad.b + 6);
    }

    // Series lines
    spec.series.forEach(s => {
      if (!s.pts.length) return;
      ctx.strokeStyle = s.color;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < s.pts.length; i++) {
        const p = s.pts[i];
        const px = xToPx(p.x);
        const py = yToPx(p.y);
        // Break line on gaps > 120s so dropouts are visually obvious
        if (!started || (i > 0 && p.x - s.pts[i - 1].x > 120)) {
          ctx.moveTo(px, py);
          started = true;
        } else if (spec.stepped) {
          ctx.lineTo(px, yToPx(s.pts[i - 1].y));
          ctx.lineTo(px, py);
        } else {
          ctx.lineTo(px, py);
        }
      }
      ctx.stroke();

      // Single dots for isolated points
      if (s.pts.length <= 20) {
        ctx.fillStyle = s.color;
        s.pts.forEach(p => {
          ctx.beginPath(); ctx.arc(xToPx(p.x), yToPx(p.y), 2.5, 0, Math.PI * 2); ctx.fill();
        });
      }
    });

    if (hoverX !== null) {
      ctx.strokeStyle = "rgba(230,236,245,0.35)";
      ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(hoverX, pad.t); ctx.lineTo(hoverX, cssH - pad.b); ctx.stroke();
      ctx.setLineDash([]);
    }
  }

  renderPlot(null);

  canvas.addEventListener("mousemove", e => {
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    if (mx < pad.l || mx > cssW - pad.r) {
      tooltip.style.display = "none";
      renderPlot(null);
      return;
    }
    const targetT = ((mx - pad.l) / plotW) * xMax;
    renderPlot(mx);

    const rows = [`<div style="color:var(--muted);margin-bottom:4px">Hub t = ${fmtDur(targetT)}</div>`];
    spec.series.forEach(s => {
      if (!s.pts.length) return;
      let best = null, bestD = Infinity;
      for (const p of s.pts) {
        const d = Math.abs(p.x - targetT);
        if (d < bestD) { bestD = d; best = p; }
      }
      if (best && bestD < Math.max(60, xMax * 0.05)) {
        const extra = best.raw && best.raw.role ? ` (${best.raw.role}, nbr=${best.raw.neighbors})` : "";
        rows.push(
          `<div><span class="swatch" style="background:${s.color};margin-right:6px"></span>` +
          `<b>${s.name}:</b> ${Number(best.y).toFixed(spec.stepped ? 0 : 2)}${spec.unit}${extra}</div>`
        );
      }
    });
    tooltip.innerHTML = rows.join("");
    tooltip.style.display = "block";
    tooltip.style.left = Math.min(window.innerWidth - 310, e.clientX + 14) + "px";
    tooltip.style.top = Math.min(window.innerHeight - 140, e.clientY + 14) + "px";
  });

  canvas.addEventListener("mouseleave", () => {
    tooltip.style.display = "none";
    renderPlot(null);
  });
}

render(bestIdx);
</script>
</body>
</html>
"""


def parse_log(path: Path) -> dict:
    raw_lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    sessions_raw: list[list[dict]] = []
    cur: list[dict] = []
    parse_errors = 0

    for line in raw_lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            parse_errors += 1
            continue
        if obj.get("event") == "hub_boot":
            if cur:
                sessions_raw.append(cur)
            cur = [obj]
        else:
            cur.append(obj)
    if cur:
        sessions_raw.append(cur)

    sessions_out = []
    for sess in sessions_raw:
        boot = sess[0] if sess and sess[0].get("event") == "hub_boot" else {}
        hbs = [o for o in sess if o.get("event") == "hub_heartbeat"]
        all_t = [o.get("hub_s", o.get("uptime_s", 0)) for o in sess if "hub_s" in o or "uptime_s" in o]
        duration_s = max(all_t) if all_t else 0

        events = []
        if boot:
            events.append({
                "t": 0,
                "level": "ok" if boot.get("attached") else "warn",
                "kind": "hub_boot",
                "source": "Hub",
                "detail": f"reset={boot.get('reset')} role={boot.get('role')} rloc={boot.get('rloc16')}",
            })

        hub_points = []
        zero_nbr_start = None
        for hb in hbs:
            t = hb.get("uptime_s", 0)
            hub_points.append({
                "t": t,
                "cpu_c": hb.get("cpu_c"),
                "heap": hb.get("heap"),
                "neighbors": hb.get("neighbors", 0),
                "rx_count": hb.get("rx_count", 0),
                "role": hb.get("role", ""),
            })
            if hb.get("neighbors", 0) == 0 and zero_nbr_start is None:
                zero_nbr_start = t
            elif hb.get("neighbors", 0) > 0 and zero_nbr_start is not None:
                events.append({
                    "t": zero_nbr_start,
                    "level": "warn",
                    "kind": "mesh_fade",
                    "source": "Hub",
                    "detail": f"Hub had 0 neighbors for ~{t - zero_nbr_start}s (recovered at {t}s)",
                })
                zero_nbr_start = None
        if zero_nbr_start is not None:
            events.append({
                "t": zero_nbr_start,
                "level": "warn",
                "kind": "mesh_fade",
                "source": "Hub",
                "detail": f"Hub had 0 neighbors from {zero_nbr_start}s until end of session",
            })

        by_node: dict[str, list[dict]] = defaultdict(list)
        for o in sess:
            if "id" in o:
                by_node[o["id"]].append(o)

        nodes_out = {}
        for nid, recs in sorted(by_node.items()):
            missed = 0
            reboots = 0
            aht_err = 0
            max_gap_s = 0
            points = []
            prev = None
            for r in recs:
                t = r.get("hub_s", 0)
                if not r.get("aht_ok", True):
                    aht_err += 1
                    events.append({
                        "t": t, "level": "err", "kind": "aht_err",
                        "source": nid, "detail": "AHT20 read failed",
                    })
                if prev is not None:
                    gap = t - prev.get("hub_s", 0)
                    if gap > max_gap_s:
                        max_gap_s = gap
                    if r.get("seq", 0) <= prev.get("seq", 0):
                        reboots += 1
                        events.append({
                            "t": t, "level": "err", "kind": "node_reboot",
                            "source": nid,
                            "detail": f"reset={r.get('reset')} seq {prev.get('seq')}->{r.get('seq')} uptime={r.get('uptime_s')}s",
                        })
                    else:
                        delta = r.get("seq", 0) - prev.get("seq", 0) - 1
                        missed += delta
                        if gap > 60:
                            events.append({
                                "t": prev.get("hub_s", 0), "level": "warn", "kind": "gap",
                                "source": nid,
                                "detail": f"Silent for {gap}s ({delta} packets missed, rssi {prev.get('rssi')}->{r.get('rssi')} dBm)",
                            })
                points.append({
                    "t": t,
                    "seq": r.get("seq"),
                    "temp_c": r.get("temp_c"),
                    "rh": r.get("rh"),
                    "cpu_c": r.get("cpu_c"),
                    "rssi": r.get("rssi"),
                    "neighbors": r.get("neighbors", 0),
                    "role": r.get("role", ""),
                    "tx_retry": r.get("tx_retry", 0),
                    "tx_err": r.get("tx_err", 0),
                })
                prev = r

            temps = [r["temp_c"] for r in recs if r.get("temp_c") is not None]
            rhs = [r["rh"] for r in recs if r.get("rh") is not None]
            rssis = [r["rssi"] for r in recs if r.get("rssi") is not None]
            cpus = [r["cpu_c"] for r in recs if r.get("cpu_c") is not None]
            nbrs = [r.get("neighbors", 0) for r in recs]
            total_sent = len(recs) + missed
            loss_pct = (100.0 * missed / total_sent) if total_sent else 0.0

            nodes_out[nid] = {
                "rx": len(recs),
                "missed": missed,
                "loss_pct": loss_pct,
                "max_gap_s": max_gap_s,
                "reboots": reboots,
                "aht_err": aht_err,
                "roles": sorted(set(r.get("role", "?") for r in recs)),
                "nbr_range": f"{min(nbrs)}..{max(nbrs)}" if nbrs else "n/a",
                "temp_range": f"{min(temps):.2f}..{max(temps):.2f} °C" if temps else "n/a",
                "rh_range": f"{min(rhs):.1f}..{max(rhs):.1f} %" if rhs else "n/a",
                "rssi_range": (
                    f"{min(rssis)}..{max(rssis)} dBm ({sum(rssis)/len(rssis):.1f})"
                    if rssis else "n/a"
                ),
                "cpu_range": f"{min(cpus):.1f}..{max(cpus):.1f} °C" if cpus else "n/a",
                "tx_retry": recs[-1].get("tx_retry", 0) if recs else 0,
                "tx_err": recs[-1].get("tx_err", 0) if recs else 0,
                "points": points,
            }

        hub_cpus = [p["cpu_c"] for p in hub_points if p["cpu_c"] is not None]
        hub_heaps = [p["heap"] for p in hub_points if p["heap"] is not None]
        hub_nbrs = [p["neighbors"] for p in hub_points]
        events.sort(key=lambda e: e["t"])

        sessions_out.append({
            "lines": len(sess),
            "duration_s": duration_s,
            "reset": boot.get("reset"),
            "role": boot.get("role"),
            "fs_end": hbs[-1].get("fs_used", boot.get("fs_used", 0)) if hbs else boot.get("fs_used", 0),
            "fs_total": hbs[-1].get("fs_total", boot.get("fs_total", 0)) if hbs else boot.get("fs_total", 0),
            "hub_nbr_range": f"{min(hub_nbrs)}..{max(hub_nbrs)}" if hub_nbrs else "n/a",
            "hub_cpu_range": f"{min(hub_cpus):.1f}..{max(hub_cpus):.1f} °C" if hub_cpus else "n/a",
            "hub_heap_range": f"{min(hub_heaps)//1024}..{max(hub_heaps)//1024} KB" if hub_heaps else "n/a",
            "hub_points": hub_points,
            "nodes": nodes_out,
            "events": events,
        })

    return {
        "file": path.name,
        "total_lines": len(raw_lines),
        "parse_errors": parse_errors,
        "sessions": sessions_out,
    }


def print_cli_summary(data: dict) -> None:
    print(f"File: {data['file']} ({data['total_lines']} lines, {data['parse_errors']} parse errors)")
    for i, s in enumerate(data["sessions"], 1):
        print(f"\n--- Session {i}: {s['duration_s']}s ({s['duration_s']/60:.1f} min), reset={s['reset']}, hub_nbr={s['hub_nbr_range']} ---")
        for nid, n in s["nodes"].items():
            print(
                f"  {nid}: rx={n['rx']} missed={n['missed']} ({n['loss_pct']:.1f}% loss, max_gap={n['max_gap_s']}s) "
                f"| temp={n['temp_range']} rh={n['rh_range']} | rssi={n['rssi_range']} cpu={n['cpu_range']} "
                f"| reboots={n['reboots']} aht_err={n['aht_err']}"
            )


def find_latest_log() -> Path:
    logs_dir = Path(__file__).resolve().parent.parent / "logs"
    candidates = sorted(logs_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        print(f"No .jsonl files found in {logs_dir}", file=sys.stderr)
        sys.exit(1)
    return candidates[0]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate an interactive HTML dashboard for hub JSONL logs")
    parser.add_argument("log_file", nargs="?", type=Path, help="Path to .jsonl log file (defaults to latest in logs/)")
    parser.add_argument("-o", "--out", type=Path, help="Output HTML path (defaults to <log_file>.html)")
    parser.add_argument("--open", action="store_true", help="Open the generated HTML report in your browser")
    args = parser.parse_args()

    log_path = args.log_file if args.log_file else find_latest_log()
    if not log_path.exists():
        print(f"File not found: {log_path}", file=sys.stderr)
        sys.exit(1)

    data = parse_log(log_path)
    print_cli_summary(data)

    out_path = args.out if args.out else log_path.with_suffix(".html")
    html = HTML_TEMPLATE.replace("__DATA_JSON__", json.dumps(data))
    out_path.write_text(html, encoding="utf-8")
    print(f"\nHTML report written to: {out_path}")

    if args.open:
        webbrowser.open(out_path.resolve().as_uri())


if __name__ == "__main__":
    main()
