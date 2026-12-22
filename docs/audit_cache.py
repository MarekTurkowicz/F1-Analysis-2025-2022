"""Lokalny audyt tabel Race z sezonów 2024 i 2025. Nie zapisuje danych."""
from pathlib import Path
import os

import pandas as pd

ROOT = Path(os.environ.get("F1_ROOT", "F1-Research")) / "cache"
KEY = ["Year", "Event", "Driver", "LapNumber"]
PILOT = {
    "Austrian Grand Prix": None,
    "Azerbaijan Grand Prix": None,
    "Las Vegas Grand Prix": "las",
    "Qatar Grand Prix": "qatar",
}
FIELDS = ["Compound", "Stint", "TyreLife", "LapTime", "PitInTime", "PitOutTime", "TrackStatus"]


def load_races():
    paths = sorted((ROOT / "tif1").glob("202[45]_*_race.parquet"))
    if not paths:
        raise FileNotFoundError(f"Brak plików wyścigowych w {ROOT / 'tif1'}")
    frames = []
    for path in paths:
        frame = pd.read_parquet(path, columns=KEY + FIELDS + ["Session"])
        if (frame.empty or not frame.Session.eq("Race").all()
                or frame.Year.nunique() != 1 or frame.Event.nunique() != 1
                or str(frame.Year.iloc[0]) != path.name[:4]):
            raise ValueError(f"Niezgodny zakres danych w {path.name}")
        frames.append(frame)
    laps = pd.concat(frames, ignore_index=True).sort_values(KEY)
    if laps[KEY].isna().any().any() or laps.duplicated(KEY).any() or (laps.LapNumber % 1 != 0).any():
        raise ValueError("Brak, duplikat lub niecałkowity numer okrążenia w kluczu")
    print("Pliki Race i bajty", len(paths), sum(f.stat().st_size for f in paths))
    print(laps.groupby("Year").agg(wyscigi=("Event", "nunique"), okrazenia=("LapNumber", "size")))
    print("Braki w polach", laps[FIELDS].isna().sum().to_dict())
    missing = laps[["Compound", "Stint", "TyreLife"]].isna()
    print(missing[missing.any(axis=1)].groupby([laps.Year, laps.Event]).sum())
    return laps


def inspect_stops(laps):
    after = laps.groupby(KEY[:-1]).shift(-1)
    adjacent = after.LapNumber.eq(laps.LapNumber + 1)
    pairs = adjacent & laps.PitInTime.notna() & after.PitOutTime.notna()
    if not (laps.PitInTime[pairs] < after.PitOutTime[pairs]).all():
        raise ValueError("Niespójna kolejność wjazdu i wyjazdu")
    compounds = ["SOFT", "MEDIUM", "HARD", "WET", "INTERMEDIATE"]
    known = laps.Compound.isin(compounds) & after.Compound.isin(compounds)
    different = known & laps.Compound.ne(after.Compound)
    same = known & ~different
    lower = after.TyreLife.lt(laps.TyreLife).fillna(False)
    higher = after.Stint.gt(laps.Stint).fillna(False)
    continued = after.Stint.eq(laps.Stint) & after.TyreLife.eq(laps.TyreLife + 1)
    counts = {
        "inna mieszanka": (pairs & different).sum(),
        "ta sama, wzrost stintu i spadek wieku": (pairs & same & higher & lower).sum(),
        "ta sama, wzrost stintu bez wykazanego spadku wieku": (pairs & same & higher & ~lower).sum(),
        "ta sama, ciągłość stintu i wieku": (pairs & same & continued).sum(),
        "brak mieszanki": (pairs & ~known).sum(),
    }
    print("Luki wewnętrzne", (after.LapNumber.notna() & ~adjacent).sum())
    print("Pary wjazd–wyjazd", pairs.sum())
    for name, count in counts.items():
        print(name, count)
    print("Inne pary", pairs.sum() - sum(counts.values()))
    print("Wjazdy bez pary", laps.PitInTime.notna().sum() - pairs.sum())
    print("Wyjazdy bez pary", laps.PitOutTime.notna().sum() - pairs.sum())
    print("Zmiana mieszanki bez pary", (adjacent & ~pairs & different).sum())


def inspect_pilot(laps):
    pilot = laps[(laps.Year == 2025) & laps.Event.isin(PILOT)]
    print("Pilotaż", len(pilot))
    print(pilot.groupby("Event").size().reindex(PILOT, fill_value=0))
    for event, slug in PILOT.items():
        if not slug:
            continue
        base = pilot[pilot.Event == event]
        for kind in ["laps", "lapfeat"]:
            path = ROOT / "2025" / f"{slug}_{kind}.parquet"
            other = pd.read_parquet(path).assign(Year=2025)
            joined = base.merge(other, how="outer", on=KEY, validate="1:1",
                                indicator=True, suffixes=("", "_raw"))
            print(event, kind, joined["_merge"].value_counts().to_dict())
            if not joined["_merge"].eq("both").all() or joined.empty:
                raise ValueError(f"Niezgodne klucze w {path.name}")
            if kind == "laps":
                for field in FIELDS:
                    pd.testing.assert_series_equal(
                        joined[field], joined[field + "_raw"], check_names=False,
                        check_dtype=False, check_exact=True,
                    )
                print("Zgodne pola", ", ".join(FIELDS))


if __name__ == "__main__":
    races = load_races()
    inspect_stops(races)
    inspect_pilot(races)
