"""Predykcja z zaufanego lokalnego zapisu bez ponownego uczenia."""
import json
import platform
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .development import FEATURES, LABEL_VERSION, TARGET
from .ml import versions
from .runner import file_hash
from .stages.labels import COMPOUNDS


def load_model(directory: Path):
    """Wczytuj wyłącznie własne lub zaufane pliki joblib. Suma sprawdza spójność pliku."""
    path = directory / "train/model.joblib"
    manifest = json.loads(path.with_name("manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] != "success" or manifest["output"]["sha256"] != file_hash(path):
        raise ValueError("Niekompletny lub uszkodzony zapis modelu")
    spec = manifest["spec"]
    if spec["packages"] != versions() or spec["python"] != platform.python_version():
        raise ValueError("Inne wersje bibliotek lub Pythona. Odtwórz środowisko z manifestu.")
    bundle = joblib.load(path)
    if (bundle["features"] != list(FEATURES) or bundle["target"] != TARGET
            or bundle["label_version"] != LABEL_VERSION or bundle["version"] != spec["version"]
            or not 0 <= bundle["threshold"] <= 1):
        raise ValueError("Niezgodny schemat modelu lub próg")
    return bundle


def predict(bundle, observations: pd.DataFrame) -> pd.DataFrame:
    """Wejście to już przygotowane cechy po ukończeniu kwalifikującego się okrążenia."""
    frame = observations.copy()
    if frame.empty or not frame.columns.is_unique or set(frame.columns) != set(bundle["features"]):
        raise ValueError(f"Oczekiwano wyłącznie kolumn {bundle['features']}")
    if not frame["Compound"].isin(COMPOUNDS).all():
        raise ValueError("Wymagana jest znana mieszanka opon")
    for col in frame.columns.drop("Compound"):
        frame[col] = pd.to_numeric(frame[col], errors="raise").astype(float)
        if np.isinf(frame[col]).any():
            raise ValueError(f"Nieskończona wartość w {col}")
    if (frame[["LapNumber", "TyreLife", "LapTime"]].isna().any().any()
            or (frame.LapNumber <= 1).any() or (frame.LapNumber % 1 != 0).any()
            or (frame.TyreLife < 0).any() or (frame.LapTime <= 0).any()):
        raise ValueError("Sprawdź numer okrążenia, wiek opon i czas okrążenia")
    score = bundle["pipeline"].predict_proba(frame[bundle["features"]])[:, 1]
    return pd.DataFrame({"score": score, "alarm": score >= bundle["threshold"]}, index=frame.index)
