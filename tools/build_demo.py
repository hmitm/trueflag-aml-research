"""Build a fictional batch from fixed seeds. No study inputs, trained files or network."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import sys
from types import SimpleNamespace

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import OneHotEncoder

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from trueflag.explanations import tree_values

FIELDS = json.loads((ROOT / "configs/datarobot_cleaning_v1.json").read_text())[
    "proposed_structured_predictors"
]
CATEGORIES = ["state", "kycRiskScore"]
NUMERIC = [k for k in FIELDS if k not in CATEGORIES]
STATES = "AZ CO IL ME NC OR PA UT WI".split()
MODEL = "DEMO-RF96-V1"
SCHEMA = "trueflag-batch-v1"


def fictional(rng):
    """Invent internally related amounts and counts, with no observed distributions."""
    integer = rng.randint
    kyc = rng.choice([0, 1, 1, 2, 2, 2, 3, 4, 5, 6])
    purchases = integer(7, 104)
    average = integer(630, 17450) / 100
    spend = round(average * purchases, 2)
    credits = rng.choice([0, 1, 1, 2, 3, 5, 7, 9])
    cash = integer(0, 4)
    payments = cash + integer(1, 8)
    extra = rng.choice([0, 0, 0, 0, integer(20, 840)])
    refund_count = rng.choice([0, 0, 0, 1, 2, 3])
    return dict(
        kycRiskScore=kyc,
        income=rng.choice([None, 0] + [integer(240, 1850) * 100 for _ in range(15)]),
        tenureMonths=integer(1, 212),
        creditScore=integer(465, 833),
        state=rng.choice(STATES),
        nbrPurchases90d=purchases,
        avgTxnSize90d=average,
        totalSpend90d=spend,
        nbrDistinctMerch90d=integer(1, min(35, purchases)),
        nbrMerchCredits90d=credits,
        nbrMerchCreditsRndDollarAmt90d=integer(0, credits),
        totalMerchCred90d=credits * integer(12, 390),
        nbrMerchCreditsWoOffsettingPurch=integer(0, credits),
        nbrPayments90d=payments,
        totalPaymentAmt90d=round(spend + extra if extra else spend * rng.uniform(.4, 1), 2),
        overpaymentAmt90d=extra,
        overpaymentInd90d=int(extra > 0),
        nbrCustReqRefunds90d=refund_count,
        totalRefundsToCust90d=refund_count * integer(8, 275),
        nbrPaymentsCashLike90d=cash,
        maxRevolveLine=integer(15, 225) * 100,
        indOwnsHome=integer(0, 1),
        nbrInquiries1y=integer(0, 7),
        nbrCollections3y=integer(0, 4),
        nbrWebLogins90d=integer(1, 169),
        nbrPointRed90d=integer(0, 12),
        PEP=int(rng.random() < .025),
    )


def toy_target(x, rng):
    # Arbitrary teaching signal unrelated to reporting outcomes.
    logit = (
        -4.1 + 1.9 * (x["totalMerchCred90d"] > 950)
        + 1.05 * x["overpaymentInd90d"] + .5 * x["nbrCustReqRefunds90d"]
        + .7 * (x["nbrPaymentsCashLike90d"] >= 3)
        + .32 * x["nbrMerchCreditsWoOffsettingPurch"]
        + .45 * (x["kycRiskScore"] >= 4)
    )
    return int(rng.random() < 1 / (1 + math.exp(-logit)))


def note(i, row):
    if i % 4 == 0:
        return None
    if row["nbrCustReqRefunds90d"]:
        return "Practice file. A caller asked when a refund would appear in the next billing cycle."
    if row["overpaymentInd90d"]:
        return "Practice file. A caller asked whether a credit balance changes the next payment."
    return "Practice file. The account holder asked for an itemized purchase list."


def record_digest(batch, row):
    """Bind a score and grouped values to one ordered input. Excludes free text."""
    def token(x):
        if x is None:
            return "~"
        if isinstance(x, str):
            return x
        return struct.pack(">d", x).hex()

    pred, explanation = row["prediction"], row["explanation"]
    values = [batch["schema"], batch["batchId"], batch["modelId"], row["id"],
              *batch["fields"], *batch["encoded"], batch["baseScore"],
              *(row["values"][k] for k in batch["fields"]),
              pred["score"] if pred else None,
              *(explanation["contributions"] if explanation else [None])]
    return hashlib.sha256("|".join(map(token, values)).encode("ascii")).hexdigest()


def generate():
    fit_rng, batch_rng = random.Random(11703), random.Random(95302)
    training = [fictional(fit_rng) for _ in range(4096)]
    target = [toy_target(x, fit_rng) for x in training]
    records = [fictional(batch_rng) for _ in range(84)]
    # Missing optional income is intentional. Zero and missing are different.
    records[0]["income"] = None
    records[13]["kycRiskScore"] = 4  # High priority still requires a usable score.
    assert all(list(x) == FIELDS for x in training + records)
    median = float(np.median([x["income"] for x in training if x["income"] is not None]))
    encoder = OneHotEncoder(sparse_output=False, handle_unknown="error")

    def categories(rows):
        return [[x[k] for k in CATEGORIES] for x in rows]

    encoder.fit(categories(training))
    encoded = list(encoder.get_feature_names_out(CATEGORIES)) + NUMERIC
    mapping = [field for field, levels in zip(CATEGORIES, encoder.categories_)
               for _ in levels] + NUMERIC
    assert len(encoded) == len(mapping) == 41 and set(mapping) == set(FIELDS)

    def matrix(rows):
        numbers = [[median if x[k] is None else x[k] for k in NUMERIC] for x in rows]
        return np.column_stack((encoder.transform(categories(rows)), numbers))

    forest = RandomForestClassifier(n_estimators=96, max_depth=8, min_samples_leaf=8,
                                    random_state=8403, n_jobs=1)
    forest.fit(matrix(training), target)
    # Exercise unavailable-score handling without inventing a prediction or a vector.
    withheld = {13, 39, 66}
    features = matrix([x for i, x in enumerate(records) if i not in withheld])
    context = SimpleNamespace(forest=forest, positive=list(forest.classes_).index(1),
                              mapping=mapping, fields=FIELDS)
    scores = forest.predict_proba(features)[:, context.positive]
    base, vectors = tree_values(context, features, scores)
    errors = [abs(base + sum(v) - s) for v, s in zip(vectors, scores, strict=True)]
    if max(errors) > 1e-8:
        raise ValueError("Grouped contributions do not reconstruct scores")
    print(f"Scored {len(scores)} invented inputs. Maximum reconstruction error {max(errors):.3g}.")
    batch = dict(schema=SCHEMA, batchId="FICTION-84", modelId=MODEL,
                 fields=FIELDS, encoded=encoded, baseScore=base, cases=[])
    predictions = iter(zip(scores.tolist(), vectors, strict=True))
    for index, x in enumerate(records):
        key = f"LAB-{index+1:03}"
        row = dict(id=key, values=x, note=note(index, x), prediction=None, explanation=None)
        if index not in withheld:
            score, contributions = next(predictions)
            row["prediction"] = dict(caseId=key, modelId=MODEL, score=score)
            row["explanation"] = dict(**row["prediction"], contributions=contributions)
        row["digest"] = record_digest(batch, row)
        batch["cases"].append(row)
    return batch


def artifacts(batch):
    sample = dict(batch, batchId="PRACTICE-4", cases=[])
    for j, i in enumerate([82, 1, 3, 13]):
        item = dict(batch["cases"][i])
        if j == 1:
            item["explanation"] = None
        item["digest"] = record_digest(sample, item)
        sample["cases"].append(item)

    def dump(data):
        return json.dumps(data, indent=2, allow_nan=False, ensure_ascii=True)

    return {
        ROOT / "ui/workspace/demo.js": "const DEMO_BATCH = " + dump(batch) + ";\n",
        ROOT / "examples/local_batch.json": dump(sample) + "\n",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Replace the two generated examples")
    args = parser.parse_args()
    for path, data in artifacts(generate()).items():
        if args.write:
            path.write_bytes(data.encode())
        if path.read_bytes() != data.encode():
            raise SystemExit(f"Mismatch in {path.name}")
        print("PASS", path.name)

