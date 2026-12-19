"""Deterministic grouping and the original two-stage partition assignment."""

from collections import defaultdict, Counter
from decimal import Decimal, InvalidOperation
import json, hashlib
from pathlib import Path
from sklearn.model_selection import train_test_split
from .datarobot_cleaning import digest

PARTITIONS = ["model_development", "policy_development", "reserved_final_evaluation"]


def load_json(path):
    return json.loads(Path(path).read_text())


def priority(token, config):
    """Map supported numeric codes; unknowns never silently become Standard."""
    if token is None or token in ("", r"\N"):
        return "Unknown", "missing_kyc"
    try:
        value = Decimal(token)
    except (InvalidOperation, TypeError):
        return "Unknown", "invalid_kyc"
    if not value.is_finite() or value != value.to_integral_value():
        return "Unknown", "invalid_kyc"
    policy = config["accepted_consensus"]
    if int(value) in policy["standard_priority_scores"]:
        return "Standard", "supported"
    if int(value) in policy["high_priority_scores"]:
        return "High", "supported"
    return "Unknown", "unsupported_kyc"


def duplicate_keys(rows, cleaning):
    fields = cleaning["proposed_structured_predictors"]
    assert "income" in fields
    assert not set(cleaning["proposed_exclusions"]).intersection(fields)
    numeric = set(cleaning["numeric_fields"])
    result = {}
    for row in rows:
        key = [
            (
                f,
                None
                if row[f] is None
                else str(Decimal(row[f]).normalize())
                if f in numeric
                else row[f],
            )
            for f in fields
        ]
        result[row["technical_row_id"]] = hashlib.sha256(
            json.dumps(key, separators=(",", ":"), ensure_ascii=True).encode()
        ).hexdigest()
    return result


def assign_partitions(rows, keys, config, existing=None):
    """Use one seed once; the verified current source has singleton duplicate groups."""
    ordered = sorted(rows, key=lambda r: int(r["source_record_number"]))
    by_id = {r["technical_row_id"]: r for r in ordered}
    code_sha = digest(Path(__file__))
    if existing is not None:
        import csv

        existing = Path(existing)
        record = load_json(existing.with_name("partition_record.json"))
        assert digest(existing) == record["partition_manifest_sha256"]
        assert record["raw_sha256"] == ordered[0]["source_sha256"]
        assert record["protocol_version"] == config["protocol_version"]
        assert record["seed"] == config["seed"]
        assert record["cleaned_sha256"] == config["expected_cleaned_sha256"]
        with existing.open(newline="") as stream:
            members = list(csv.DictReader(stream))
        for m in members:
            assert m["technical_row_id"] in by_id
            assert (
                m["source_record_number"]
                == by_id[m["technical_row_id"]]["source_record_number"]
            )
            assert m["source_sha256"] == by_id[m["technical_row_id"]]["source_sha256"]
            assert m["duplicate_group_sha256"] == keys[m["technical_row_id"]]
        mode = "reused_verified_compatible_manifest"
    else:
        if len(set(keys.values())) != len(rows):
            raise ValueError(
                "Non-singleton groups found: stop assignment and specify a deterministic group-stratified procedure; never split duplicate groups."
            )
        ids = [r["technical_row_id"] for r in ordered]
        target = [int(by_id[i]["SAR"]) for i in ids]
        remaining, final = train_test_split(
            ids, test_size=0.2, random_state=config["seed"], stratify=target
        )
        remaining = sorted(
            remaining, key=lambda i: int(by_id[i]["source_record_number"])
        )
        model, policy = train_test_split(
            remaining,
            test_size=0.25,
            random_state=config["seed"],
            stratify=[int(by_id[i]["SAR"]) for i in remaining],
        )
        assignment = {
            i: p
            for p, ids_part in zip(PARTITIONS, [model, policy, final])
            for i in ids_part
        }
        members = [
            {
                "technical_row_id": r["technical_row_id"],
                "source_sha256": r["source_sha256"],
                "source_record_number": r["source_record_number"],
                "duplicate_group_sha256": keys[r["technical_row_id"]],
                "partition": assignment[r["technical_row_id"]],
                "outer_fold_id": "",
                "seed": str(config["seed"]),
                "protocol_version": config["protocol_version"],
                "assignment_code_sha256": code_sha,
                "status": "provisional",
            }
            for r in ordered
        ]
        mode = "created_one_seed_sar_stratified_manifest"
    verify_partition(rows, members, keys)
    return members, mode


def verify_partition(rows, members, keys):
    ids = [r["technical_row_id"] for r in rows]
    mids = [r["technical_row_id"] for r in members]
    assert len(mids) == len(set(mids)) == len(ids)
    assert set(mids) == set(ids)
    assert {m["partition"] for m in members} == set(PARTITIONS)
    groups = defaultdict(set)
    for m in members:
        groups[keys[m["technical_row_id"]]].add(m["partition"])
    assert all(len(p) == 1 for p in groups.values())
    counts = Counter(m["partition"] for m in members)
    assert dict(counts) == dict(zip(PARTITIONS, [6000, 2000, 2000]))
    return {
        "unique_membership": True,
        "disjoint_partitions": True,
        "complete_coverage": True,
        "duplicate_group_isolation": True,
        "source_rows": len(rows),
        "unique_duplicate_groups": len(groups),
        "non_singleton_duplicate_groups": sum(
            v > 1 for v in Counter(keys.values()).values()
        ),
        "partition_counts": dict(counts),
        "size_deviation_records": dict.fromkeys(PARTITIONS, 0),
    }
