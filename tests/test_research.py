"""Deterministic fixtures and saved-output checks. No model fitting."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from trueflag import model_selection as selection, model_refinement as refinement
from trueflag.csv_followup import priority
from trueflag.datarobot_cleaning import read_source
from trueflag.evidence import evidence_score
from trueflag.explanations import group, summary
from trueflag.policy import THRESHOLDS, route
from trueflag.retrieval import BM25
from trueflag.metrics import compare, confusion, ranking, rows
from trueflag.model_feasibility import ids_digest


def config(name):
    return json.loads((ROOT / "configs" / (name + "_v1.json")).read_text())


class ResearchTests(unittest.TestCase):
    def test_historical_selection_checks(self):
        selection.small_policy_checks(config("model_selection"))

    def test_corrupt_selection_inputs(self):
        for value, level, status in [
            (-0.1, "Standard", "processed"),
            (0.1, "Unknown", "processed"),
            (0.1, "High", "Not processed"),
        ]:
            df = pd.DataFrame(
                dict(
                    SAR=[1],
                    priority_group=[level],
                    score=[value],
                    execution_status=[status],
                )
            )
            with self.assertRaises(ValueError):
                selection.choose_policies(df, "fixture", config("model_selection"))

    def test_boundary(self):
        for mode, t in THRESHOLDS.items():
            self.assertTrue(route(t, 2, mode))
            self.assertFalse(route(float(np.nextafter(t, 0)), 2, mode))
            self.assertEqual(route(0.01, 3, mode), mode == "Coverage")
            self.assertIsNone(route(0.01, 4, mode, "unavailable"))
            for bad in [None, "3", 7, 1.5, -1, True, np.nan]:
                self.assertIsNone(route(0.1, bad, mode))
            for bad in [None, "0", True, np.inf, -0.001, 1.01, np.nan]:
                self.assertIsNone(route(bad, 3, mode))

    def test_priority(self):
        c = config("csv_followup_audit")
        for x in range(7):
            self.assertEqual(priority(str(x), c)[0], "High" if x >= 3 else "Standard")
        for value in ["bad", "-1", "3.5", "7", None]:
            self.assertEqual(priority(value, c)[0], "Unknown")

    def test_failed_score(self):
        class Invalid:
            classes_ = [0, 1]

            def predict_proba(self, X):
                return np.array([[0, 1.01], [1, -0.1], [0, np.nan], [0.8, 0.2]])

        values, valid, _ = selection.score(Invalid(), pd.DataFrame({"x": [0, 1, 2, 3]}))
        self.assertEqual(valid.tolist(), [False, False, False, True])
        counts = selection.operating([1, 0, 1, 1], [1, 1, 1, 1], valid, values >= 0.2)
        self.assertEqual(counts["n_manual_review"], 4)
        self.assertEqual(counts["high_priority_sar_capture"], 1 / 3)
        self.assertEqual(counts["review_reduction"], 0)

    def test_source_guard(self):
        with self.assertRaises(ValueError):
            read_source(Path(__file__), config("datarobot_cleaning"))

    def test_ranking_ties(self):
        self.assertEqual(
            ranking([(0.1, 1), (0.1, 0)]), dict(average_precision=0.5, roc_auc=0.5)
        )

    def test_grouping(self):
        self.assertEqual(
            group([1, -1, 0.5], ["state", "state", "income"], ["income", "state"]),
            [0.5, 0],
        )
        with self.assertRaises(ValueError):
            group([1], ["a"], ["b"])
        fields = [
            dict(name=str(j), contribution=v)
            for j, v in enumerate([0.3, 0.2, 0.1, -0.04])
        ]
        self.assertEqual(summary(fields)["fields"], ["0", "1", "3"])

    def test_retrieval(self):
        corpus = ["bank wire", "bank wire", "cash"]
        self.assertEqual([i for i, _ in BM25(corpus).query("wire", 2)], [0, 1])
        req = [
            dict(acceptable_chunk_ids=["a", "b"], requirement_id="1"),
            dict(acceptable_chunk_ids=["c"], requirement_id="2"),
        ]
        self.assertEqual(evidence_score(req, ["b"])["coverage"], 0.5)
        self.assertTrue(evidence_score(req, ["b", "c"])["complete"])

    def test_refinement_choice(self):
        c = config("model_refinement")
        c["base_configuration"] = config("model_selection")
        refinement.assert_config(c)
        candidates = []
        for row in rows("candidate_decisions"):
            candidates.append(
                dict(
                    candidate_id=row["candidate_id"],
                    mean_fold_ap=float(row["mean_fold_ap"]),
                    balanced_dismissed=int(row["balanced_dismissed"]),
                    eligible=row["eligible"] == "True",
                )
            )
        self.assertEqual(len(candidates), 12)
        self.assertEqual(refinement.choose(candidates, c)["candidate_id"], "RF_base")
        tied = [
            dict(candidate_id=k, eligible=True, balanced_dismissed=1, mean_fold_ap=a)
            for k, a in [("RF_base", 0.5 + 5e-13), ("LR_base", 0.5)]
        ]
        self.assertEqual(refinement.choose(tied, c)["candidate_id"], "LR_base")
        self.assertIsNone(refinement.choose([], c))
        family, settings = refinement.effective(c, "RF_leaf10", 20261004)
        self.assertEqual(settings["models"][family]["min_samples_leaf"], 10)
        self.assertEqual(c["base_configuration"]["models"]["RF"]["min_samples_leaf"], 5)

    def test_metrics_helpers(self):
        self.assertEqual(ranking([(1, 1), (0, 0)])["roc_auc"], 1)
        self.assertEqual(ranking([(0, 1), (1, 0)])["roc_auc"], 0)
        with self.assertRaises(ValueError):
            ranking([(0, 1)])
        counted = confusion([(True, 1), (False, 1), (False, 0), (True, 0)])
        self.assertEqual(counted, dict(tp=1, fp=1, fn=1, tn=1,
                                       precision=0.5, recall=0.5, f1=0.5, f2=0.5))
        compare({"f1": "0.5"}, {"f1": counted["f1"]})
        with self.assertRaises(ValueError):
            compare({"tp": "2"}, {"tp": counted["tp"]})

    def test_feature_contract(self):
        schema = config("datarobot_cleaning")
        excluded = {"SAR", "csrNotes", "ALERT", "indCustReqRefund90d"}
        metadata = {"source_sha256", "source_record_number", "technical_row_id"}
        fields = schema["proposed_structured_predictors"]
        self.assertEqual(set(schema["proposed_exclusions"]), excluded | metadata)
        self.assertEqual(len(set(schema["original_fields"])), 31)
        self.assertEqual(fields, [f for f in schema["original_fields"] if f not in excluded])
        self.assertEqual(len(fields), 27)
        self.assertEqual(set(fields), {r["feature"] for r in rows("permutation_summary")})
        self.assertTrue({"income", "PEP", "state", "kycRiskScore"} <= set(fields))
        self.assertTrue(set(fields).isdisjoint(
            excluded | metadata | {"priority_group", "partition", "fold", "review_status"}
        ))

    def test_pipelines_and_fold_guard(self):
        cfg = config("model_selection")
        fields = config("datarobot_cleaning")["proposed_structured_predictors"]
        categories = cfg["categorical_columns"]
        self.assertEqual(categories, ["state", "kycRiskScore"])
        names = dict(LR="LogisticRegression", RF="RandomForestClassifier",
                     HGB="HistGradientBoostingClassifier", MLP="MLPClassifier")
        self.assertEqual(set(cfg["models"]), set(names))
        ids = ["first", "second"]
        features = pd.DataFrame(index=ids, columns=fields)
        target = pd.Series([0, 1], index=ids)
        for name, expected in cfg["models"].items():
            with self.subTest(model=name):
                pipe = selection.pipeline(name, cfg, fields, ids, cfg["primary_seed"])
                steps = pipe.named_steps
                self.assertEqual(list(steps), ["fit_scope", "preprocessor", "estimator"])
                guard = steps["fit_scope"]
                self.assertEqual(guard.allowed_ids, tuple(ids))
                # Only exercise the ID checker. No transformer statistics or model fit.
                for x, y in [(features[::-1], target), (features, target[::-1]),
                             (features, None), (features.rename(index={"first": "other"}), target)]:
                    with self.assertRaises(AssertionError):
                        guard.fit(x, y)
                guard.fit(features, target)
                self.assertEqual(guard.fit_ids_sha256_, ids_digest(ids))
                self.assertEqual(guard.fit_count_, 1)
                with self.assertRaises(AssertionError):
                    guard.fit(features, target)

                pre = steps["preprocessor"]
                self.assertEqual(pre.remainder, "drop")
                columns = {key: cols for key, _, cols in pre.transformers}
                transforms = {key: obj for key, obj, _ in pre.transformers}
                self.assertEqual(columns["categories"], categories)
                self.assertEqual(transforms["categories"].handle_unknown, "ignore")
                self.assertFalse(transforms["categories"].sparse_output)
                numeric = [f for f in fields if f not in categories]
                if name in ("RF", "HGB"):
                    self.assertEqual(columns, dict(categories=categories, numeric=numeric))
                    self.assertEqual(transforms["numeric"], "passthrough")
                    self.assertTrue(steps["estimator"].__sklearn_tags__().input_tags.allow_nan)
                else:
                    numeric.remove("income")
                    self.assertEqual(columns, dict(categories=categories, numeric=numeric,
                                                   income=["income"], income_missing=["income"]))
                    self.assertEqual(type(transforms["numeric"]).__name__, "StandardScaler")
                    self.assertEqual(transforms["income"]["imputer"].strategy, "median")
                    self.assertEqual(type(transforms["income"]["scale"]).__name__, "StandardScaler")
                    self.assertEqual(transforms["income_missing"].features, "all")
                self.assertEqual(type(steps["estimator"]).__name__, names[name])
                actual = steps["estimator"].get_params(deep=False)
                for key, value in expected.items():
                    if key == "hidden_layer_sizes":
                        value = tuple(value)
                    self.assertEqual(actual[key], value, key)
                if name == "MLP":
                    seeded = np.random.RandomState(cfg["primary_seed"])
                    self.assertIsInstance(actual["random_state"], np.random.RandomState)
                    np.testing.assert_array_equal(
                        actual["random_state"].get_state()[1], seeded.get_state()[1]
                    )
                if name == "RF":
                    self.assertEqual(actual["n_estimators"], 300)
                    self.assertEqual(actual["min_samples_leaf"], 5)


if __name__ == "__main__":
    unittest.main()
