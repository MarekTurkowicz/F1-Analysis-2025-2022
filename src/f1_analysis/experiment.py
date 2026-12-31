"""Porównanie zestawów cech, selekcji, balansowania i modeli na tych samych podziałach.

Podział zewnętrzny ocenia wariant, wewnętrzny (GridSearchCV) dobiera parametry. Oba dzielą całe wyścigi.
"""
import hashlib
import inspect
import json
import shutil
import tempfile
import tomllib
from dataclasses import dataclass, field
from importlib.metadata import version
from itertools import product
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from imblearn.pipeline import Pipeline
from sklearn.feature_selection import VarianceThreshold
from sklearn.metrics import (
    accuracy_score, average_precision_score, balanced_accuracy_score, brier_score_loss, confusion_matrix, f1_score,
    matthews_corrcoef, precision_score, recall_score, roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold

from . import registry, store
from .config import check_name
from .data.table import HORIZONS, load_table
from .ml import best_threshold
from .runner import code_hash, file_hash

# Metryki w results.csv.
METRICS = ("ap_mean", "ap_std", "ap_pooled", "auc", "f1", "precision", "recall", "specificity",
           "balanced_accuracy", "mcc", "accuracy", "brier", "threshold")
PACKAGES = ("scikit-learn", "imbalanced-learn", "numpy", "pandas")


@dataclass(frozen=True)
class Plan:
    name: str
    feature_sets: dict
    models: list
    preprocessing: list
    selection: list
    balancing: list
    k: list
    horizon: int = 3
    folds: int = 5
    inner_folds: int = 3
    grid: bool = True
    seed: int = 42
    # Własne wartości do sprawdzenia, np. [grids.forest] max_depth = [4, 8]. Zastępują siatkę z kodu.
    grids: dict = field(default_factory=dict)

    def model_grid(self, name: str) -> dict:
        if not self.grid:
            return {}
        return self.grids.get(name, registry.load("models")[name].grid)

    @classmethod
    def load(cls, path: Path) -> "Plan":
        with path.open("rb") as stream:
            data = tomllib.load(stream)
        defaults = {"preprocessing": ["standard"], "selection": ["none"], "balancing": ["none"], "k": [10]}
        try:
            plan = cls(**{**defaults, **data})
        except TypeError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        plan.validate()
        return plan

    def validate(self):
        check_name(self.name)
        if not isinstance(self.feature_sets, dict) or not self.feature_sets:
            raise ValueError("Podaj co najmniej jeden zestaw cech w tabeli [feature_sets]")
        for name in self.feature_sets:
            check_name(name)
        chosen = {kind: getattr(self, kind) for kind in ("models", "preprocessing", "selection", "balancing")}
        chosen["features"] = [group for groups in self.feature_sets.values() for group in groups]
        for kind, names in chosen.items():
            available = registry.load(kind)
            if not names or (unknown := set(names) - set(available)):
                raise ValueError(f"{kind}: nieznane lub puste {sorted(unknown) if names else ''}. "
                                 f"Dostępne: {', '.join(available)}")
        if unknown := set(self.grids) - set(self.models):
            raise ValueError(f"grids: modeli {sorted(unknown)} nie ma w models")
        if self.grids and not self.grid:
            raise ValueError("grids wymaga grid = true")
        for name, grid in self.grids.items():
            if not isinstance(grid, dict) or not all(isinstance(v, list) and v for v in grid.values()):
                raise ValueError(f"grids.{name}: każdy parametr to niepusta lista wartości")
        if self.horizon not in HORIZONS:
            raise ValueError(f"horizon musi być jednym z {HORIZONS}")
        if min(self.folds, self.inner_folds) < 2 or not self.k or any(type(k) is not int or k < 1 for k in self.k):
            raise ValueError("folds i inner_folds od 2, k od 1")

    def variants(self):
        """Selekcja bez liczby cech daje jeden wariant, niezależnie od listy k."""
        selections = registry.load("selection")
        for feature_set, prep, sel, bal, model in product(
                self.feature_sets, self.preprocessing, self.selection, self.balancing, self.models):
            for k in (self.k if selections[sel].uses_k else [None]):
                name = "__".join([feature_set, prep, sel + (f"-{k}" if k else ""), bal, model])
                yield name, {"feature_set": feature_set, "preprocessing": prep, "selection": sel, "k": k,
                              "balancing": bal, "model": model}


def feature_columns(groups: list, meta: dict) -> list[str]:
    return list(dict.fromkeys(name for group in groups for name in meta["groups"][group]))


def model_inputs(table: pd.DataFrame, columns: list, categorical: list) -> pd.DataFrame:
    X = table[columns].copy()
    for name in set(categorical) & set(columns):
        X[name] = X[name].astype(object).where(X[name].notna(), "MISSING")
    return X


def training_data(table: pd.DataFrame, meta: dict, horizon: int):
    """Wiersze zależą tylko od horyzontu, więc wszystkie zestawy cech ocenia się na tych samych."""
    target = f"Target{horizon}"
    data = table[table["Eligible"] & table[target].notna()].reset_index(drop=True)
    keys = data[["RaceId", "DriverId", "Lap"]]
    X = model_inputs(data, feature_columns(list(meta["groups"]), meta), meta["categorical"])
    return X, data[target].to_numpy(dtype=int), data["RaceId"].to_numpy(dtype=object), keys


def build(variant: dict, columns: list, categorical: list, seed: int) -> Pipeline:
    steps = [("preprocessing", registry.load("preprocessing")[variant["preprocessing"]].function(
        [k for k in columns if k not in categorical], [k for k in columns if k in categorical])),
        # Cecha bez pomiarów w treningu jest stała i psuje testy statystyczne.
        ("nonconstant", VarianceThreshold())]
    selector = registry.load("selection")[variant["selection"]].function(seed, variant["k"])
    if selector is not None:
        steps.append(("selection", selector))
    sampler = registry.load("balancing")[variant["balancing"]].function(seed)
    if sampler is not None:
        steps.append(("balancing", sampler))
    steps.append(("model", registry.load("models")[variant["model"]].function(seed)))
    return Pipeline(steps)


def _selected(model: Pipeline) -> list[str]:
    names = model.named_steps["preprocessing"].get_feature_names_out()
    for step_name in ("nonconstant", "selection"):
        if step_name in model.named_steps:
            names = np.asarray(names)[model.named_steps[step_name].get_support()]
    return [str(name) for name in names]


def make_folds(X, y, groups, count, seed):
    if len(set(groups)) < count:
        raise ValueError(f"Za mało wyścigów ({len(set(groups))}) na {count} podziałów")
    folds = list(StratifiedGroupKFold(count, shuffle=True, random_state=seed).split(X, y, groups))
    for train, valid in folds:
        if set(groups[train]) & set(groups[valid]):
            raise ValueError("Ten sam wyścig w treningu i walidacji")
        if len(set(y[train])) < 2:
            raise ValueError("Trening bez obu klas. Zmniejsz liczbę podziałów.")
    return folds


def fit_variant(variant, plan: Plan, X, y, groups, categorical):
    """Dopasuj wariant. GridSearchCV dobiera parametry na podziałach wewnątrz podanych danych."""
    model = build(variant, list(X), categorical, plan.seed)
    grid = {f"model__{k}": v for k, v in plan.model_grid(variant["model"]).items()}
    if not grid:
        return model.fit(X, y), {}
    inner = make_folds(X, y, groups, plan.inner_folds, plan.seed)
    search = GridSearchCV(model, grid, scoring="average_precision", cv=inner, n_jobs=-1).fit(X, y)
    return search.best_estimator_, search.best_params_


def evaluate(variant, plan: Plan, X, y, groups, categorical, folds):
    """Każdy wiersz dostaje prognozę modelu, który nie widział jego wyścigu."""
    scores = np.full(len(y), np.nan)
    details = []
    for train, valid in folds:
        start = perf_counter()
        model, params = fit_variant(variant, plan, X.iloc[train], y[train], groups[train], categorical)
        scores[valid] = model.predict_proba(X.iloc[valid])[:, 1]
        details.append({"params": params, "columns": _selected(model), "seconds": perf_counter() - start})
    return scores, details


def compute_metrics(y, scores, groups) -> dict:
    """AP liczone osobno w wyścigach wybiera model. Próg dobrany na tych prognozach jest optymistyczny."""
    ap = {}
    for race in sorted(set(groups)):
        mask = groups == race
        if len(set(y[mask])) == 2:
            ap[race] = float(average_precision_score(y[mask], scores[mask]))
    if not ap:
        raise ValueError("Żaden wyścig nie ma obu klas")
    threshold = best_threshold(y, scores)
    alarm = scores >= threshold
    return {
        "ap_mean": float(np.mean(list(ap.values()))), "ap_std": float(np.std(list(ap.values()))),
        "ap_pooled": float(average_precision_score(y, scores)), "auc": float(roc_auc_score(y, scores)),
        "threshold": threshold, "f1": float(f1_score(y, alarm)),
        "precision": float(precision_score(y, alarm, zero_division=0)),
        "recall": float(recall_score(y, alarm)), "specificity": float(recall_score(y, alarm, pos_label=0)),
        "balanced_accuracy": float(balanced_accuracy_score(y, alarm)), "mcc": float(matthews_corrcoef(y, alarm)),
        # Brier ma sens głównie bez balansowania i class_weight, które przesuwają prawdopodobieństwa.
        "accuracy": float(accuracy_score(y, alarm)), "brier": float(brier_score_loss(y, scores)),
        "confusion_matrix": confusion_matrix(y, alarm, labels=[0, 1]).tolist(), "ap_by_race": ap,
    }


def fingerprint(plan, variant, feature_groups, table_hash) -> str:
    """Gotowy wariant liczymy ponownie po zmianie danych, ustawień lub kodu jego elementów.

    Zmiany w funkcji pomocniczej (np. _columns) nie widać w odcisku. Wtedy użyj --force.
    """
    fields = {"preprocessing": "preprocessing", "selection": "selection", "balancing": "balancing", "models": "model"}
    meta = {
        "variant": variant, "groups": feature_groups, "table": table_hash,
        "code": [code_hash(Path(__file__)), code_hash(Path(__file__).with_name("ml.py")),
                 *(inspect.getsource(registry.load(kind)[variant[field]].function) for kind, field in fields.items())],
        "settings": [plan.horizon, plan.folds, plan.inner_folds, plan.grid, plan.seed,
                     plan.grids.get(variant["model"])],
        "packages": {name: version(name) for name in PACKAGES},
    }
    return hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()


def _read_record(path: Path, expected: str) -> dict | None:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return result if result.get("fingerprint") == expected else None


def _from_store(record: Path, expected: str) -> dict | None:
    """Wynik policzony przez kogoś z zespołu. Nazwa wariantu może być u niego inna."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if not store.get("variants", expected, folder) or not (result := _read_record(folder / "record.json", expected)):
            return None
        shutil.copyfile(folder / "predictions.parquet", record.with_suffix(".parquet"))
        shutil.copyfile(folder / "record.json", record)
        return result


def run_experiment(plan: Plan, directory: Path, force=False) -> pd.DataFrame:
    """directory to artifacts/<wersja>. Przerwany eksperyment rusza od pierwszego brakującego wariantu.

    Kilka osób może liczyć ten sam eksperyment. Każda bierze warianty, których nikt jeszcze nie zajął.
    """
    path = directory / "table/table.parquet"
    if not path.is_file():
        raise ValueError(f"Brak {path}. Najpierw uruchom run_pipeline.py --stage table")
    table, meta = load_table(path)
    X, y, groups, keys = training_data(table, meta, plan.horizon)
    folds = make_folds(X, y, groups, plan.folds, plan.seed)
    out_dir = directory / "experiments" / plan.name
    (out_dir / "variants").mkdir(parents=True, exist_ok=True)
    table_sha = file_hash(path)
    variants = list(plan.variants())
    print(f"{plan.name}: {len(variants)} wariantów, {len(y)} wierszy, {len(set(groups))} wyścigów, "
          f"klasa 1: {y.mean():.1%}, wartości cech: {int(X.notna().sum().sum()):,}", flush=True)
    results = {}

    def finish(name, result, status):
        results[name] = result
        print(f"[{len(results)}/{len(variants)}] {name} | AP {result['ap_mean']:.4f} | F1 {result['f1']:.4f} | {status}",
              flush=True)

    def process(name, variant, wait):
        """Zwróć False, gdy wariant liczy teraz ktoś inny."""
        feature_groups = plan.feature_sets[variant["feature_set"]]
        current = fingerprint(plan, variant, feature_groups, table_sha)
        record = out_dir / "variants" / f"{name}.json"
        if not force:
            if result := _read_record(record, current):
                finish(name, result, "gotowe wcześniej")
                return True
            if result := _from_store(record, current):
                finish(name, result, "ze wspólnego folderu")
                return True
            if (owner := store.claim("variants", current)) and wait:
                print(f"{name} | liczy teraz {owner}, wrócę do niego na końcu", flush=True)
                return False
        try:
            columns = feature_columns(feature_groups, meta)
            scores, details = evaluate(variant, plan, X[columns], y, groups, meta["categorical"], folds)
            result = {"fingerprint": current, "purpose": "development", **variant, "groups": feature_groups,
                     "source_features": len(columns), **compute_metrics(y, scores, groups), "folds": details}
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                keys.assign(y=y, score=scores).to_parquet(folder / "predictions.parquet", index=False)
                (folder / "record.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
                shutil.copyfile(folder / "predictions.parquet", record.with_suffix(".parquet"))
                pending = record.with_suffix(".tmp")
                shutil.copyfile(folder / "record.json", pending)
                pending.replace(record)
                store.put("variants", current, folder, ("record.json", "predictions.parquet"))
        finally:
            if not force:
                store.release("variants", current)
        finish(name, result, f"{sum(f['seconds'] for f in details):.0f} s")
        return True

    postponed = [item for item in variants if not process(*item, wait=True)]
    for item in postponed:  # inna osoba skończyła albo jej sesja padła
        process(*item, wait=False)
    ranking = pd.DataFrame([{
        "variant": name, **variant, "source_features": results[name]["source_features"],
        "mean_columns": float(np.mean([len(f["columns"]) for f in results[name]["folds"]])),
        **{m: results[name][m] for m in METRICS},
        "seconds": sum(f["seconds"] for f in results[name]["folds"]),
    } for name, variant in variants]).sort_values("ap_mean", ascending=False, ignore_index=True)
    ranking.to_csv(out_dir / "results.csv", index=False)
    return ranking
