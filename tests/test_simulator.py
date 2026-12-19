"""Verify the inputs to the offline simulator with the independent Python rule."""

from html.parser import HTMLParser
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from trueflag.metrics import rows
from trueflag.policy import THRESHOLDS, route


class InlineData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.blocks = {}

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "script" and attr.get("type") == "application/json":
            self.current = attr["id"]
            if self.current in self.blocks:
                raise ValueError("Repeated inline data")
            self.blocks[self.current] = ""

    def handle_data(self, text):
        if self.current:
            self.blocks[self.current] += text

    def handle_endtag(self, tag):
        if tag == "script":
            self.current = None


class PolicyInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        page = InlineData()
        page.feed((ROOT / "ui/policy_demo.html").read_text(encoding="utf-8"))
        page.close()
        cls.inputs = {key: json.loads(value) for key, value in page.blocks.items()}

    def test_frozen_thresholds(self):
        table = {row["mode"]: row["threshold"] for row in rows("final_policy_metrics")}
        self.assertEqual(set(self.inputs), {"examples", "thresholds"})
        self.assertEqual(self.inputs["thresholds"], table)
        self.assertEqual({k: float(v) for k, v in table.items()}, THRESHOLDS)
        for mode, threshold in THRESHOLDS.items():
            below = math.nextafter(threshold, -math.inf)
            for level in range(7):
                self.assertTrue(route(threshold, level, mode))
                self.assertEqual(route(below, level, mode), mode == "Coverage" and level >= 3)
                self.assertIsNone(route(None, level, mode))
                self.assertIsNone(route(threshold, level, mode, status="failed"))

    def test_example_routes(self):
        examples = self.inputs["examples"]
        expected = [[False, True, True], [False, False, True], [None, None, None]]
        self.assertEqual(len(examples), len(expected))
        for item, routes in zip(examples, expected):
            self.assertEqual(set(item), {"name", "score", "kyc", "mode"})
            self.assertIn(item["mode"], THRESHOLDS)
            self.assertEqual(
                [route(item["score"], item["kyc"], mode)
                 for mode in ["Efficiency", "Balanced", "Coverage"]],
                routes,
            )


if __name__ == "__main__":
    unittest.main()
