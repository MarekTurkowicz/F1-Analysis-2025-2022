"""Etap 07: zapis najlepszego wariantu eksperymentu i predykcja bez ponownego uczenia.

Uczy się na wszystkich wyścigach rozwojowych. Wyścigów testowych nie czyta, test końcowy to zadanie #13.
"""
import json
import shutil
import tempfile
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .data.table import load_table
from .experiment import (
    PACKAGES, Plan, feature_columns, fingerprint, fit_variant, model_inputs, training_data,
)
from .runner import file_hash
from .steps.eda import GREY, INK, make_axes, save


def _best_record(plan: Plan, directory: Path, table_sha: str):
    """Zwróć najlepszy wariant, ale tylko gdy cały eksperyment policzono na obecnych danych i kodzie."""
    folder = directory / "experiments" / plan.name / "variants"
    records = {}
    for name, variant in plan.variants():
        path = folder / f"{name}.json"
        record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        if record.get("fingerprint") != fingerprint(plan, variant, plan.feature_sets[variant["feature_set"]], table_sha):
            raise ValueError(f"Wariant {name} jest nieaktualny lub niepoliczony. Uruchom eksperyment {plan.name}")
        records[name] = (variant, record)
    name = max(records, key=lambda key: records[key][1]["ap_mean"])
    return name, *records[name], folder / f"{name}.parquet"


def train_final(plan: Plan, directory: Path) -> Path:
    table_path = directory / "table/table.parquet"
    if not table_path.is_file():
        raise ValueError(f"Brak {table_path}. Najpierw uruchom run_pipeline.py --stage table")
    table, meta = load_table(table_path)
    table_sha = file_hash(table_path)
    name, variant, record, predictions = _best_record(plan, directory, table_sha)
    X, y, groups, _ = training_data(table, meta, plan.horizon)
    X = X[feature_columns(record["groups"], meta)]
    model, params = fit_variant(variant, plan, X, y, groups, meta["categorical"])
    bundle = {
        "pipeline": model, "variant": name, "features": list(X),
        "categorical": [column for column in meta["categorical"] if column in X],
        "threshold": record["threshold"], "horizon": plan.horizon, "purpose": "development",
        "table_sha256": table_sha, "packages": {package: version(package) for package in PACKAGES},
    }
    folder = directory / "final" / plan.name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "model.joblib"
    # Odczyt sprawdzamy na lokalnej kopii, bo do wspólnego folderu pisze cały zespół.
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / path.name
        joblib.dump(bundle, local, compress=3)
        if not np.allclose(predict(load_final(local), table.head(200))["score"], model.predict_proba(
                model_inputs(table.head(200), list(X), meta["categorical"]))[:, 1]):
            raise ValueError("Predykcje zmieniły się po odczycie modelu")
        pending = path.with_suffix(".tmp")
        shutil.copyfile(local, pending)
        pending.replace(path)
    info = {key: value for key, value in bundle.items() if key != "pipeline"}
    info |= {"params": params, "training_rows": len(y), "training_races": sorted(set(groups)),
             "validation_ap": record["ap_mean"], "validation_f1": record["f1"]}
    (folder / "model.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    plot_demo(pd.read_parquet(predictions), record["threshold"], plan.horizon, folder / "demo.png")
    return path


def load_final(path: Path) -> dict:
    """Plik joblib może wykonać kod. Wczytuj tylko modele własne albo od osób, którym ufasz."""
    bundle = joblib.load(path)
    current = {package: version(package) for package in PACKAGES}
    if bundle["packages"] != current:
        raise ValueError(f"Model zapisano z innymi wersjami bibliotek: {bundle['packages']}, teraz: {current}")
    return bundle


def predict(bundle: dict, table: pd.DataFrame) -> pd.DataFrame:
    """Wynik i alarm dla okrążeń z etapu table. Wynik nie jest skalibrowanym prawdopodobieństwem."""
    if missing := set(bundle["features"]) - set(table):
        raise ValueError(f"Brak cech: {sorted(missing)}")
    score = bundle["pipeline"].predict_proba(model_inputs(table, bundle["features"], bundle["categorical"]))[:, 1]
    return pd.DataFrame({"score": score, "alarm": score >= bundle["threshold"]}, index=table.index)


def plot_demo(predictions: pd.DataFrame, threshold: float, horizon: int, path: Path):
    """Jeden kierowca, prognozy z walidacji: model oceniający ten wyścig nie widział go w treningu."""
    race, driver = predictions.groupby(["RaceId", "DriverId"])["y"].sum().idxmax()
    laps = predictions[(predictions["RaceId"] == race) & (predictions["DriverId"] == driver)].set_index("Lap")
    # Brakujące okrążenia przerywają linię.
    laps = laps.reindex(range(int(laps.index.min()), int(laps.index.max()) + 1))
    fig, ax = make_axes(f"Alarm wymiany: {race}, {driver} (walidacja)", "Okrążenie", "Wynik modelu")
    for lap in laps.index[laps["y"] == 1]:
        ax.axvspan(lap - .5, lap + .5, color="#eb6834", alpha=.2, linewidth=0,
                   label=f"wymiana w ciągu {horizon} okr." if lap == laps.index[laps["y"] == 1][0] else None)
    ax.plot(laps.index, laps["score"], color="#2a78d6", linewidth=2, marker="o", markersize=4, label="wynik modelu")
    ax.axhline(threshold, color=GREY, linewidth=1, linestyle="--", label="próg alarmu")
    ax.legend(frameon=False, labelcolor=INK)
    save(fig, path)
