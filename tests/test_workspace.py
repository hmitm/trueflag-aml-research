"""Cross-check the static workspace, grouped values and frozen study tables."""

import csv
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
from trueflag.policy import route, THRESHOLDS
from build_demo import record_digest


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        if tag == "tr":
            self.tables[-1].append([])
        if tag == "td":
            self.cell = ""

    def handle_data(self, text):
        if self.cell is not None:
            self.cell += text

    def handle_endtag(self, tag):
        if tag == "td":
            self.tables[-1][-1].append(self.cell.strip())
            self.cell = None


class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Parse the generated literal as JSON without evaluating any JavaScript.
        source = (ROOT / "ui/workspace/demo.js").read_text(encoding="utf-8")
        cls.batch = json.loads(source.removeprefix("const DEMO_BATCH = ").removesuffix(";\n"))
        cls.rows = cls.batch["cases"]
        cls.sample = json.loads((ROOT / "examples/local_batch.json").read_text())
        cls.fields = json.loads((ROOT / "configs/datarobot_cleaning_v1.json").read_text())[
            "proposed_structured_predictors"
        ]

    def test_mapping_and_case_alignment(self):
        for b in (self.batch, self.sample):
            self.assertEqual(b["fields"], self.fields)
            self.assertEqual(len(set(b["encoded"])), 41)
            self.assertEqual(len({r["id"] for r in b["cases"]}), len(b["cases"]))
            self.assertEqual(b["encoded"][9:16], [f"kycRiskScore_{i}" for i in range(7)])
            self.assertEqual(b["encoded"][16:],
                             [f for f in self.fields if f not in ("kycRiskScore", "state")])
            for r in b["cases"]:
                self.assertEqual(set(r["values"]), set(self.fields))
                self.assertIn("state_" + r["values"]["state"], b["encoded"][:9])
                self.assertEqual(r["digest"], record_digest(b, r))
                for key in ("prediction", "explanation"):
                    if r[key] is not None:
                        self.assertEqual(r[key]["caseId"], r["id"])
                        self.assertEqual(r[key]["modelId"], b["modelId"])

    def test_grouped_scores(self):
        self.assertEqual(len(self.rows), 84)
        self.assertEqual(sum(r["prediction"] is not None for r in self.rows), 81)
        for row in self.rows:
            p, x = row["prediction"], row["explanation"]
            if p is None:
                self.assertIsNone(x)
                continue
            self.assertTrue(0 <= p["score"] <= 1)
            self.assertEqual(x["score"], p["score"])
            self.assertEqual(len(x["contributions"]), 27)
            total = self.batch["baseScore"] + sum(x["contributions"])
            self.assertAlmostEqual(total, p["score"], delta=1e-8)
        for key in ("note", "income"):
            vals = [r[key] if key == "note" else r["values"][key] for r in self.rows]
            self.assertIn(None, vals)
            self.assertTrue(any(vals))

    def test_demo_routing(self):
        for m, expected in [("Balanced", 36), ("Efficiency", 31), ("Coverage", 60)]:
            outcomes = {}
            for r in self.rows:
                p = r["prediction"]
                outcomes[r["id"]] = route(p["score"] if p else None, r["values"]["kycRiskScore"], m)
            self.assertEqual(list(outcomes.values()).count(True), expected)
            self.assertEqual(list(outcomes.values()).count(None), 3)
            self.assertIsNone(outcomes["LAB-014"])
            self.assertEqual(outcomes["LAB-004"], m == "Coverage")
            self.assertEqual(outcomes["LAB-083"], m != "Efficiency")
        self.assertEqual(len(self.sample["cases"]), 4)
        self.assertTrue(any(r["prediction"] and r["explanation"] is None
                            for r in self.sample["cases"]))

    def test_study_display(self):
        display = Tables()
        display.feed((ROOT / "ui/workspace.html").read_text(encoding="utf-8"))
        policies, importance = display.tables
        with (ROOT / "results/final_policy_metrics.csv").open() as f:
            table = list(csv.DictReader(f))
        app = (ROOT / "ui/workspace/app.js").read_text(encoding="utf-8")
        for record, cells in zip(table, policies[1:], strict=True):
            mode = record["mode"]
            self.assertEqual(float(record["threshold"]), THRESHOLDS[mode])
            self.assertRegex(app, mode.lower() + r": \{[^}]*threshold: " +
                             re.escape(record["threshold"]) + ",")
            self.assertEqual(cells, [
                mode, record["threshold"], f"{int(record['n_retained']):,}",
                f"{int(record['n_dismissed']):,}", f"{float(record['review_reduction']):.2%}",
                record["sar_retained"] + " / " + record["sar_positive_denominator"],
                record["high_sar_retained"] + " / " + record["high_sar_positive_denominator"],
            ])
        with (ROOT / "results/permutation_summary.csv").open() as f:
            for record, cells in zip(csv.DictReader(f), importance[1:], strict=True):
                self.assertEqual(cells, [
                    record["feature"], f"{float(record['mean_ap_decrease']):.4f}",
                    f"{float(record['descriptive_std_50_values']):.4f}",
                ])

