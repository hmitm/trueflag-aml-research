"""Apply the frozen evaluation policy. A failed execution has no decision."""

import math

THRESHOLDS = {
    "Efficiency": 0.19088491043724937,
    "Balanced": 0.16040515630453706,
    "Coverage": 0.16040515630453706,
}


def route(score, kyc, mode, status="available"):
    threshold = THRESHOLDS[mode]
    if (
        status != "available"
        or type(score) not in (int, float)
        or not 0 <= score <= 1
        or not math.isfinite(score)
        or type(kyc) not in (int, float)
        or not 0 <= kyc <= 6
        or int(kyc) != kyc
    ):
        return None
    return score >= threshold or (mode == "Coverage" and kyc >= 3)
