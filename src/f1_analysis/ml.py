"""Porównanie modeli na rozłącznych grupach wyścigów."""
from importlib.metadata import version
from time import perf_counter

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.feature_selection import SelectKBest, VarianceThreshold, f_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
    precision_score, recall_score, roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .development import FEATURES

PACKAGES = ("scikit-learn", "joblib", "numpy", "pandas", "scipy", "pyarrow")
VARIANTS = ("dummy", "logistic", "logistic_kbest")
# Kontrola po zaobserwowaniu alarmów na wszystkich okrążeniach Las Vegas.
DIAGNOSTIC = "logistic_no_telemetry"


def versions():
    return {name: version(name) for name in PACKAGES}


def build_model(name, *, seed, k):
    if name not in (*VARIANTS, DIAGNOSTIC):
        raise ValueError(f"Nieznany wariant: {name}")
    numeric_features = [c for c in FEATURES if c != "Compound"]
    if name == DIAGNOSTIC:
        numeric_features = [c for c in numeric_features if c not in ("CornerMinSpeed_mean", "CornerSpeedDelta")]
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("scale", StandardScaler()),
    ])
    categories = Pipeline([
        ("impute", SimpleImputer(strategy="most_frequent")),
        ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    preprocess = ColumnTransformer([
        ("numeric", numeric, numeric_features),
        ("compound", categories, ["Compound"]),
    ], verbose_feature_names_out=False)
    steps = [("preprocess", preprocess)]
    if name == "logistic_kbest":
        # Po imputacji cała kolumna telemetrii może być stała w jednym foldzie.
        steps.extend([("nonconstant", VarianceThreshold()), ("select", SelectKBest(f_classif, k=k))])
    classifier = (DummyClassifier(strategy="prior") if name == "dummy"
                  else LogisticRegression(max_iter=1000, random_state=seed))
    return Pipeline([*steps, ("model", classifier)])


def score_folds(X, y, groups, folds, name, *, seed, k):
    """Jedna prognoza klasy 1 na wiersz, zawsze z innego wyścigu niż trening."""
    scores = np.full(len(y), np.nan)
    fold_ids = np.full(len(y), -1)
    details = []
    for index, (train, valid) in enumerate(folds):
        train_groups = {groups[i] for i in train}
        valid_groups = {groups[i] for i in valid}
        if (train_groups & valid_groups or len(valid_groups) != 1
                or np.any(fold_ids[valid] != -1) or len(valid) != len(set(valid))):
            raise ValueError("Nieszczelny podział lub powtórzona obserwacja walidacyjna")
        if set(y[train]) != {0, 1} or set(y[valid]) != {0, 1}:
            raise ValueError("W treningu i walidacji muszą wystąpić obie klasy")
        model = build_model(name, seed=seed, k=k)
        start = perf_counter()
        model.fit(X.iloc[train], y[train])
        scores[valid] = model.predict_proba(X.iloc[valid])[:, 1]
        seconds = perf_counter() - start
        fold_ids[valid] = index
        columns = model[:-1].get_feature_names_out().tolist()
        details.append({
            "fold": index, "validation": next(iter(valid_groups)), "train": sorted(train_groups),
            "n_train": len(train), "n_validation": len(valid), "positives": int(y[valid].sum()),
            "ap": float(average_precision_score(y[valid], scores[valid])),
            "roc_auc": float(roc_auc_score(y[valid], scores[valid])),
            "columns": columns, "seconds": seconds,
        })
    if not np.isfinite(scores).all() or (fold_ids < 0).any():
        raise ValueError("Brak pełnego pokrycia walidacyjnego")
    return scores, fold_ids, details


def best_threshold(y, scores):
    """Próg maksymalizujący F1. Przy remisie wybieramy wyższy próg."""
    precision, recall, thresholds = precision_recall_curve(y, scores)
    # Ostatnia para precision/recall nie ma odpowiadającego progu.
    denominator = precision[:-1] + recall[:-1]
    f1 = np.divide(2 * precision[:-1] * recall[:-1], denominator,
                   out=np.zeros_like(denominator), where=denominator > 0)
    return float(thresholds[np.flatnonzero(np.isclose(f1, f1.max(), atol=1e-14, rtol=0))[-1]])


def summarize(y, scores, folds, fold_ids):
    threshold = best_threshold(y, scores)
    alarm = scores >= threshold
    for row in folds:
        mask = fold_ids == row["fold"]
        row["alarms"] = int(alarm[mask].sum())
        row["true_positives"] = int(y[mask & alarm].sum())
        row["f1_at_pooled_threshold"] = float(f1_score(y[mask], alarm[mask]))
    ap = [row["ap"] for row in folds]
    return {
        "mean_ap": float(np.mean(ap)), "std_ap": float(np.std(ap)),
        "threshold": threshold, "f1": float(f1_score(y, alarm)),
        "precision": float(precision_score(y, alarm, zero_division=0)),
        "recall": float(recall_score(y, alarm)),
        "confusion_matrix": confusion_matrix(y, alarm, labels=[0, 1]).tolist(),
        "folds": folds,
    }
