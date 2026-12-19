"""Training population guard, preprocessing and operational denominators."""

import hashlib
import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import MissingIndicator, SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def ids_digest(ids):
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()


class TrainingScopeGuard(TransformerMixin, BaseEstimator):
    """Check the exact fit population before any learned pipeline stage."""

    def __init__(self, allowed_ids):
        self.allowed_ids = allowed_ids

    def fit(self, X, y=None):
        assert tuple(X.index) == self.allowed_ids
        assert y is not None and tuple(y.index) == self.allowed_ids
        self.fit_count_ = getattr(self, "fit_count_", 0) + 1
        assert self.fit_count_ == 1
        self.fit_ids_sha256_ = ids_digest(X.index)
        return self

    def transform(self, X):
        return X


def make_pipeline(name, config, fields, train_ids):
    categories = config["categorical_columns"]
    numeric = [f for f in fields if f not in categories]
    transformers = [
        (
            "categories",
            OneHotEncoder(handle_unknown="ignore", sparse_output=False),
            categories,
        )
    ]
    if name == "LR":
        transformers += [
            ("numeric", StandardScaler(), [f for f in numeric if f != "income"]),
            (
                "income",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scale", StandardScaler()),
                    ]
                ),
                ["income"],
            ),
            ("income_missing", MissingIndicator(features="all"), ["income"]),
        ]
        estimator = LogisticRegression(**config["models"][name])
    else:
        transformers.append(("numeric", "passthrough", numeric))
        estimator = (
            RandomForestClassifier if name == "RF" else HistGradientBoostingClassifier
        )(**config["models"][name])
        assert estimator.__sklearn_tags__().input_tags.allow_nan
    preprocessor = ColumnTransformer(transformers, remainder="drop", sparse_threshold=0)
    return Pipeline(
        [
            ("fit_scope", TrainingScopeGuard(tuple(train_ids))),
            ("preprocessor", preprocessor),
            ("estimator", estimator),
        ]
    )


def policy_counts(y, high, valid, retained):
    """Failures require review but do not count as successful captures or dismissals."""
    y = np.asarray(y, dtype=bool)
    high = np.asarray(high, dtype=bool)
    valid = np.asarray(valid, dtype=bool)
    retained = np.asarray(retained, dtype=bool) & valid
    dismissed = valid & ~retained
    failed = ~valid
    positives = int(y.sum())
    high_positives = int((y & high).sum())
    captured = int((retained & y).sum())
    high_captured = int((retained & y & high).sum())
    return {
        "n_total": len(y),
        "n_scored": int(valid.sum()),
        "n_failed": int(failed.sum()),
        "n_retained": int(retained.sum()),
        "n_dismissed": int(dismissed.sum()),
        "n_manual_review": int(retained.sum() + failed.sum()),
        "sar_positive_denominator": positives,
        "sar_retained": captured,
        "sar_missed_dismissed": int((dismissed & y).sum()),
        "sar_failed": int((failed & y).sum()),
        "high_case_denominator": int(high.sum()),
        "high_sar_positive_denominator": high_positives,
        "high_sar_retained": high_captured,
        "high_sar_missed_dismissed": int((dismissed & y & high).sum()),
        "high_sar_failed": int((failed & y & high).sum()),
        "high_cases_retained": int((retained & high).sum()),
        "review_reduction": float(dismissed.sum() / len(y)),
        "overall_sar_capture": captured / positives if positives else None,
        "high_priority_sar_capture": high_captured / high_positives
        if high_positives
        else None,
    }
