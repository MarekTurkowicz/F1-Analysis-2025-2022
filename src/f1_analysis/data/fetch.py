"""Pobieranie wyścigów przez tif1 do wspólnego cache. Każdy wyścig zapisujemy osobno.

Okrążenia trafiają do cache/tif1/{rok}_{wyścig}_race.parquet, a agregaty telemetrii do
cache/{rok}/{prefiks}_lapfeat.parquet i _meta.json. To te same pliki, które czyta runner.
"""
import gc
import json
import re
import time
import unicodedata
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .. import store
from ..config import check_name
from ..runner import file_hash
from ..stages.labels import COMPOUNDS, annotate

CACHE_FILE = r"cache/[\w/-]+\.(parquet|json)"  # jedyne ścieżki danych w zamrożonym zbiorze
PARSER_VERSION = 2     # zgodny z notebookami analizy i z etapem labels
CORNER_WINDOW_M = 60   # okno ±m wokół wierzchołka zakrętu przy szukaniu prędkości minimalnej
DIRTY_AIR_S = 1.0      # odstęp [s] do auta z przodu uznawany za jazdę w brudnym powietrzu
FULL_COVERAGE = 0.95   # poniżej tego udziału okrążeń z telemetrią warto ponowić pobranie
REQUIRED = {"Driver", "LapNumber", "LapTime", "TrackStatus", "PitInTime", "PitOutTime",
            "Compound", "TyreLife", "Stint"}
TEXT = ("Driver", "Team", "Compound", "TrackStatus", "DriverNumber", "DeletedReason")
TIF1_TEL = {
    "Time": "time", "RPM": "rpm", "Speed": "speed", "nGear": "gear", "Throttle": "throttle",
    "Brake": "brake", "DRS": "drs", "Distance": "distance", "DriverAhead": "DriverAhead",
    "DistanceToDriverAhead": "DistanceToDriverAhead", "AccelerationX": "acc_x", "AccelerationY": "acc_y",
}
# Wyścigi 2025 z raportów korelacji. Reguły projektu każą zostawić je po stronie rozwojowej.
ANALYSED = frozenset(f"2025/{race}" for race in (
    "austrian", "azerbaijan", "emilia_romagna", "dutch", "miami", "singapore", "qatar", "las_vegas"))


def race_slug(event: str) -> str:
    """Ta sama nazwa, której etap laps oczekuje w konfiguracji."""
    text = unicodedata.normalize("NFKD", event.removesuffix(" Grand Prix"))
    slug = text.encode("ascii", "ignore").decode().lower().replace(" ", "_")
    check_name(slug)
    return slug


def telemetry_prefix(event: str) -> str:
    """Pierwszy człon nazwy, tak jak w cache notebooków analizy."""
    return race_slug(event).split("_")[0]


def paths(root: Path, year: int, event: str) -> dict[str, Path]:
    folder = root / "cache" / str(year)
    prefix = telemetry_prefix(event)
    return {
        "laps": root / "cache" / "tif1" / f"{year}_{race_slug(event)}_race.parquet",
        "telemetry": folder / f"{prefix}_lapfeat.parquet",
        "meta": folder / f"{prefix}_meta.json",
    }


def _replace(path: Path, write) -> None:
    """Zapisz obok i podmień. Przerwana sesja nie zostawia uciętego pliku."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_name(path.name + ".tmp")
    write(pending)
    pending.replace(path)


def list_races(tif1, years) -> list[tuple[int, str]]:
    """Rozegrane wyścigi. Od najnowszego sezonu, żeby przerwane pobieranie dało spójny zakres."""
    today = pd.Timestamp.now(tz="UTC").tz_localize(None)
    races = []
    for year in sorted(set(years), reverse=True):
        schedule = pd.DataFrame(tif1.get_event_schedule(year))
        rounds = pd.to_numeric(schedule["RoundNumber"], errors="coerce")
        dates = (pd.to_datetime(schedule["EventDate"], errors="coerce") if "EventDate" in schedule
                 else pd.Series(pd.NaT, index=schedule.index))
        # Brak daty nie wyklucza wyścigu. O dostępności danych decyduje samo pobranie.
        chosen = schedule[(rounds > 0) & ~(dates > today)].assign(_round=rounds).sort_values("_round")
        events = chosen["EventName"].astype(str).tolist()
        prefixes = [telemetry_prefix(event) for event in events]
        if len(set(prefixes)) != len(prefixes):
            raise ValueError(f"{year}: dwa wyścigi mają ten sam prefiks plików telemetrii")
        races.extend((year, event) for event in events)
    return races


def _seconds(values: pd.Series) -> pd.Series:
    if pd.api.types.is_timedelta64_dtype(values):
        return values.dt.total_seconds()
    return pd.to_numeric(values, errors="coerce")


def prepare_laps(raw, year: int, event: str) -> pd.DataFrame:
    """Pełna chronologia z czasami w sekundach. Niczego nie filtrujemy."""
    laps = pd.DataFrame(raw).copy()
    if missing := REQUIRED - set(laps.columns):
        raise ValueError(f"Brak kolumn okrążeń: {sorted(missing)}")
    if laps.empty or laps.duplicated(["Driver", "LapNumber"]).any():
        raise ValueError("Pusta tabela lub powtórzone okrążenia")
    laps = laps.drop(columns=[c for c in ("index", "drv", "team", "LapStartDate", "Year", "Event", "Session")
                              if c in laps])
    for name in laps.columns:
        if pd.api.types.is_timedelta64_dtype(laps[name]):
            laps[name] = laps[name].dt.total_seconds()
    for name in ("LapTime", "PitInTime", "PitOutTime"):
        laps[name] = _seconds(laps[name]).astype(float)
    for name in TEXT:
        if name in laps:
            laps[name] = laps[name].astype("string")
    laps.insert(0, "Session", "Race")
    laps.insert(0, "Event", event)
    laps.insert(0, "Year", year)
    return laps


def lap_features(lap: pd.DataFrame, corner_distances) -> dict | None:
    """Agregaty jednego okrążenia, jak w notebookach analizy. Udziały ważymy czasem próbek."""
    t = pd.DataFrame(lap).reindex(columns=list(TIF1_TEL)).rename(columns=TIF1_TEL)
    t["time"] = _seconds(t["time"])
    ahead = t["DriverAhead"].notna().to_numpy() & ~t["DriverAhead"].astype(str).isin(["None", "nan", ""]).to_numpy()
    t = t.drop(columns="DriverAhead").apply(pd.to_numeric, errors="coerce").astype(float)
    order = np.argsort(t["time"].to_numpy(), kind="stable")
    t, ahead = t.iloc[order], ahead[order]
    c = {name: t[name].to_numpy() for name in t.columns}
    if len(t) < 20 or not np.isfinite(c["time"]).all():
        return None
    dt = np.diff(c["time"], prepend=c["time"][0])
    total = dt.sum()
    if total <= 0:
        return None

    def share(mask):
        return float(dt[mask].sum() / total)

    def mean(values):
        return float(np.nansum(values * dt) / total) if np.isfinite(values).any() else np.nan

    v, throttle, brake, ax, ay = c["speed"], c["throttle"], c["brake"] > 0, c["acc_x"], c["acc_y"]
    ms = v / 3.6
    gap = c["DistanceToDriverAhead"] / np.maximum(ms, 1)
    with warnings.catch_warnings():
        # Kanał bez pomiarów daje brak wartości, nie błąd.
        warnings.simplefilter("ignore", category=RuntimeWarning)
        corners = [np.nanmin(v[near]) if (near := np.abs(c["distance"] - d) <= CORNER_WINDOW_M).any() else np.nan
                   for d in corner_distances]
        return {
            "Tel_Duration": float(total),
            "Speed_mean": mean(v), "Speed_max": float(np.nanmax(v)), "Speed_p10": float(np.nanpercentile(v, 10)),
            "Throttle_mean": mean(throttle), "FullThrottle_share": share(throttle >= 98),
            "Brake_share": share(brake), "Brake_events": int(np.sum(brake[1:] & ~brake[:-1])),
            "Coast_share": share((throttle < 5) & ~brake),
            "GearShifts": int(np.sum(np.diff(c["gear"]) != 0)), "RPM_mean": mean(c["rpm"]),
            "DRS_share": share((c["drs"] == 1) | (c["drs"] >= 10)),
            "LatAcc_absmean": mean(np.abs(ay)), "LatAcc_p95": float(np.nanpercentile(np.abs(ay), 95)),
            "BrakeDecel_p05": float(np.nanpercentile(ax, 5)), "TractionAcc_p95": float(np.nanpercentile(ax, 95)),
            "LatLoad": mean(np.abs(ay) * ms) * total / 1000, "LongLoad": mean(np.abs(ax) * ms) * total / 1000,
            "DirtyAir_share": share(ahead & (gap < DIRTY_AIR_S)),
            "GapAhead_median_s": float(np.nanmedian(np.where(ahead, gap, np.nan))) if ahead.any() else np.nan,
            "CornerMinSpeed_mean": float(np.nanmean(corners)) if np.isfinite(corners).any() else np.nan,
        }


def telemetry_table(session, event: str, known: set) -> tuple[pd.DataFrame, int]:
    """Jedno wadliwe okrążenie nie usuwa całego wyścigu. Zwracamy też liczbę odrzuconych."""
    corners = pd.DataFrame(session.get_circuit_info().corners)
    distances = corners["Distance"].dropna().tolist() if "Distance" in corners else []
    rows, rejected = [], 0
    for (driver, lap), samples in sorted(session.fetch_all_laps_telemetry().items()):
        if (str(driver), int(lap)) not in known:
            rejected += 1
            continue
        try:
            features = lap_features(samples, distances)
        except (KeyError, TypeError, ValueError, AttributeError):
            features = None
        if features is None:
            rejected += 1
            continue
        rows.append({"Event": event, "Driver": str(driver), "LapNumber": int(lap), **features})
    return pd.DataFrame(rows), rejected


def _lap_keys(path: Path) -> set:
    laps = pq.ParquetFile(path).read(columns=["Driver", "LapNumber"]).to_pylist()
    return {(row["Driver"], int(row["LapNumber"])) for row in laps}


def telemetry_status(root: Path, year: int, event: str) -> dict:
    """Pokrycie liczymy z plików, nie z deklaracji w metadanych."""
    files = paths(root, year, event)
    empty = {"rows": 0, "coverage": 0.0, "usable": False, "source": None}
    if not (files["laps"].is_file() and files["telemetry"].is_file() and files["meta"].is_file()):
        return empty
    try:
        meta = json.loads(files["meta"].read_text(encoding="utf-8"))
        data = pq.ParquetFile(files["telemetry"]).read(columns=["Event", "Driver", "LapNumber"]).to_pylist()
    except (OSError, ValueError, pa.ArrowException):
        return empty
    keys = {(row["Driver"], int(row["LapNumber"])) for row in data}
    laps = _lap_keys(files["laps"])
    usable = (meta.get("year") == year and meta.get("event") == event
              and meta.get("parser_version") == PARSER_VERSION and bool(keys)
              and len(keys) == len(data) and keys <= laps and {row["Event"] for row in data} == {event})
    return {"rows": len(data), "coverage": len(keys & laps) / len(laps), "usable": usable,
            "source": meta.get("source") or meta.get("repository")}


def fetch_race(tif1, root: Path, year: int, event: str, *, telemetry: bool, retry: bool) -> str:
    """Uzupełnij tylko brakujące pliki. Istniejących okrążeń nigdy nie nadpisujemy."""
    files = paths(root, year, event)
    need_laps = not files["laps"].is_file()
    state = telemetry_status(root, year, event)
    need_telemetry = telemetry and (not state["usable"] or (retry and state["coverage"] < FULL_COVERAGE))
    if not need_laps and not need_telemetry:
        return "gotowe wcześniej"
    session = tif1.get_session(year, event, "Race")
    if need_laps:
        laps = prepare_laps(session.laps, year, event)
        _replace(files["laps"], lambda path: laps.to_parquet(path, index=False))
    elif need_telemetry:
        session.laps  # tif1 wyznacza listę okrążeń przed pobraniem telemetrii
    done = ["okrążenia"] if need_laps else []
    if need_telemetry:
        table, rejected = telemetry_table(session, event, _lap_keys(files["laps"]))
        # Słabsza powtórka nie zastępuje pełniejszych danych.
        if len(table) and (not state["usable"] or len(table) > state["rows"]):
            meta = {"event": event, "year": year, "parser_version": PARSER_VERSION, "source": "tif1",
                    "tif1_version": str(tif1.__version__), "n_tel_laps": len(table),
                    "rejected_laps": rejected, "samples": False}
            files["meta"].unlink(missing_ok=True)  # stare metadane nie mogą opisywać nowej tabeli
            _replace(files["telemetry"], lambda path: table.to_parquet(path, index=False))
            _replace(files["meta"], lambda path: path.write_text(json.dumps(meta, indent=2), encoding="utf-8"))
            done.append(f"telemetria {len(table)} okr.")
        else:
            done.append("brak nowej telemetrii")
    return ", ".join(done)


def fetch_all(tif1, root: Path, races, *, telemetry: bool, retry: bool = False) -> dict[str, str]:
    """Błąd jednego wyścigu nie zatrzymuje reszty. Zwróć listę nieudanych."""
    failed = {}
    for i, (year, event) in enumerate(races, 1):
        start = time.monotonic()
        try:
            status = fetch_race(tif1, root, year, event, telemetry=telemetry, retry=retry)
            store.push_cache(root, paths(root, year, event).values())
        except Exception as exc:  # biblioteka zgłasza wiele rodzajów błędów sieci i danych
            status = f"BŁĄD {type(exc).__name__}: {exc}"[:200]
            failed[f"{year}/{race_slug(event)}"] = status
        print(f"[{i}/{len(races)}] {year} {event} | {status} | {time.monotonic() - start:.0f} s", flush=True)
        gc.collect()
    return failed


def inspect_race(root: Path, year: int, event: str) -> dict | None:
    """Jakość jednego wyścigu. Wymiany liczy ta sama funkcja, która tworzy etykiety."""
    files = paths(root, year, event)
    if not files["laps"].is_file():
        return None
    table = pq.ParquetFile(files["laps"]).read()
    laps = len(table)
    table = table.set_column(table.schema.get_field_index("LapNumber"), "LapNumber",
                             table["LapNumber"].cast(pa.int32()))
    table = table.append_column("RaceId", pa.array([f"{year}/{event}"] * laps))
    table = table.append_column("DriverId", table["Driver"])
    labels = annotate(table).select(["ChangeEvent", "Compound", "TyreLife", "Eligible", "ChangeNext3"]).to_pylist()
    used = [row["ChangeNext3"] for row in labels if row["Eligible"] and row["ChangeNext3"] is not None]
    compounds = [row["Compound"] for row in labels]
    state = telemetry_status(root, year, event)
    return {
        "race": f"{year}/{race_slug(event)}", "year": year, "event": event, "n_laps": laps,
        "drivers": len(set(table["DriverId"].to_pylist())),
        "changes": sum(row["ChangeEvent"] == 1 for row in labels),
        "unknown_events": sum(row["ChangeEvent"] is None for row in labels),
        "ml_rows": len(used), "positives": sum(used),
        "wet_pct": round(100 * sum(c in ("INTERMEDIATE", "WET") for c in compounds) / laps, 1),
        "missing_compound_pct": round(100 * sum(c not in COMPOUNDS for c in compounds) / laps, 1),
        "missing_age_pct": round(100 * sum(row["TyreLife"] is None for row in labels) / laps, 1),
        "telemetry_pct": round(100 * state["coverage"], 1), "telemetry_ok": state["usable"],
        "telemetry_source": state["source"],
    }


def pick_test(report: pd.DataFrame, every: int = 3) -> list[str]:
    """Propozycja testu: co trzeci wyścig 2025 spoza raportów korelacji, bez patrzenia na wyniki."""
    chosen = report[(report.year == 2025) & ~report.race.isin(ANALYSED)]
    return chosen.race.tolist()[every - 1::every]


def write_config(path: Path, report: pd.DataFrame, test: list[str], version: str) -> int:
    """Konfiguracja runnera bez wyścigów testowych, żeby nikt ich nie użył przypadkiem."""
    check_name(version)
    lines = [
        "# Plik wygenerowany przez fetch_data.py. Obejmuje tylko wyścigi rozwojowe z wymianami opon.",
        f"# Odłożone na test (propozycja do zatwierdzenia): {', '.join(test) or 'none'}",
        f'version = "{version}"', "seed = 42", "",
        "[stages.dataset]", "extra_features = true", "skip_single_class = true", "",
    ]
    chosen = report[~report.race.isin(test)]
    for row in chosen.itertuples():
        lines += ["[[batches]]", f"year = {row.year}", f'race = "{race_slug(row.event)}"', 'source = "tif1"']
        if row.telemetry_ok:
            lines.append(f'telemetry = "{telemetry_prefix(row.event)}"')
        lines.append("")
    _replace(path, lambda pending: pending.write_text("\n".join(lines), encoding="utf-8"))
    return len(chosen)


def build_report(root: Path, races, failed: dict[str, str], version: str, tif1_version: str) -> pd.DataFrame:
    """Zapisz pokrycie, manifest plików, konfigurację i propozycję testu."""
    rows, files = [], {}
    for year, event in races:
        key = f"{year}/{race_slug(event)}"
        try:
            row = inspect_race(root, year, event)
        except (OSError, ValueError, KeyError, pa.ArrowException) as exc:
            failed[key] = f"nieczytelne dane: {type(exc).__name__}: {exc}"[:200]
            continue
        if row is None:
            continue
        rows.append(row)
        files[key] = {
            name: {"file": path.relative_to(root).as_posix(), "bytes": path.stat().st_size, "sha256": file_hash(path)}
            for name, path in paths(root, year, event).items() if path.is_file()
        }
    if not rows:
        raise ValueError("Brak pobranych wyścigów")
    # Kolejność chronologiczna: sezon rosnąco, runda jak w kalendarzu.
    report = pd.DataFrame(rows).sort_values("year", kind="stable").reset_index(drop=True)
    usable = report[(report.changes > 0) & (report.ml_rows > 0)]
    test = pick_test(usable)
    folder = root / "datasets" / version
    _replace(folder / "coverage.csv", lambda path: report.to_csv(path, index=False))
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(), "version": version, "tif1": tif1_version,
        "parser_version": PARSER_VERSION, "races": files, "failed": failed,
        "without_changes": report[~report.race.isin(usable.race)].race.tolist(), "test_proposal": test,
    }
    _replace(folder / "manifest.json",
             lambda path: path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"))
    write_config(folder / "config.toml", usable, test, version)
    return report


def snapshot_files(root: Path, version: str) -> dict[str, Path]:
    """Wszystko, czego potrzebują dalsze etapy: konfiguracja, raport i pliki wyścigów."""
    folder = root / "datasets" / version
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    files = [folder / name for name in ("coverage.csv", "manifest.json", "config.toml")]
    files += [root / item["file"] for race in manifest["races"].values() for item in race.values()]
    return {path.relative_to(root).as_posix(): path for path in files}


def load_snapshot(root: Path, version: str) -> bool:
    """Wczytaj zamrożony zbiór ze wspólnego folderu. False, gdy tej wersji jeszcze nie ma."""
    check_name(version)
    source = store.shared()
    if source is None or not (source / "datasets" / f"{version}.zip").is_file():
        return False
    allowed = rf"{CACHE_FILE}|datasets/{version}/(coverage\.csv|manifest\.json|config\.toml)"
    if not store.load_zip(source / "datasets" / f"{version}.zip", root, allowed):
        raise ValueError(f"Nie da się odczytać zbioru {version}. Spróbuj ponownie za chwilę")
    manifest = json.loads((root / "datasets" / version / "manifest.json").read_text(encoding="utf-8"))
    for item in (item for race in manifest["races"].values() for item in race.values()):
        if not re.fullmatch(CACHE_FILE, item["file"]) or file_hash(root / item["file"]) != item["sha256"]:
            raise ValueError(f"Zbiór {version} jest uszkodzony: {item['file']}")
    return True


def freeze_snapshot(root: Path, version: str) -> bool:
    source = store.shared()
    return source is not None and store.save_zip(
        source / "datasets" / f"{version}.zip", snapshot_files(root, version), root)


def parse_years(text: str) -> list[int]:
    """'2019-2025' albo '2024,2025'."""
    if match := re.fullmatch(r"(\d{4})-(\d{4})", text.strip()):
        years = list(range(int(match[1]), int(match[2]) + 1))
    else:
        years = [int(part) for part in text.split(",")]
    if not years or min(years) < 2018:
        raise ValueError("Podaj sezony od 2018, np. 2019-2025 albo 2024,2025")
    return years
