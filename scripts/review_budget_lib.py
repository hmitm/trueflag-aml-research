"""Separate fixed-budget sensitivity analysis. These ranks do not drive the UI."""

import math, hashlib
import numpy as np


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keys_for(ids, prefix="review_budget_v1|1729|"):
    return np.array(
        [hashlib.sha256((prefix + str(i)).encode("utf-8")).hexdigest() for i in ids]
    )


def rank_order(scores, ids, keys, draw_slots=None):
    slots = np.arange(len(scores)) if draw_slots is None else draw_slots
    return np.lexsort((slots, ids, keys, -np.asarray(scores, dtype=np.float64)))


def select(scores, ids, keys, K, diagnostic=False):
    n = len(scores)
    require(0 <= K <= n, "K outside population")
    order = rank_order(scores, ids, keys)
    r = np.zeros(n, dtype=bool)
    r[order[:K]] = True
    boundary = float(scores[order[K - 1]]) if K else None
    size = int((scores == boundary).sum()) if K else 0
    held = int((r & (scores == boundary)).sum()) if K else 0
    meta = {
        "boundary_score": boundary,
        "boundary_tie_split": bool(0 < held < size),
        "boundary_group_size": size,
        "boundary_group_retained": held,
        "tie_seed": 1729,
    }
    if diagnostic:
        if not K:
            t = float(np.nextafter(np.max(scores), np.inf))
        elif meta["boundary_tie_split"]:
            higher = scores[scores > boundary]
            t = (
                float(higher.min())
                if len(higher)
                else float(np.nextafter(np.max(scores), np.inf))
            )
        else:
            t = boundary
        require(np.isfinite(t), "Nonfinite diagnostic threshold")
        r = scores >= t
        meta["threshold"] = t
        meta["unused_budget_slots"] = int(K - r.sum())
    return r, order, meta


def wilson(k, n, z=1.959963984540054):
    if not n:
        return None, None
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    delta = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, center - delta), min(1.0, center + delta)


def measures(y, h, r):
    y = np.asarray(y) == 1
    h = np.asarray(h, dtype=bool)
    r = np.asarray(r, dtype=bool)
    n = len(y)
    positive = int(y.sum())
    highpos = int((y & h).sum())
    tp = int((r & y).sum())
    fp = int((r & ~y).sum())
    fn = int((~r & y).sum())
    tn = int((~r & ~y).sum())
    hr = int((r & y & h).sum())
    hm = int((~r & y & h).sum())
    lo, hi = wilson(tp, positive)
    hl, hh = wilson(hr, highpos)
    return {
        "N": n,
        "n_retained": int(r.sum()),
        "n_dismissed": int((~r).sum()),
        "TP": tp,
        "FP": fp,
        "FN": fn,
        "TN": tn,
        "sar_retained": tp,
        "sar_missed": fn,
        "sar_positive_denominator": positive,
        "high_sar_retained": hr,
        "high_sar_missed": hm,
        "high_sar_positive_denominator": highpos,
        "actual_review_reduction": int((~r).sum()) / n if n else None,
        "overall_sar_capture": tp / positive if positive else None,
        "high_priority_sar_capture": hr / highpos if highpos else None,
        "overall_capture_wilson_low": lo,
        "overall_capture_wilson_high": hi,
        "high_capture_wilson_low": hl,
        "high_capture_wilson_high": hh,
    }
