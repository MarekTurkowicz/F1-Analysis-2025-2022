"""Etap table: wszystkie okrążenia z cechami ze wszystkich grup w steps/."""
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .. import registry
from ..runner import Context, Stage, run_collection
from ..stages import labels
from ..stages.labels import LABEL_VERSION, _target

HORIZONS = (1, 3, 5)
TEXT_COLUMNS = ("Compound", "Event", "Team", "Driver", "StintId", "SegmentId")
WEATHER = ("TrackTemp", "AirTemp", "Humidity", "Pressure", "WindSpeed", "Rainfall")
# Kolumny opisowe. Nigdy nie są wejściem modelu.
BASE = ("RaceId", "DriverId", "Lap", "StintId", "Eligible", "ChangeEvent", *(f"Target{h}" for h in HORIZONS))


def _numbers(column) -> np.ndarray:
    if pa.types.is_string(column.type) or pa.types.is_large_string(column.type):
        values = pd.to_numeric(pd.Series(column.to_pylist(), dtype=object), errors="coerce")
    else:
        values = pd.Series(column.cast(pa.float64()).to_pylist(), dtype="float64")
    values = values.to_numpy(dtype=float)
    return np.where(np.isfinite(values), values, np.nan)


def _text(column) -> pd.Series:
    values = pd.Series(column.to_pylist(), dtype="string")
    return values.mask(values.isin(["None", "nan", ""]))


def build_inputs(table: pa.Table, groups: dict, planned: float) -> pd.DataFrame:
    """Kolumny dostępne dla cech. Etykiet i zdarzeń z przyszłości tu nie ma."""
    needed = {name for group in groups.values() for name in group.inputs}
    if forbidden := needed & {"ChangeEvent", "EventReason", "ChangeNext3", "LabelReason"}:
        raise ValueError(f"Cechy nie mogą używać informacji z przyszłości: {sorted(forbidden)}")
    needed = (needed | {"LapNumber", "StintId", "SegmentId"}) - {"PlannedLaps", "Eligible"}
    data = {}
    for name in sorted(needed):
        if name not in table.column_names:
            data[name] = pd.Series(pd.NA, index=range(len(table)), dtype="string") if name in TEXT_COLUMNS else np.nan
        else:
            data[name] = _text(table[name]) if name in TEXT_COLUMNS else _numbers(table[name])
    laps = pd.DataFrame(data, index=range(len(table)))
    laps["Eligible"] = np.array(table["Eligible"].to_pylist(), dtype=bool)
    laps["PlannedLaps"] = float(planned)
    if {"WeatherTime", "Time"} <= set(table.column_names):
        # Pomiar po końcu okrążenia nie był znany w chwili prognozy.
        late = ~(_numbers(table["WeatherTime"]) <= _numbers(table["Time"]))
        laps.loc[late, [name for name in WEATHER if name in laps]] = np.nan
    return laps


def compute_features(table: pa.Table, groups: dict, planned: float) -> pd.DataFrame:
    """Tabela jednego wyścigu z etapu labels, posortowana po kierowcy i okrążeniu."""
    laps = build_inputs(table, groups, planned)
    drivers = np.array(table["DriverId"].to_pylist())
    parts = []
    for driver in dict.fromkeys(drivers):
        own = laps[drivers == driver]
        columns = {}
        for name, group in groups.items():
            result = group.function(own.copy())
            if set(result) != set(group.columns):
                raise ValueError(f"Cechy {name}: funkcja musi zwrócić dokładnie {sorted(group.columns)}")
            for column in group.columns:
                if column in columns:
                    raise ValueError(f"Cecha {column} jest w dwóch grupach")
                series = pd.Series(result[column], index=own.index)
                if column in group.categorical:
                    columns[column] = series.astype("string")
                else:
                    columns[column] = series.astype("float64").replace([np.inf, -np.inf], np.nan)
        parts.append(pd.DataFrame(columns, index=own.index))
    return pd.concat(parts).sort_index()


def _base(table: pa.Table) -> dict:
    rows = table.select(["DriverId", "LapNumber", "ChangeEvent"]).to_pylist()
    targets = {h: [None] * len(rows) for h in HORIZONS}
    start_index = 0
    while start_index < len(rows):
        end = start_index
        while end < len(rows) and rows[end]["DriverId"] == rows[start_index]["DriverId"]:
            end += 1
        own = rows[start_index:end]
        for h in HORIZONS:
            targets[h][start_index:end] = [_target(own, i, h)[0] for i in range(len(own))]
        start_index = end
    return {
        "RaceId": table["RaceId"].cast(pa.string()), "DriverId": table["DriverId"].cast(pa.string()),
        "Lap": table["LapNumber"].cast(pa.int32()), "StintId": table["StintId"].cast(pa.string()),
        "Eligible": table["Eligible"], "ChangeEvent": table["ChangeEvent"],
        **{f"Target{h}": pa.array(targets[h], type=pa.int8()) for h in HORIZONS},
    }


def _build(ctx: Context) -> int:
    if ctx.options:
        raise ValueError(f"Nieznane opcje table: {sorted(ctx.options)}")
    groups = registry.load("features")
    planned = {}
    for path in ctx.inputs.values():
        header = pq.ParquetFile(path).read(columns=["Event", "LapNumber"])
        track = header["Event"][0].as_py()
        planned[track] = max(planned.get(track, 0), pc.max(header["LapNumber"]).as_py())
    parts = []
    for key, path in sorted(ctx.inputs.items()):
        table = pq.ParquetFile(path).read()
        if table.schema.metadata[b"label_version"].decode() != LABEL_VERSION:
            raise ValueError(f"Niezgodna wersja etykiet: {key}")
        features = compute_features(table, groups, planned[table["Event"][0].as_py()])
        columns = _base(table)
        for name in features:
            kind = pa.string() if features[name].dtype == "string" else pa.float64()
            values = [None if pd.isna(v) else v for v in features[name]]
            columns[name] = pa.array(values, type=kind)
        parts.append(pa.table(columns))
    result = pa.concat_tables(parts)
    meta = {
        "version": ctx.version, "label_version": LABEL_VERSION,
        "groups": {name: list(group.columns) for name, group in groups.items()},
        "categorical": [c for group in groups.values() for c in group.categorical],
    }
    pq.write_table(result.replace_schema_metadata({"f1": json.dumps(meta)}), ctx.output)
    return len(result)


def build_table(cfg, root, results, force=False):
    inputs = {key: stages["labels"] for key, stages in results.items()}
    sources = {Path(inspect.getfile(group.function)) for group in registry.load("features").values()}
    stage = Stage("table", _build, "table.parquet", needs=tuple(sorted(inputs)),
                 helpers=(*sorted(sources), Path(registry.__file__), Path(labels.__file__)),
                 packages=("numpy", "pandas"), shared=True)
    return {"table": run_collection(cfg, root, stage, inputs, force=force)}


def load_table(path: Path) -> tuple[pd.DataFrame, dict]:
    """Zwróć tabelę i opis: grupy cech oraz listę cech tekstowych."""
    data = pq.ParquetFile(path).read()
    meta = json.loads(data.schema.metadata[b"f1"])
    return data.replace_schema_metadata().to_pandas(), meta
