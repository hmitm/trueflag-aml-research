"""Read aggregate tables and evaluate binary rankings on supplied pairs."""

import csv
from itertools import groupby
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def rows(name):
    with (ROOT / "results" / f"{name}.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def compare(table, observed):
    for key, value in observed.items():
        check(
            math.isclose(float(table[key]), value, rel_tol=0, abs_tol=1e-12),
            f"Mismatch in {key}",
        )


def ranking(scored):
    """Positive-class AP by tied score groups and AUC with half credit on ties."""
    positives = sum(y for _, y in scored)
    negatives = len(scored) - positives
    check(0 < positives < len(scored), "Both classes required")
    tp = fp = wins = 0
    ap = 0.0
    for _, group in groupby(sorted(scored, reverse=True), key=lambda r: r[0]):
        labels = [y for _, y in group]
        p = sum(labels)
        n = len(labels) - p
        wins += p * (negatives - fp - n / 2)
        tp += p
        fp += n
        ap += p / positives * tp / (tp + fp)
    return dict(average_precision=ap, roc_auc=wins / (positives * negatives))


def confusion(pairs):
    tp = sum(keep and y for keep, y in pairs)
    tn = sum(not keep and not y for keep, y in pairs)
    fp = sum(keep and not y for keep, y in pairs)
    fn = sum(not keep and y for keep, y in pairs)
    return dict(
        tp=tp,
        tn=tn,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp),
        recall=tp / (tp + fn),
        f1=2 * tp / (2 * tp + fp + fn),
        f2=5 * tp / (5 * tp + fp + 4 * fn),
    )
