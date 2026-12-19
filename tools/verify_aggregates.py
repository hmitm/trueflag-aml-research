"""Audit TrueFlag's published summary arithmetic without loading any individual observations.

Run with Python 3.11+ and the repository root as the sole argument, or run from
that root with no argument. Standard library only. Never imports project code.
"""

import argparse
import csv
import json
import math
from pathlib import Path
from statistics import NormalDist


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(row, key, expected):
    found = float(row[key])
    require(math.isclose(found, expected, rel_tol=0, abs_tol=1e-12),
            f"{row['candidate_id']} {row.get('mode', 'diagnostic')} {key}: "
            f"found {found}, expected {expected}")


def wilson(hits, total):
    z = NormalDist().inv_cdf(0.975)
    p = hits / total
    d = 1 + z*z/total
    center = (p + z*z/(2*total)) / d
    radius = z * math.sqrt(p*(1-p)/total + z*z/(4*total**2)) / d
    return max(0, center-radius), min(1, center+radius)


def classification(row, n, pos):
    tp, fp, fn, tn = (int(row[k]) for k in ('tp', 'fp', 'fn', 'tn'))
    require(min(tp, fp, fn, tn) >= 0 and tp+fp+fn+tn == n and tp+fn == pos,
            f"Invalid confusion counts for {row['candidate_id']}")
    for key, target in dict(n_total=n, n_scored=n, n_failed=0,
                            precision=tp/(tp+fp), recall=tp/pos,
                            f1=2*tp/(2*tp+fp+fn), f2=5*tp/(5*tp+fp+4*fn)).items():
        number(row, key, target)
    if "mode" not in row:
        number(row, "score_threshold", 0.5)
        for metric in ("roc_auc", "average_precision"):
            require(0 <= float(row[metric]) <= 1, f"Out-of-range {metric}")
    return tp, fp, fn, tn


def policy(row, pop, floors):
    n, pos, high, high_pos = pop
    tp, fp, fn, tn = classification(row, n, pos)
    h, hp = int(row["high_cases_retained"]), int(row["high_sar_retained"])
    require(0 <= hp <= high_pos and 0 <= h-hp <= high-high_pos and
            0 <= tp-hp <= pos-high_pos and 0 <= fp-h+hp <= n-high-pos+high_pos,
            "Inconsistent subgroup totals")
    counts = dict(n_retained=tp+fp, n_dismissed=tn+fn, n_manual_review=tp+fp,
                  sar_positive_denominator=pos, sar_retained=tp,
                  sar_missed_dismissed=fn, sar_failed=0, high_case_denominator=high,
                  high_sar_positive_denominator=high_pos,
                  high_sar_missed_dismissed=high_pos-hp, high_sar_failed=0,
                  unprocessed_positive=0, unprocessed_negative=0)
    rates = dict(review_reduction=(tn+fn)/n, overall_sar_capture=tp/pos,
                 high_priority_sar_capture=hp/high_pos)
    for key, value in (counts | rates).items():
        number(row, key, value)
    for name, hits, total in (("high", hp, high_pos), ("overall", tp, pos)):
        lo, hi = wilson(hits, total)
        number(row, name+"_capture_wilson_low", lo)
        number(row, name+"_capture_wilson_high", hi)
    for key, value in rates.items():
        require(value >= floors[key] and row[key+"_target_met"] == "True",
                f"Target failed: {row['candidate_id']} {row['mode']} {key}")
    require(row["all_targets_met"] == "True", "Unexpected eligibility flag")
    return tp+fp, tp, h, hp


def main(root):
    def cfg(name):
        return json.loads((root/"configs"/f"{name}_v1.json").read_text(encoding="utf-8"))

    def read(name, keys, expected):
        with (root/"results"/f"{name}.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        index = {tuple(r[k] for k in keys): r for r in rows}
        require(len(index) == len(rows) and set(index) == expected,
                f"Missing, duplicate or unexpected identities in {name}")
        return index

    ids = cfg("model_refinement")["selection"]["tie_order"]
    floors = cfg("model_selection")["policy_targets"]
    require(len(set(ids)) == len(ids) == 12 and
            set(floors) == {"Efficiency", "Balanced", "Coverage"}, "Scope mismatch")
    keys = {(name,) for name in ids}
    model = ["candidate_id"]
    choices = read("candidate_decisions", model, keys)
    for r in read("pooled_classification", model, keys).values():
        classification(r, 6000, 616)
    rf = "RF_base"
    diag = read("final_default_classification", model, {(rf,)})[rf,]
    classification(diag, 4000, 410)
    modes = model + ["mode"]
    dev = read("development_policy_metrics", modes, {(i, m) for i in ids for m in floors})
    ev = read("final_policy_metrics", modes, {(rf, m) for m in floors})

    def triplet(table, name, pop):
        e, b, c = (table[name, mode] for mode in ("Efficiency", "Balanced", "Coverage"))
        require(1 >= float(e["threshold"]) >= float(b["threshold"]) >= 0,
                "Unexpected thresholds")
        number(c, "threshold", float(b["threshold"]))
        efficiency, balanced, coverage = (policy(r, pop, floors[r["mode"]]) for r in (e, b, c))
        require(all(a <= z for a, z in zip(efficiency, balanced)), "Unexpected routing order")
        n, p, h, hp = balanced
        require(coverage == (n + pop[2] - h, p + pop[3] - hp, pop[2], pop[3]),
                f"Coverage override mismatch: {name}")
        return efficiency, balanced, coverage

    for name in ids:
        triplet(dev, name, (6000, 616, 888, 95))
        row = choices[name,]
        require(row["eligible"] == row["all_primary_scores_valid"] == "True",
                f"Unexpected eligibility: {name}")
        n = int(dev[name, "Balanced"]["n_dismissed"])
        number(row, "balanced_dismissed", n)
        number(row, "balanced_review_reduction", n/6000)
        require(0 <= float(row["mean_fold_ap"]) <= 1, "Invalid mean AP")
    ranks = sorted(((int(row["balanced_dismissed"]), name)
                    for (name,), row in choices.items()), reverse=True)
    require(ranks[:2] == [(4638, rf), (4637, "RF_leaf1")], "Selection changed")
    print("PASS: 12 configurations, 36 development policies, RF_base ahead by one dismissal.")
    for mode in floors:
        number(ev[rf, mode], "threshold", float(dev[rf, mode]["threshold"]))
    retained = triplet(ev, rf, (4000, 410, 611, 56))
    require(retained == ((934, 378, 144, 52), (1004, 400, 155, 56), (1460, 400, 611, 56)),
            "Frozen evaluation totals changed")
    print("PASS: 3 evaluation policies, Wilson intervals, 13 diagnostic confusion tables.")
    fields = cfg("datarobot_cleaning")["proposed_structured_predictors"]
    require(len(set(fields)) == len(fields) == 27, "Predictor set changed")
    perm = read("permutation_summary", ["feature"], {(field,) for field in fields})
    drops = []
    for row in perm.values():
        drop = float(row["mean_ap_decrease"])
        require(int(row["count"]) == 50 and float(row["min"]) <= drop <= float(row["max"]),
                f"Invalid permutation summary: {row['feature']}")
        drops.append(drop)
    require(drops[:6] == sorted(drops, reverse=True)[:6], "Top-six chart ordering changed")
    print("PASS: 27 permutation summaries and top-six chart ordering.")
    print("Scope: arithmetic and consistency of saved aggregates only. No alert-level labels,")
    print("ranking recomputation, training, SHAP generation or independent evaluation.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path.cwd())
    try:
        main(parser.parse_args().root)
    except (ValueError, OSError, TypeError, KeyError, ArithmeticError, csv.Error) as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
