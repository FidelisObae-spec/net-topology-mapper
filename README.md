# net-topology-mapper

**Topology maps from neighbour exports — Python + JavaScript/HTML**

Turns an LLDP/CDP-style neighbours CSV into a graph, flags the links that don't look right, and writes a self-contained interactive HTML viewer (inline CSS + JavaScript canvas, click a node to highlight its links) — no server, no graph database, just open the file.

Findings it reports:

- `one-way-link` — only one side reports the neighbour (cable/port mismatch, LLDP disabled, or a stale export)
- `duplicate-link` — the same neighbour row appears twice
- `unresolved-neighbour` — a device is reported as a neighbour but never reports neighbours itself (unmanaged host, silent device, or partial export)

> **Sample data:** `samples/neighbours.csv` is **synthetic** — invented switches/routers with one deliberate one-way link, one duplicate row and one unmanaged printer. No real network was queried.

## Run

```bash
python3 src/net_topology_mapper.py --csv samples/neighbours.csv --out-json topology.json --out-html topology.html
open topology.html   # or just open the file in a browser
```

### Input format

CSV header: `local_device,local_port,remote_device,remote_port,protocol`
Export `show lldp neighbours`-style output reshaped to this header (a first `#` comment line is allowed, as in the sample).

## Test

Standard library only:

```bash
python3 -m unittest discover -s tests -v
```

## How it works

1. Parse the neighbours CSV into directed entries.
2. Merge both directions of a link into one undirected edge; mark it `one_way` when the reverse entry is missing.
3. Emit JSON (`nodes`, `links`, `findings`) and embed the same data in the HTML viewer, where JavaScript draws the graph on a canvas and renders the findings list.

## Limitations

- The HTML layout is a simple circle placement — fine for documentation and small sites, not a substitute for a layout engine on hundreds of nodes.
- Accuracy is bounded by the export: a device that doesn't run LLDP/CDP simply won't appear as a reporting neighbour.

## License

MIT — see `LICENSE`.
