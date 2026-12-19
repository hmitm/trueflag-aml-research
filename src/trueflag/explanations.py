"""Local score attribution. The generator uses the archived extension version."""

from importlib.metadata import version


def summary(fields):
    ordered = sorted(
        range(len(fields)), key=lambda j: (-abs(fields[j]["contribution"]), j)
    )
    active = [j for j in ordered if fields[j]["contribution"] != 0]
    chosen = active[:2]
    if chosen:
        opposite = next(
            (
                j
                for j in active
                if j not in chosen
                and fields[j]["contribution"] * fields[chosen[0]]["contribution"] < 0
            ),
            None,
        )
        if opposite is not None:
            chosen.append(opposite)
    return {
        "fields": [fields[j]["name"] for j in chosen],
        "other_fields_subtotal": sum(
            f["contribution"] for j, f in enumerate(fields) if j not in chosen
        ),
        "rule": "Two largest absolute nonzero contributions, plus strongest opposing factor not already selected; no fabricated third factor.",
    }


def make_explainer(c):
    import shap

    if version("shap") != "0.51.0":
        raise RuntimeError("Validated explanation dependency required: shap==0.51.0")
    return shap.TreeExplainer(
        c.forest, feature_perturbation="tree_path_dependent", model_output="raw"
    )


def group(values, mapping, fields):
    """Sum encoded contributions into original fields in their recorded order."""
    if (
        len(values) != len(mapping)
        or set(mapping) != set(fields)
        or len(set(fields)) != len(fields)
    ):
        raise ValueError("Invalid encoding map")
    return [
        float(sum(values[j] for j, k in enumerate(mapping) if k == field))
        for field in fields
    ]


def tree_values(context, encoded, scores):
    """Archived generation kernel for an already prepared, trusted forest context."""
    import numpy as np

    ex = make_explainer(context)
    actual = ex.model.predict(encoded)[:, context.positive]
    if not np.allclose(scores, actual, atol=1e-12, rtol=0):
        raise ValueError("TreeSHAP internal score disagrees with the model")
    values = ex.shap_values(encoded, approximate=False, check_additivity=True)
    if values.shape != (
        len(scores),
        len(context.mapping),
        len(context.forest.classes_),
    ):
        raise ValueError("Unexpected SHAP array shape")
    base = float(ex.expected_value[context.positive])
    grouped = [
        group(v, context.mapping, context.fields)
        for v in values[:, :, context.positive]
    ]
    if not np.allclose(base + np.sum(grouped, axis=1), scores, atol=1e-8, rtol=0):
        raise ValueError("Reconstruction failed")
    return base, grouped
