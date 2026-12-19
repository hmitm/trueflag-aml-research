"""Measure coverage of frozen evidence requirements in a supplied result set."""


def evidence_score(requirements, available):
    found = [
        bool(set(r["acceptable_chunk_ids"]) & set(available)) for r in requirements
    ]
    return {
        "requirements_found": sum(found),
        "requirements_total": len(found),
        "hit": int(any(found)),
        "complete": int(all(found)),
        "coverage": sum(found) / len(found),
        "by_requirement": [
            {
                "requirement_id": r["requirement_id"],
                "found": f,
                "matched_chunk_ids": sorted(
                    set(r["acceptable_chunk_ids"]) & set(available)
                ),
            }
            for r, f in zip(requirements, found)
        ],
    }
