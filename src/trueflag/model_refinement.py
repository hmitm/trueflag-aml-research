"""Candidate definitions and pooled comparison from the refinement run."""

from copy import deepcopy
import math
import numpy as np
import pandas as pd
from . import model_selection as base

NEW_IDS = [
    "RF_leaf1",
    "RF_leaf10",
    "MLP_small",
    "MLP_large",
    "MLP_alpha_0p001",
    "MLP_alpha_0p1",
    "MLP_seed_ensemble",
    "TabResNet_small",
]
BASE_IDS = ["LR_base", "RF_base", "HGB_base", "MLP_base"]
CLASS_METRICS = ["average_precision", "roc_auc", "precision", "recall", "f1", "f2"]


def assert_config(c):
    assert set(c["candidates"]) == set(NEW_IDS) and set(c["baseline_map"]) == set(
        BASE_IDS
    )
    changes = {
        "RF_leaf1": ("RF", {"min_samples_leaf": 1}),
        "RF_leaf10": ("RF", {"min_samples_leaf": 10}),
        "MLP_small": ("MLP", {"hidden_layer_sizes": [32, 16]}),
        "MLP_large": ("MLP", {"hidden_layer_sizes": [128, 64]}),
        "MLP_alpha_0p001": ("MLP", {"alpha": 0.001}),
        "MLP_alpha_0p1": ("MLP", {"alpha": 0.1}),
    }
    for n, (family, change) in changes.items():
        assert c["candidates"][n] == {"family": family, "changes": change}
    assert c["candidates"]["MLP_seed_ensemble"]["member_seeds"] == [
        20261004,
        20261005,
        20261006,
    ]
    assert c["selection"]["tie_order"] == [
        "LR_base",
        "HGB_base",
        "RF_base",
        "MLP_base",
        "RF_leaf1",
        "RF_leaf10",
        "MLP_small",
        "MLP_large",
        "MLP_alpha_0p001",
        "MLP_alpha_0p1",
        "MLP_seed_ensemble",
        "TabResNet_small",
    ]
    assert c["primary_seed"] == 20261004 and c["additional_winner_seeds"] == [
        20261005,
        20261006,
    ]
    a = c["residual_network"]
    assert (
        a["width"],
        a["blocks"],
        a["dropout"],
        a["learning_rate"],
        a["weight_decay"],
        a["batch_size"],
        a["device"],
        a["dtype"],
        a["threads"],
    ) == (64, 2, 0.1, 0.001, 0.01, 128, "cpu", "float32", 1)


def effective(c, candidate, seed):
    cfg = deepcopy(c["base_configuration"])
    family = c["baseline_map"].get(candidate) or c["candidates"][candidate]["family"]
    if family in ["RF", "MLP"]:
        cfg["models"][family].update(
            c["candidates"].get(candidate, {}).get("changes", {})
        )
        if family == "RF":
            cfg["models"]["RF"]["random_state"] = seed
    return family, cfg


def pipeline(c, candidate, ids, columns, seed):
    family, cfg = effective(c, candidate, seed)
    p = base.pipeline(
        "MLP" if family == "TabResNet" else family, cfg, columns, ids, seed
    )
    if family == "TabResNet":
        from .tabular_residual import TabularResidualClassifier

        a = c["residual_network"]
        p.set_params(
            estimator=TabularResidualClassifier(
                seed=seed,
                width=a["width"],
                blocks=a["blocks"],
                dropout=a["dropout"],
                learning_rate=a["learning_rate"],
                weight_decay=a["weight_decay"],
                batch_size=a["batch_size"],
            )
        )
    return p


def fit_residual(p, X, y, epochs, stopping=None, c=None):
    z = p[:-1].fit_transform(X, y)
    e = p.named_steps["estimator"]
    history = []
    best = math.inf
    chosen = None
    stale = 0
    zv = p[:-1].transform(stopping[0]) if stopping else None
    for epoch in range(1, epochs + 1):
        e.partial_fit(z, y.to_numpy())
        if stopping:
            loss = e.validation_log_loss(zv, stopping[1].to_numpy())
            assert np.isfinite(loss)
            improved = loss < best - 0.0001
            if improved:
                best = loss
                chosen = epoch
                stale = 0
            else:
                stale += 1
            history.append(
                {
                    "epoch": epoch,
                    "inner_log_loss": loss,
                    "qualifying_improvement": improved,
                    "selected_epoch_so_far": chosen,
                    "epochs_without_qualifying_improvement": stale,
                }
            )
            if stale >= 20:
                break
    return chosen, history


def plus_f2(row):
    row = dict(row)
    if row.get("tp") is None:
        return row | {
            "f2": None,
            "classification_population": "successfully scored cases only",
        }
    tp, fp, fn = row["tp"], row["fp"], row["fn"]
    row.update(
        precision=tp / (tp + fp) if tp + fp else 0.0,
        recall=tp / (tp + fn) if tp + fn else 0.0,
        f1=2 * tp / (2 * tp + fn + fp) if 2 * tp + fn + fp else 0.0,
        f2=5 * tp / (5 * tp + 4 * fn + fp) if 5 * tp + 4 * fn + fp else 0.0,
        classification_population="successfully scored cases only",
    )
    if "classification_convention" in row:
        row["classification_convention"] = (
            "Confusion/F1/F2/Precision/Recall use successful scores only; overall/high operational capture retains failed cases in denominators."
        )
    return row


def classification(p):
    s = p.score.to_numpy(dtype=float)
    return plus_f2(base.classification(p.SAR, s, np.isfinite(s)))


def reused_predictions(c, prior_pred):
    rows = []
    for cid, model in c["baseline_map"].items():
        p = prior_pred.loc[
            prior_pred.model.eq(model) & prior_pred.seed.eq(20261004)
        ].copy()
        p["candidate_id"] = cid
        p["run_id"] = cid + "_seed20261004"
        p["prediction_origin"] = "reused_primary"
        rows.append(p.drop(columns="model"))
    members = [
        prior_pred.loc[prior_pred.model.eq("MLP") & prior_pred.seed.eq(s)]
        .sort_values(["fold", "technical_row_id"])
        .reset_index(drop=True)
        for s in [20261004, 20261005, 20261006]
    ]
    for p in members:
        assert (
            len(p) == 6000
            and p.technical_row_id.nunique() == 6000
            and p.execution_status.eq("processed").all()
            and np.isfinite(p.score).all()
        )
        for col in ["technical_row_id", "fold", "SAR", "priority_group"]:
            assert p[col].equals(members[0][col])
    p = members[0].copy()
    p["score"] = np.mean(np.column_stack([m.score for m in members]), axis=1)
    p["candidate_id"] = "MLP_seed_ensemble"
    p["run_id"] = "MLP_seed_ensemble_fixed3"
    p["role"] = "primary"
    p["prediction_origin"] = "derived_equal_weight_mean"
    rows.append(p.drop(columns="model"))
    return rows


def summaries(pred, c):
    fold_rows = []
    pooled = []
    policies = []
    fold_policies = []
    choices = []
    for cid, p in pred.groupby("candidate_id", sort=False):
        for f, g in p.groupby("fold"):
            fold_rows.append(
                {
                    "candidate_id": cid,
                    "seed": int(g.seed.iloc[0]),
                    "fold": int(f),
                    **classification(g),
                }
            )
        pooled.append({"candidate_id": cid, **classification(p)})
        _, pr, thresholds = base.choose_policies(p, cid, c["base_configuration"])
        policies.extend({"candidate_id": cid, **plus_f2(r)} for r in pr)
        for f, g in p.groupby("fold"):
            if not thresholds:
                continue
            for mode in base.MODES:
                s = g.score.to_numpy(dtype=float)
                v = np.isfinite(s)
                h = g.priority_group.eq("High").to_numpy()
                r = v & ((s >= thresholds[mode]) | (h if mode == "Coverage" else False))
                fold_policies.append(
                    {
                        "candidate_id": cid,
                        "fold": int(f),
                        "mode": mode,
                        "threshold": thresholds[mode],
                        **plus_f2(base.operating(g.SAR, h, v, r)),
                    }
                )
        good = bool(
            len(p) == 6000
            and p.technical_row_id.nunique() == 6000
            and p.execution_status.eq("processed").all()
        )
        bal = next((r for r in pr if r["mode"] == "Balanced"), None)
        aps = [
            r["average_precision"]
            for r in fold_rows
            if r["candidate_id"] == cid and r["average_precision"] is not None
        ]
        choices.append(
            {
                "candidate_id": cid,
                "eligible": bool(
                    good and len(pr) == 3 and all(r["all_targets_met"] for r in pr)
                ),
                "all_primary_scores_valid": good,
                "balanced_dismissed": bal["n_dismissed"] if bal else None,
                "balanced_review_reduction": bal["review_reduction"] if bal else None,
                "mean_fold_ap": float(np.mean(aps)) if len(aps) == 5 else None,
                "thresholds": thresholds,
            }
        )
    summary = []
    ff = pd.DataFrame(fold_rows)
    for cid, f in ff.groupby("candidate_id", sort=False):
        for metric in CLASS_METRICS:
            values = pd.to_numeric(f[metric])
            summary.append(
                {
                    "candidate_id": cid,
                    "metric": metric,
                    "mean": float(values.mean()) if values.notna().any() else None,
                    "fold_std_ddof1": float(values.std(ddof=1))
                    if values.notna().sum() > 1
                    else None,
                    "folds_with_metric": int(values.notna().sum()),
                }
            )
    return fold_rows, pooled, policies, fold_policies, choices, summary


def choose(choices, c):
    eligible = [r for r in choices if r["eligible"]]
    if not eligible:
        return None
    best_count = max(r["balanced_dismissed"] for r in eligible)
    same_count = [r for r in eligible if r["balanced_dismissed"] == best_count]
    best_ap = max(r["mean_fold_ap"] for r in same_count)
    tied = [
        r
        for r in same_count
        if best_ap - r["mean_fold_ap"] <= c["selection"]["ap_tie_tolerance"]
    ]
    return min(tied, key=lambda r: c["selection"]["tie_order"].index(r["candidate_id"]))
