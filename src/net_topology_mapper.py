#!/usr/bin/env python3
"""Build a network topology graph from neighbour exports (LLDP/CDP-style CSV).

Offline documentation tool: parses a neighbours CSV, builds the graph,
flags one-way links, duplicates and unresolved neighbours, then writes
a JSON graph plus a self-contained HTML viewer (inline CSS/JavaScript,
canvas-rendered - open it in any browser, no server needed).

All data in ``samples/`` is synthetic and labelled as such.
"""
from __future__ import annotations

import argparse
import csv
import html as html_lib
import json
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Neighbour:
    local_device: str
    local_port: str
    remote_device: str
    remote_port: str
    protocol: str


@dataclass
class Finding:
    rule: str
    message: str


def load_neighbours(csv_path: Path) -> list[Neighbour]:
    lines = [ln for ln in csv_path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    neighbours = []
    for row in csv.DictReader(lines):
        neighbours.append(Neighbour(
            local_device=row["local_device"].strip(),
            local_port=row["local_port"].strip(),
            remote_device=row["remote_device"].strip(),
            remote_port=row["remote_port"].strip(),
            protocol=row.get("protocol", "").strip() or "lldp",
        ))
    return neighbours


def build_graph(neighbours: list[Neighbour]) -> tuple[list[dict], list[dict], list[Finding]]:
    findings: list[Finding] = []
    directed = {(n.local_device, n.local_port, n.remote_device, n.remote_port) for n in neighbours}
    if len(directed) != len(neighbours):
        findings.append(Finding("duplicate-link", "the CSV contains duplicate neighbour rows"))

    local_devices = {n.local_device for n in neighbours}
    links_map: dict[tuple[str, str], dict] = {}
    degree: dict[str, int] = {}

    for n in neighbours:
        a, b = sorted([n.local_device, n.remote_device])
        key = (a, b)
        reverse = (n.remote_device, n.remote_port, n.local_device, n.local_port)
        one_way = reverse not in directed
        if key not in links_map:
            links_map[key] = {
                "a": a, "b": b,
                "a_port": n.local_port if n.local_device == a else n.remote_port,
                "b_port": n.remote_port if n.local_device == a else n.local_port,
                "protocol": n.protocol,
                "one_way": one_way,
            }
            degree[a] = degree.get(a, 0) + 1
            degree[b] = degree.get(b, 0) + 1
        elif one_way:
            links_map[key]["one_way"] = True

    for link in links_map.values():
        if link["one_way"]:
            findings.append(Finding(
                "one-way-link",
                f"{link['a']} {link['a_port']} <-> {link['b']} {link['b_port']}: only one side reports the neighbour",
            ))
    reported_remotes = {n.remote_device for n in neighbours}
    for remote in sorted(reported_remotes - local_devices):
        findings.append(Finding(
            "unresolved-neighbour",
            f"{remote} is reported as a neighbour but never reports neighbours itself (unmanaged, silent, or export is partial)",
        ))

    nodes = [{"id": name, "link_count": degree.get(name, 0)} for name in sorted(degree)]
    links = [links_map[k] for k in sorted(links_map)]
    return nodes, links, findings


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>__TITLE__ - synthetic topology viewer</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 1.5rem; background: #0f172a; color: #e2e8f0; }
  h1 { font-size: 1.2rem; }
  .note { color: #94a3b8; font-size: .85rem; }
  #graph { background: #111c33; border: 1px solid #334155; border-radius: 8px; }
  ul { line-height: 1.5; }
  .finding { color: #fbbf24; }
  button { margin-right: .5rem; }
</style>
</head>
<body>
<h1>__TITLE__</h1>
<p class="note">Synthetic sample topology (invented devices). Click a node to highlight its links; click again to reset.</p>
<canvas id="graph" width="900" height="560"></canvas>
<h2>Findings</h2>
<ul id="findings"></ul>
<script>
const DATA = __DATA_JSON__;
const canvas = document.getElementById('graph');
const ctx = canvas.getContext('2d');
let selected = null;

function positions() {
  const pos = {};
  const cx = canvas.width / 2, cy = canvas.height / 2;
  const radius = Math.min(canvas.width, canvas.height) / 2 - 90;
  DATA.nodes.forEach((node, i) => {
    const angle = (2 * Math.PI * i) / Math.max(DATA.nodes.length, 1) - Math.PI / 2;
    pos[node.id] = { x: cx + radius * Math.cos(angle), y: cy + radius * Math.sin(angle) };
  });
  return pos;
}

function drawTopology() {
  const pos = positions();
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  DATA.links.forEach((link) => {
    const a = pos[link.a], b = pos[link.b];
    const highlighted = !selected || selected === link.a || selected === link.b;
    ctx.strokeStyle = highlighted ? (link.one_way ? '#f59e0b' : '#38bdf8') : '#334155';
    ctx.lineWidth = highlighted ? 2 : 1;
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
  });
  DATA.nodes.forEach((node) => {
    const p = pos[node.id];
    ctx.fillStyle = selected === node.id ? '#f59e0b' : '#38bdf8';
    ctx.beginPath(); ctx.arc(p.x, p.y, 26, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#0f172a'; ctx.font = 'bold 11px system-ui'; ctx.textAlign = 'center';
    ctx.fillText(node.id, p.x, p.y + 4);
  });
}

canvas.addEventListener('click', (event) => {
  const rect = canvas.getBoundingClientRect();
  const x = event.clientX - rect.left, y = event.clientY - rect.top;
  const pos = positions();
  selected = null;
  DATA.nodes.forEach((node) => {
    const p = pos[node.id];
    if (Math.hypot(x - p.x, y - p.y) <= 28) selected = node.id;
  });
  drawTopology();
});

const list = document.getElementById('findings');
DATA.findings.forEach((finding) => {
  const li = document.createElement('li');
  li.className = 'finding';
  li.textContent = finding.rule + ': ' + finding.message;
  list.appendChild(li);
});
if (!DATA.findings.length) list.innerHTML = '<li>No findings.</li>';
drawTopology();
</script>
</body>
</html>
"""


def write_html(path: Path, title: str, nodes: list[dict], links: list[dict], findings: list[Finding]) -> None:
    payload = {
        "nodes": nodes,
        "links": links,
        "findings": [{"rule": f.rule, "message": f.message} for f in findings],
    }
    doc = HTML_TEMPLATE.replace("__TITLE__", html_lib.escape(title))
    doc = doc.replace("__DATA_JSON__", json.dumps(payload))
    path.write_text(doc, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Map network topology from a neighbours CSV -> JSON + interactive HTML (offline).")
    parser.add_argument("--csv", required=True, help="Neighbours CSV: local_device,local_port,remote_device,remote_port,protocol")
    parser.add_argument("--out-json", default="topology.json", help="JSON graph output path")
    parser.add_argument("--out-html", default="topology.html", help="Self-contained HTML viewer output path")
    parser.add_argument("--title", default="Network topology", help="Title used in the HTML viewer")
    args = parser.parse_args(argv)

    neighbours = load_neighbours(Path(args.csv))
    nodes, links, findings = build_graph(neighbours)
    payload = {"nodes": nodes, "links": links, "findings": [{"rule": f.rule, "message": f.message} for f in findings]}
    Path(args.out_json).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    write_html(Path(args.out_html), args.title, nodes, links, findings)

    print(f"{len(nodes)} nodes, {len(links)} links from {len(neighbours)} neighbour rows")
    for f in findings:
        print(f"warning  {f.rule:22} {f.message}")
    print(f"wrote {args.out_json} and {args.out_html}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
