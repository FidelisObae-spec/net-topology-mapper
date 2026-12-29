import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from net_topology_mapper import build_graph, load_neighbours, write_html  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class TestTopologyMapper(unittest.TestCase):
    def test_sample_graph_and_findings(self):
        neighbours = load_neighbours(ROOT / "samples" / "neighbours.csv")
        nodes, links, findings = build_graph(neighbours)
        ids = {n["id"] for n in nodes}
        self.assertEqual(ids, {"CORE-SW1", "DIST-SW1", "EDGE-RTR1", "EDGE-SW1", "PRINTER-01"})
        # CORE<->DIST counted once despite the duplicate row; 4 unique links total
        self.assertEqual(len(links), 4)
        rules = {f.rule for f in findings}
        self.assertIn("duplicate-link", rules)
        self.assertIn("one-way-link", rules)       # DIST->EDGE has no reverse report
        self.assertIn("unresolved-neighbour", rules)  # PRINTER-01 / EDGE-SW1 never report

    def test_html_viewer_is_self_contained(self):
        neighbours = load_neighbours(ROOT / "samples" / "neighbours.csv")
        nodes, links, findings = build_graph(neighbours)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "topology.html"
            write_html(out, "Synthetic topology", nodes, links, findings)
            doc = out.read_text(encoding="utf-8")
        self.assertIn("<canvas", doc)
        self.assertIn("drawTopology", doc)
        self.assertIn("CORE-SW1", doc)
        self.assertNotIn("http://", doc.replace("http://www.w3.org", ""))
        payload = json.loads(doc.split("const DATA = ", 1)[1].split(";", 1)[0])
        self.assertEqual(len(payload["links"]), 4)


if __name__ == "__main__":
    unittest.main()
