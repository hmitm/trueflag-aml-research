"""Original fold, model, threshold and evaluation methods for research inspection."""

import math
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    roc_auc_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    log_loss,
)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.neural_network import MLPClassifier
from .model_feasibility import make_pipeline, ids_digest, policy_counts

METRICS = ["average_precision", "roc_auc", "precision", "recall", "f1"]
MODES = ["Efficiency", "Balanced", "Coverage"]


def table(path, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    frame = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
    frame.to_csv(path, index=False, float_format="%.17g", lineterminator="\n")


def make_folds(X, y, priority, members, config, output):
    strata = y.astype(str) + "_" + priority
    outer = StratifiedKFold(
        n_splits=5, shuffle=True, random_state=config["folds"]["random_state"]
    )
    folds = {}
    inner = {}
    inner_rows = []
    strata_rows = []
    for fold, (train, val) in enumerate(outer.split(X, strata), 1):
        tr = X.index[train].tolist()
        va = X.index[val].tolist()
        assert len(tr) == 4800 and len(va) == 1200
        folds[fold] = (tr, va)
        it, iv = train_test_split(
            tr, test_size=0.15, random_state=20261018 + fold, stratify=strata.loc[tr]
        )
        itset, ivset = set(it), set(iv)
        it = [i for i in tr if i in itset]
        iv = [i for i in tr if i in ivset]
        assert len(it) == 4080 and len(iv) == 720 and not itset & ivset
        inner[fold] = (it, iv)
        for i in tr:
            inner_rows.append(
                {
                    "technical_row_id": i,
                    "outer_fold": fold,
                    "inner_role": "training" if i in itset else "stopping",
                    "inner_split_seed": 20261018 + fold,
                }
            )
        for scope, ids in [
            ("outer_training", tr),
            ("outer_validation", va),
            ("inner_training", it),
            ("inner_stopping", iv),
        ]:
            for s, n in strata.loc[ids].value_counts().sort_index().items():
                strata_rows.append(
                    {
                        "fold": fold,
                        "scope": scope,
                        "stratum": s,
                        "n": int(n),
                        "scope_n": len(ids),
                    }
                )
    revised = members.copy()
    revised["original_partition"] = revised.pop("partition")
    revised["evaluation_role"] = np.where(
        revised.original_partition.eq("model_development"),
        "development",
        "final_evaluation",
    )
    mapping = {i: f for f, (_, va) in folds.items() for i in va}
    revised["development_fold"] = (
        revised.technical_row_id.map(mapping)
        .fillna("")
        .astype(str)
        .str.replace(".0", "", regex=False)
    )
    revised["fold_seed"] = 20261018
    table(output / "evaluation_fold_manifest.csv", revised)
    table(output / "mlp_inner_manifest.csv", inner_rows)
    table(output / "fold_strata.csv", strata_rows)
    return folds, inner


def pipeline(name, config, fields, ids, seed):
    if name != "MLP":
        return make_pipeline(name, config, fields, ids)
    p = make_pipeline("LR", config, fields, ids)
    settings = config["models"]["MLP"].copy()
    settings["hidden_layer_sizes"] = tuple(settings["hidden_layer_sizes"])
    settings["random_state"] = np.random.RandomState(seed)
    p.set_params(estimator=MLPClassifier(**settings))
    return p


def preprocessing_check(p, name, train, valid, config):
    pre = p.named_steps["preprocessor"]
    guard = p.named_steps["fit_scope"]
    assert guard.fit_count_ == 1 and guard.fit_ids_sha256_ == ids_digest(train.index)
    record = {
        "fit_rows": len(train),
        "validation_rows": len(valid),
        "fit_ids_sha256": ids_digest(train.index),
        "validation_ids_sha256": ids_digest(valid.index),
        "fit_calls": guard.fit_count_,
        "input_columns": list(train),
        "output_columns": pre.get_feature_names_out().tolist(),
        "income_missing_fit": int(train.income.isna().sum()),
        "income_zero_fit": int(train.income.eq(0).sum()),
    }
    for col, cat in zip(
        config["categorical_columns"], pre.named_transformers_["categories"].categories_
    ):
        assert set(cat) == set(train[col])
    a, b = pre.transform(train), pre.transform(valid)
    assert a.shape[0] == len(train) and b.shape[0] == len(valid)
    if name in ["LR", "MLP"]:
        med = float(train.income.median())
        inc = pre.named_transformers_["income"]
        num = [c for c in train if c not in config["categorical_columns"] + ["income"]]
        scaler = pre.named_transformers_["numeric"]
        assert inc.named_steps["imputer"].statistics_[0] == med
        assert (
            inc.named_steps["scale"].n_samples_seen_
            == scaler.n_samples_seen_
            == len(train)
        )
        assert np.allclose(scaler.mean_, train[num].mean()) and np.allclose(
            scaler.var_, train[num].var(ddof=0)
        )
        assert np.allclose(
            inc.named_steps["scale"].mean_, [train.income.fillna(med).mean()]
        )
        assert np.allclose(
            inc.named_steps["scale"].var_, [train.income.fillna(med).var(ddof=0)]
        )
        sl = pre.output_indices_["income_missing"]
        assert np.array_equal(
            a[:, sl].ravel(), train.income.isna().astype(float)
        ) and np.array_equal(b[:, sl].ravel(), valid.income.isna().astype(float))
        assert np.isfinite(a).all() and np.isfinite(b).all()
        record.update(
            income_median=med,
            scaler_mean=scaler.mean_.tolist(),
            income_missing_indicator_verified=True,
        )
    else:
        num = [c for c in train if c not in config["categorical_columns"]]
        j = pre.output_indices_["numeric"].start + num.index("income")
        assert p.named_steps["estimator"].__sklearn_tags__().input_tags.allow_nan
        assert np.array_equal(
            a[:, j], train.income.to_numpy(), equal_nan=True
        ) and np.array_equal(b[:, j], valid.income.to_numpy(), equal_nan=True)
        record["native_nan_preserved"] = True
        if name == "HGB":
            assert (
                not p.named_steps["estimator"].do_early_stopping_
                and p.named_steps["estimator"].n_iter_ == 100
            )
    return record


def fit_mlp(p, X, y, epochs, stopping=None, config=None):
    # Pipeline's transformer slice fits the same guard and transforms as the final model.
    z = p[:-1].fit_transform(X, y)
    est = p.named_steps["estimator"]
    history = []
    best = math.inf
    best_epoch = None
    stale = 0
    zv = p[:-1].transform(stopping[0]) if stopping is not None else None
    for epoch in range(1, epochs + 1):
        est.partial_fit(z, y.to_numpy(), classes=np.array([0, 1]))
        if stopping is not None:
            loss = float(log_loss(stopping[1], est.predict_proba(zv), labels=[0, 1]))
            if not np.isfinite(loss):
                raise RuntimeError("Nonfinite inner-validation log loss")
            improved = loss < best - config["mlp_duration"]["min_improvement"]
            if improved:
                best = loss
                best_epoch = epoch
                stale = 0
            else:
                stale += 1
            history.append(
                {
                    "epoch": epoch,
                    "inner_log_loss": loss,
                    "qualifying_improvement": improved,
                    "selected_epoch_so_far": best_epoch,
                    "epochs_without_qualifying_improvement": stale,
                }
            )
            if stale >= config["mlp_duration"]["patience"]:
                break
    return best_epoch, history


def score(p, X):
    failures = []
    try:
        values = p.predict_proba(X)[:, list(p.classes_).index(1)]
    except Exception as exc:
        failures.append({"scope": "batch", "exception": repr(exc)})
        values = np.full(len(X), np.nan)
        for j, i in enumerate(X.index):
            try:
                values[j] = p.predict_proba(X.loc[[i]])[0, list(p.classes_).index(1)]
            except Exception as row_exc:
                failures.append({"technical_row_id": i, "exception": repr(row_exc)})
    valid = np.isfinite(values) & (values >= 0) & (values <= 1)
    values = np.where(valid, values, np.nan)
    return values, valid, failures


def classification(y, scores, valid):
    y = np.asarray(y)
    scores = np.asarray(scores)
    valid = np.asarray(valid)
    out = {
        "n_total": len(y),
        "n_scored": int(valid.sum()),
        "n_failed": int((~valid).sum()),
        "score_threshold": 0.5,
    }
    if not valid.any():
        return out | {k: None for k in METRICS + ["tn", "fp", "fn", "tp"]}
    labels = y[valid]
    pred = scores[valid] >= 0.5
    tn, fp, fn, tp = confusion_matrix(labels, pred, labels=[0, 1]).ravel()
    return out | {
        "average_precision": float(average_precision_score(labels, scores[valid]))
        if labels.sum()
        else None,
        "roc_auc": float(roc_auc_score(labels, scores[valid]))
        if len(set(labels)) == 2
        else None,
        "precision": float(precision_score(labels, pred, zero_division=0)),
        "recall": float(recall_score(labels, pred, zero_division=0)),
        "f1": float(f1_score(labels, pred, zero_division=0)),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def wilson(k, n):
    if not n:
        return None, None
    z = 1.959963984540054
    p = k / n
    d = 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    delta = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, center - delta), min(1.0, center + delta)


def operating(y, high, valid, retained):
    c = policy_counts(y, high, valid, retained)
    y = np.asarray(y, dtype=bool)
    valid = np.asarray(valid, dtype=bool)
    r = np.asarray(retained, dtype=bool) & valid
    d = valid & ~r
    tp = int((r & y).sum())
    fp = int((r & ~y).sum())
    fn = int((d & y).sum())
    tn = int((d & ~y).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = c["overall_sar_capture"]
    f1 = (
        2 * precision * recall / (precision + recall)
        if recall is not None and precision + recall
        else 0.0
    )
    c.update(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=precision,
        recall=recall,
        f1=f1,
        unprocessed_positive=int((~valid & y).sum()),
        unprocessed_negative=int((~valid & ~y).sum()),
        classification_convention="successful routes in confusion counts; operational recall includes failed positives as uncaptured",
    )
    for prefix, k, n in [
        ("overall", c["sar_retained"], c["sar_positive_denominator"]),
        ("high", c["high_sar_retained"], c["high_sar_positive_denominator"]),
    ]:
        c[prefix + "_capture_wilson_low"], c[prefix + "_capture_wilson_high"] = wilson(
            k, n
        )
    return c


def target_check(row, mode, config):
    tests = {
        k + "_target_met": row[k] is not None and row[k] >= v
        for k, v in config["policy_targets"][mode].items()
    }
    return tests | {"all_targets_met": all(tests.values())}


def choose_policies(frame, name, config):
    s = frame.score.to_numpy(dtype=float)
    # Archived tables already satisfy these preconditions. Reject malformed caller data.
    if not frame.priority_group.isin(["High", "Standard"]).all():
        raise ValueError("Unsupported priority")
    if np.isinf(s).any() or ((s < 0) | (s > 1)).any():
        raise ValueError("Score outside the unit interval")
    if "execution_status" in frame:
        if not np.array_equal(frame.execution_status.eq("processed"), np.isfinite(s)):
            raise ValueError("Conflicting score and execution status")
    v = np.isfinite(s)
    y = frame.SAR.to_numpy()
    high = frame.priority_group.eq("High").to_numpy()
    cutoffs = np.unique(np.r_[0.0, s[v], np.nextafter(1.0, np.inf)])
    sweep = []
    for t in cutoffs:
        sweep.append(
            {"model": name, "threshold": float(t), **policy_counts(y, high, v, s >= t)}
        )
    selected = {}
    rows = []
    for mode in ["Efficiency", "Balanced"]:
        floors = config["policy_targets"][mode]
        choices = [
            r
            for r in sweep
            if all(
                r[k] is not None and r[k] >= floors[k]
                for k in ["overall_sar_capture", "high_priority_sar_capture"]
            )
        ]
        if not choices:
            return sweep, [], None
        best = min(choices, key=lambda r: (-r["n_dismissed"], r["threshold"]))
        selected[mode] = best["threshold"]
    selected["Coverage"] = selected["Balanced"]
    assert selected["Coverage"] <= selected["Balanced"] <= selected["Efficiency"]
    for mode in MODES:
        retained = v & ((s >= selected[mode]) | (high if mode == "Coverage" else False))
        row = {
            "model": name,
            "mode": mode,
            "threshold": selected[mode],
            **operating(y, high, v, retained),
        }
        row.update(target_check(row, mode, config))
        rows.append(row)
    return sweep, rows, selected


def small_policy_checks(config):
    """Three focused guards for ties, failure denominators and undefined captures."""
    r = policy_counts(
        [1, 1, 0, 0],
        [True, False, True, False],
        [False, True, True, True],
        [True, True, False, False],
    )
    assert (
        r["review_reduction"] == 0.5
        and r["overall_sar_capture"] == 0.5
        and r["high_priority_sar_capture"] == 0
        and r["n_manual_review"] == 2
    )
    assert policy_counts([0], [False], [True], [False])["overall_sar_capture"] is None
    f = pd.DataFrame(
        {
            "score": [0.2, 0.2, 0.8, 0.8],
            "SAR": [0, 0, 1, 1],
            "priority_group": ["Standard", "Standard", "High", "High"],
        }
    )
    sweep, rows, ts = choose_policies(f, "fixture", config)
    assert ts["Efficiency"] == ts["Balanced"] == ts["Coverage"] == 0.8
    assert all(r["n_dismissed"] in [0, 2, 4] for r in sweep)
