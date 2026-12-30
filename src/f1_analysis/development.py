"""Łączenie wyścigów rozwojowych i walidacja z jednym wyścigiem na fold."""
import json
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .runner import Context, Stage, file_hash, run_collection
from .stages.labels import KEY, LABEL_VERSION, SPEED


# Jawna lista zapobiega przekazaniu do modelu flag wyliczonych z przyszłości.
FEATURES = ("LapNumber", "Compound", "TyreLife", "LapTime", "LapTimeTrend3", SPEED, "CornerSpeedDelta")
TARGET = "ChangeNext3"
SCHEMA = pa.schema([
    ("RaceId", pa.string()), ("DriverId", pa.string()), ("LapNumber", pa.int32()),
    ("Compound", pa.string()), ("TyreLife", pa.float64()), ("LapTime", pa.float64()),
    ("LapTimeTrend3", pa.float64()), (SPEED, pa.float64()), ("CornerSpeedDelta", pa.float64()),
    (TARGET, pa.int8()),
])


def _eligible(table):
    eligible = table.filter(table["Eligible"])
    return eligible.filter(eligible[TARGET].is_valid())


def _group_counts(table):
    labels = Counter(table[TARGET].to_pylist())
    eligible = _eligible(table)
    y = Counter(eligible[TARGET].to_pylist())
    return {
        "laps": int(table.schema.metadata[b"input_rows"]),
        "telemetry_keys": int(table.schema.metadata[b"telemetry_keys"]),
        "labels_rows": len(table),
        "drivers": len(set(table["DriverId"].to_pylist())),
        "speed_present": len(table) - table[SPEED].null_count,
        "events": dict(Counter(table["EventReason"].to_pylist())),
        "changes": table["ChangeEvent"].to_pylist().count(1),
        "unknown_events": table["ChangeEvent"].null_count,
        "positive": labels[1], "negative": labels[0], "unknown": labels[None],
        "unknown_reasons": dict(Counter(reason for reason, label in zip(
            table["LabelReason"].to_pylist(), table[TARGET].to_pylist()) if label is None)),
        "excluded": dict(Counter(filter(None, table["ExclusionReason"].to_pylist()))),
        "eligible_unknown": table.filter(table["Eligible"])[TARGET].null_count,
        "used": len(eligible), "used_positive": y[1], "used_negative": y[0],
    }


def _assemble(ctx: Context) -> int:
    parts = []
    counts = {}
    for batch, path in sorted(ctx.inputs.items()):
        table = pq.ParquetFile(path).read()
        if table.schema.metadata[b"label_version"].decode() != LABEL_VERSION:
            raise ValueError(f"Niezgodna wersja etykiet: {batch}")
        races = set(table["RaceId"].to_pylist())
        if len(races) != 1 or races.intersection(counts):
            raise ValueError(f"Niepoprawna lub powtórzona grupa: {batch}")
        race = races.pop()
        counts[race] = _group_counts(table)
        if not counts[race]["used_positive"] or not counts[race]["used_negative"]:
            raise ValueError(f"{race}: walidacja na jednym wyścigu wymaga wystąpienia obu klas")
        parts.append(_eligible(table).select(SCHEMA.names).cast(SCHEMA))
    data = pa.concat_tables(parts)
    metadata = {"version": ctx.version, "label_version": LABEL_VERSION,
                "counts": json.dumps(counts, sort_keys=True)}
    pq.write_table(data.replace_schema_metadata(metadata), ctx.output)
    return len(data)


def _split(ctx: Context) -> int:
    path = ctx.inputs["dataset"]
    counts = json.loads(pq.ParquetFile(path).schema_arrow.metadata[b"counts"])
    races = sorted(counts)
    folds = [
        {"train": [r for r in races if r != held_out], "validation": [held_out]}
        for held_out in races
    ]
    report = {
        "purpose": "development", "version": ctx.version, "label_version": LABEL_VERSION,
        "seed": ctx.seed, "dataset_sha256": file_hash(path),
        "features": FEATURES, "target": TARGET, "keys": KEY,
        "development": races, "test": [], "folds": folds, "counts": counts,
    }
    ctx.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(folds)


def assemble(cfg, root, results, force=False):
    """Pracuj wyłącznie na kompletnym zestawie partii wskazanych w konfiguracji."""
    expected = {b.key for b in cfg.batches}
    if set(results) != expected or len(expected) < 2:
        raise ValueError("Potrzebne są wszystkie partie i co najmniej dwa wyścigi")
    if len({b.source for b in cfg.batches}) != 1:
        raise ValueError("Nie łącz danych syntetycznych z rzeczywistymi")
    labels = {key: output["labels"] for key, output in results.items()}
    dataset = Stage("dataset", _assemble, "development.parquet", needs=tuple(sorted(labels)))
    data = run_collection(cfg, root, dataset, labels, force=force)
    split = Stage("splits", _split, "splits.json", needs=("dataset",))
    folds = run_collection(cfg, root, split, {"dataset": data}, force=force)
    return {"dataset": data, "splits": folds}


def load_development(directory: Path):
    """Wczytaj spójną parę plików. Zwróć X, y, grupy, klucze oraz indeksy do CV."""
    path = directory / "dataset/development.parquet"
    split_path = directory / "splits/splits.json"
    for output in (path, split_path):
        manifest = json.loads(output.with_name("manifest.json").read_text(encoding="utf-8"))
        if manifest["status"] != "success" or manifest["output"]["sha256"] != file_hash(output):
            raise ValueError(f"Niekompletny lub zmieniony wynik: {output}")
    report = json.loads(split_path.read_text(encoding="utf-8"))
    if report["dataset_sha256"] != file_hash(path) or report["label_version"] != LABEL_VERSION:
        raise ValueError("Niezgodne dane, etykiety lub podział. Uruchom ponownie etap dataset.")
    table = pq.ParquetFile(path).read()
    groups = table["RaceId"].to_pylist()
    races = set(groups)
    if (races != set(report["development"]) or report["test"] or report["purpose"] != "development"
            or report["version"] != table.schema.metadata[b"version"].decode()):
        raise ValueError("Niezgodny zakres grup rozwojowych")
    cv = fold_indices(groups, report["folds"])
    table = table.replace_schema_metadata()
    return table.select(FEATURES), table[TARGET], groups, table.select(KEY), cv


def fold_indices(groups, folds):
    races = set(groups)
    if len(races) < 2:
        raise ValueError("Za mało wyścigów do walidacji")
    cv = []
    used = set()
    for fold in folds:
        train, valid = set(fold["train"]), set(fold["validation"])
        if train & valid or (train | valid) != races or len(valid) != 1 or used & valid:
            raise ValueError("Nieszczelny lub niepełny podział grup")
        used.update(valid)
        cv.append(([i for i, g in enumerate(groups) if g in train],
                   [i for i, g in enumerate(groups) if g in valid]))
    if used != races:
        raise ValueError("Nie wszystkie grupy użyte w walidacji")
    return cv
