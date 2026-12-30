"""Etykiety v0.1. Zachowujemy pełną chronologię, także neutralizacje i boksy."""
import json
import math
from itertools import groupby
from operator import itemgetter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ..config import Batch
from ..runner import Context

LABEL_VERSION = "change-next-3-v0.1"
KEY = ("RaceId", "DriverId", "LapNumber")
COMPOUNDS = {"SOFT", "MEDIUM", "HARD", "INTERMEDIATE", "WET"}
SPEED = "CornerMinSpeed_mean"
# Pozostałe agregaty telemetrii okrążenia t. Bez Tel_Duration, bo to kopia LapTime.
TELEMETRY = (
    "Speed_mean", "Speed_max", "Speed_p10", "Throttle_mean", "FullThrottle_share",
    "Brake_share", "Brake_events", "Coast_share", "GearShifts", "RPM_mean", "DRS_share",
    "LatAcc_absmean", "LatAcc_p95", "BrakeDecel_p05", "TractionAcc_p95", "LatLoad", "LongLoad",
    "DirtyAir_share", "GapAhead_median_s",
)


def _known(value):
    return value is not None and math.isfinite(value)


def _tyre_known(row):
    age = row["TyreLife"]
    return row["Compound"] in COMPOUNDS and _known(age) and age >= 0


def _event(row, after):
    """Przypisz zmianę do wjazdu. Potwierdzenie może wymagać kolejnego okrążenia."""
    entry = row["PitInTime"]
    if after is None or after["LapNumber"] != row["LapNumber"] + 1:
        if entry is not None:
            return None, "unconfirmed_entry"
        if not _tyre_known(row):
            return None, "missing_tyre"
        return 0, "no_entry"

    exit_time = after["PitOutTime"]
    paired = entry is not None and exit_time is not None
    if (entry is None) != (exit_time is None):
        return None, "unpaired_pit"
    if paired and not (_known(entry) and _known(exit_time) and entry < exit_time):
        return None, "pit_clock"
    if row["Compound"] not in COMPOUNDS or after["Compound"] not in COMPOUNDS:
        return None, "missing_compound"
    if row["Compound"] != after["Compound"]:
        return (1, "compound_change") if paired else (None, "unpaired_change")
    if not (_tyre_known(row) and _tyre_known(after)
            and _known(row["Stint"]) and _known(after["Stint"])):
        return None, "missing_tyre"
    if after["Stint"] == row["Stint"] and after["TyreLife"] == row["TyreLife"] + 1:
        return 0, "pit_no_change" if paired else "continuous"
    if paired and after["Stint"] > row["Stint"] and after["TyreLife"] < row["TyreLife"]:
        return 1, "same_compound"
    return None, "uncertain_pit" if paired else "unpaired_change"


def _target(rows, index, horizon=3):
    lap = rows[index]["LapNumber"]
    future = rows[index + 1:index + 1 + horizon]
    if len(future) != horizon or future[-1]["LapNumber"] != lap + horizon:
        return None, "incomplete_window"
    events = [r["ChangeEvent"] for r in future]
    if 1 in events:
        return 1, "confirmed"
    if None in events:
        return None, "uncertain_event"
    return 0, "no_change"


def _exclusion(row):
    if row["LapNumber"] == 1:
        return "first_lap"
    if row["PitInTime"] is not None or row["PitOutTime"] is not None:
        return "pit"
    if row["TrackStatus"] != "1":
        return "track_status"
    if not _known(row["LapTime"]) or row["LapTime"] <= 0:
        return "invalid_time"
    if not _tyre_known(row):
        return "missing_tyre"
    return None


def _rain(row):
    # Pomiar po końcu okrążenia nie może zdecydować o ciągłości historii.
    if "WeatherTime" in row:
        if not (_known(row["WeatherTime"]) and _known(row.get("Time"))
                and row["WeatherTime"] <= row["Time"]):
            return None
    return row.get("Rainfall")


def _history(rows):
    """Do cech w t wolno użyć zdarzenia na t-1 potwierdzonego w t, nigdy zdarzenia w t."""
    previous = None
    history = []
    stint = None
    for row in rows:
        number = row["LapNumber"]
        identifier = f"{row['RaceId']}/{row['DriverId']}/{number}"
        gap = previous is not None and number != previous["LapNumber"] + 1
        if gap:
            stint = None
        elif previous is None or previous["ChangeEvent"] == 1:
            stint = identifier
        elif previous["ChangeEvent"] is None:
            stint = None
        row["StintId"] = stint
        row["ExclusionReason"] = _exclusion(row)
        row["Eligible"] = row["ExclusionReason"] is None
        row["SegmentId"] = row["LapTimeTrend3"] = row["CornerSpeedDelta"] = None
        rain = _rain(row)
        if (not row["Eligible"] or previous is None or gap or previous["ChangeEvent"] != 0
                or rain is None or rain != _rain(previous)):
            history.clear()
        if row["Eligible"]:
            row["SegmentId"] = history[-1]["SegmentId"] if history else identifier
            if history:
                # Dla dwóch lub trzech równo odległych punktów nachylenie zależy od końców.
                row["LapTimeTrend3"] = (row["LapTime"] - history[0]["LapTime"]) / len(history)
                last_speed = history[-1].get(SPEED)
                if _known(last_speed) and _known(row.get(SPEED)):
                    row["CornerSpeedDelta"] = row[SPEED] - last_speed
            history = (history + [row])[-2:]
        previous = row


def annotate(table: pa.Table) -> pa.Table:
    """Dodaj etykiety, kwalifikację i cechy bez usuwania wierszy."""
    table = table.sort_by([(name, "ascending") for name in KEY])
    if SPEED not in table.column_names:
        table = table.append_column(SPEED, pa.nulls(len(table), type=pa.float64()))
    fields = {
        "ChangeEvent": pa.int8(), "EventReason": pa.string(),
        "ChangeNext3": pa.int8(), "LabelReason": pa.string(),
        "Eligible": pa.bool_(), "ExclusionReason": pa.string(),
        "StintId": pa.string(), "SegmentId": pa.string(),
        "LapTimeTrend3": pa.float64(), "CornerSpeedDelta": pa.float64(),
    }
    rows = table.to_pylist()
    for _, group in groupby(rows, key=itemgetter("RaceId", "DriverId")):
        driver = list(group)
        for i, row in enumerate(driver):
            after = driver[i + 1] if i + 1 < len(driver) else None
            if after and after["LapNumber"] == row["LapNumber"]:
                raise ValueError("Powtarzający się klucz okrążenia")
            row["ChangeEvent"], row["EventReason"] = _event(row, after)
        for i, row in enumerate(driver):
            row["ChangeNext3"], row["LabelReason"] = _target(driver, i)
        _history(driver)
    for name, kind in fields.items():
        table = table.append_column(name, pa.array([r[name] for r in rows], type=kind))
    return table


def telemetry_inputs(batch: Batch, root: Path) -> dict[str, Path]:
    if not batch.telemetry:
        return {}
    folder = root / "cache" / str(batch.year)
    return {
        "telemetry": folder / f"{batch.telemetry}_lapfeat.parquet",
        "meta": folder / f"{batch.telemetry}_meta.json",
    }


def _attach_telemetry(laps, inputs):
    meta = json.loads(inputs["meta"].read_text(encoding="utf-8"))
    source = pq.ParquetFile(inputs["telemetry"])
    names = [SPEED, *(name for name in TELEMETRY if name in source.schema_arrow.names)]
    data = source.read(columns=["Event", "Driver", "LapNumber", *names])
    race = f"{meta['year']}/{meta['event']}"
    if set(laps["RaceId"].to_pylist()) != {race} or meta["parser_version"] != 2:
        raise ValueError("Niezgodny wyścig lub wersja parsera telemetrii")
    measured = {}
    for row in data.to_pylist():
        key = (f"{meta['year']}/{row['Event']}", row["Driver"], row["LapNumber"])
        if key in measured:
            raise ValueError(f"Powtórzony klucz telemetrii: {key}")
        measured[key] = [row[name] if _known(row[name]) else None for name in names]
    keys = list(map(itemgetter(*KEY), laps.select(KEY).to_pylist()))
    if extra := measured.keys() - set(keys):
        raise ValueError(f"Telemetria ma {len(extra)} kluczy spoza partii")
    empty = [None] * len(names)
    rows = [measured.get(key, empty) for key in keys]
    for i, name in enumerate(names):
        laps = laps.append_column(name, pa.array([row[i] for row in rows], type=pa.float64()))
    return laps, len(measured)


def label_batch(ctx: Context) -> int:
    if ctx.options:
        raise ValueError(f"Nieznane opcje labels: {sorted(ctx.options)}")
    laps = pq.ParquetFile(ctx.inputs["laps"]).read()
    metadata = {"label_version": LABEL_VERSION, "input_rows": str(len(laps)), "telemetry_keys": "0"}
    if "telemetry" in ctx.inputs:
        laps, matches = _attach_telemetry(laps, ctx.inputs)
        metadata["telemetry_keys"] = str(matches)
    result = annotate(laps)
    pq.write_table(result.replace_schema_metadata(metadata), ctx.output)
    return len(result)
