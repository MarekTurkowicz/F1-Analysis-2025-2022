"""Kontrola klucza obserwacji i jednostek bez usuwania zdarzeń."""
import random
import unicodedata

import pyarrow as pa
import pyarrow.parquet as pq

from ..runner import Context


def _demo(year: int, seed: int) -> pa.Table:
    rng = random.Random(seed + year - 2025)
    rows = []
    for driver in ("AAA", "BBB"):
        for lap in range(1, 7):
            pit = driver == "AAA" and lap == 3
            out = driver == "AAA" and lap == 4
            rows.append({
                "Year": year, "Session": "Race", "Event": "Demo Grand Prix",
                "Driver": driver, "LapNumber": lap,
                "LapTime": round(90 + rng.random() + 10 * (pit or out), 3),
                "PitInTime": 275.0 if pit else None, "PitOutTime": 296.0 if out else None,
                "TrackStatus": "4" if lap == 5 else "1",
                "Rainfall": False,
                "Compound": "MEDIUM", "TyreLife": lap - 3 if driver == "AAA" and lap > 3 else lap,
                "Stint": 2 if driver == "AAA" and lap > 3 else 1,
            })
    return pa.Table.from_pylist(rows)


def prepare(ctx: Context) -> int:
    if ctx.options:
        raise ValueError(f"Nieznane opcje laps: {sorted(ctx.options)}")
    if ctx.batch.source == "synthetic":
        table = _demo(ctx.batch.year, ctx.seed)
    else:
        table = pq.ParquetFile(ctx.inputs["source"]).read()
    required = {"Year", "Session", "Event", "Driver", "LapNumber", "LapTime",
                "TrackStatus", "PitInTime", "PitOutTime", "Compound", "TyreLife", "Stint"}
    if missing := required - set(table.column_names):
        raise ValueError(f"Brak kolumn: {sorted(missing)}")
    if {"RaceId", "DriverId"}.intersection(table.column_names):
        raise ValueError("Oczekiwano tabeli źródłowej bez wyliczonych identyfikatorów")
    if set(table["Year"].to_pylist()) != {ctx.batch.year} or set(table["Session"].to_pylist()) != {"Race"}:
        raise ValueError("Oczekiwano jednej sesji Race ze wskazanego roku")
    events = set(table["Event"].to_pylist())
    if len(events) != 1 or None in events:
        raise ValueError("Partia musi obejmować jeden wyścig")
    event = events.pop()
    slug = unicodedata.normalize("NFKD", event.removesuffix(" Grand Prix"))
    if slug.encode("ascii", "ignore").decode().lower().replace(" ", "_") != ctx.batch.race:
        raise ValueError(f"Niezgodny wyścig: {event}")
    for name in ("LapTime", "PitInTime", "PitOutTime"):
        kind = table[name].type
        if not (pa.types.is_floating(kind) or pa.types.is_integer(kind)):
            raise ValueError(f"{name} musi zawierać sekundy w formacie liczbowym")
    laps = table["LapNumber"].cast(pa.int32(), safe=True)
    drivers = table["Driver"].to_pylist()
    keys = set(zip(drivers, laps.to_pylist()))
    if len(keys) != len(table) or any(not d or n is None or n < 1 for d, n in keys):
        raise ValueError("Niepoprawny lub powtarzający się klucz okrążenia")
    table = table.set_column(table.schema.get_field_index("LapNumber"), "LapNumber", laps)
    table = table.append_column("RaceId", pa.array([f"{ctx.batch.year}/{event}"] * len(table)))
    table = table.append_column("DriverId", table["Driver"])
    table = table.replace_schema_metadata().sort_by([("DriverId", "ascending"), ("LapNumber", "ascending")])
    pq.write_table(table, ctx.output)
    return len(table)
