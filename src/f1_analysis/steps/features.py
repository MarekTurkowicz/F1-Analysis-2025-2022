"""Cechy znane po okrążeniu t. Grupy są osobne, żeby dało się porównać tezy H2-H4."""
import pandas as pd

from .. import registry
from ..stages.labels import SPEED, TELEMETRY

SECTORS = ("Sector1Time", "Sector2Time", "Sector3Time")


def clean(laps, name):
    """Wartości tylko z okrążeń bez boksu, neutralizacji i braków."""
    return laps[name].where(laps["Eligible"] & laps["StintId"].notna())


def rolling_stat(laps, name, count, function, minimum=None):
    """Statystyka z kolejnych czystych okrążeń, z bieżącym włącznie. Nie przechodzi przez SC, boks ani luki."""
    values = clean(laps, name).dropna()
    if values.empty:
        return clean(laps, name)
    groups = values.groupby(laps["SegmentId"].loc[values.index])
    return groups.rolling(count, min_periods=minimum or count).agg(function).droplevel(0).reindex(laps.index)


def stint_baseline(laps, name, count=3):
    """Średnia z pierwszych (najwyżej trzech) czystych okrążeń stintu, znanych do tej chwili."""
    values = clean(laps, name).dropna()
    if values.empty:
        return clean(laps, name)
    stints = laps["StintId"].loc[values.index]
    first = values.where(values.groupby(stints).cumcount() < count)
    return first.groupby(stints).transform(lambda s: s.expanding().mean()).reindex(laps.index)


@registry.features(
    "tyres", "Wiek, mieszanka i historia opon",
    inputs=("TyreLife", "FreshTyre", "Stint", "Compound"),
    columns={
        "TyreLife": "wiek kompletu, okrążenia", "Compound": "mieszanka",
        "FreshTyre": "1 = komplet nowy przy założeniu", "Stint": "numer stintu",
        "LapsSinceChange": "okrążenia od ostatniej wymiany, z bieżącym",
        "CompoundsUsed": "liczba różnych mieszanek do tej pory (na sucho przepisy wymagają dwóch)",
    },
    categorical=("Compound",))
def tyres(laps):
    start = pd.to_numeric(laps["StintId"].str.rsplit("/", n=1).str[-1], errors="coerce")
    is_new = laps["Compound"].notna() & ~laps["Compound"].duplicated()
    return {
        **{name: laps[name] for name in ("TyreLife", "FreshTyre", "Stint", "Compound")},
        "LapsSinceChange": laps["LapNumber"] - start + 1, "CompoundsUsed": is_new.cumsum(),
    }


@registry.features(
    "race", "Numer okrążenia, postęp wyścigu i pozycja",
    # PlannedLaps dodaje etap table: maksimum okrążeń na tym torze ze wszystkich sezonów.
    inputs=("Position", "PlannedLaps"),
    columns={"LapNumber": "numer okrążenia", "Position": "miejsce",
             "RaceProgress": "część planowanego dystansu, 0–1", "LapsRemaining": "okrążenia do planowanej mety"})
def race(laps):
    return {"LapNumber": laps["LapNumber"], "Position": laps["Position"],
            "RaceProgress": laps["LapNumber"] / laps["PlannedLaps"],
            "LapsRemaining": laps["PlannedLaps"] - laps["LapNumber"]}


@registry.features(
    "weather", "Pogoda i jej interakcja z wiekiem opon",
    inputs=("TrackTemp", "AirTemp", "Humidity", "Pressure", "WindSpeed", "Rainfall", "TyreLife"),
    columns={"TrackTemp": "temperatura toru, °C", "AirTemp": "temperatura powietrza, °C",
             "Humidity": "wilgotność, %", "Pressure": "ciśnienie, hPa", "WindSpeed": "wiatr, m/s",
             "Rainfall": "1 = pada", "TyreTempInteraction": "wiek opon × temperatura toru"})
def weather(laps):
    names = ("TrackTemp", "AirTemp", "Humidity", "Pressure", "WindSpeed", "Rainfall")
    return {**{name: laps[name] for name in names}, "TyreTempInteraction": laps["TyreLife"] * laps["TrackTemp"]}


PACE = {
    "LapTime": "czas okrążenia, s", "Sector1Time": "sektor 1, s", "Sector2Time": "sektor 2, s",
    "Sector3Time": "sektor 3, s", "SpeedI1": "pułapka 1, km/h", "SpeedI2": "pułapka 2, km/h",
    "SpeedFL": "linia mety, km/h", "SpeedST": "prosta, km/h",
}


@registry.features("pace", "Tempo bieżącego okrążenia", inputs=tuple(PACE), columns=PACE)
def pace(laps):
    return {name: laps[name] for name in PACE}


@registry.features(
    "pace_history", "Utrata i trend tempa w stincie", inputs=("LapTime", *SECTORS),
    columns={
        "PaceDelta": "zmiana względem poprzedniego okrążenia, s",
        "PaceTrend": "(czas t − czas t−3) / 3, s/okr.", "PaceLoss": "strata do początku stintu, s",
        "RollingLapTime3": "średnia z 3 kolejnych czystych okrążeń, s",
        "RollingLapTime5": "średnia z 5 kolejnych czystych okrążeń, s",
        "PaceVolatility": "odchylenie standardowe z najwyżej 5 kolejnych czystych okrążeń, s",
        "SectorTimeLoss": "największa strata w jednym sektorze do początku stintu, s",
    })
def pace_history(laps):
    lap_time = clean(laps, "LapTime")
    # SegmentId obejmuje wyłącznie kolejne czyste okrążenia bez przerwy.
    segment = lap_time.groupby(laps["SegmentId"])
    losses = pd.DataFrame({name: clean(laps, name) - stint_baseline(laps, name) for name in SECTORS})
    return {
        "PaceDelta": segment.diff(), "PaceTrend": segment.diff(3) / 3,
        "PaceLoss": lap_time - stint_baseline(laps, "LapTime"),
        "RollingLapTime3": rolling_stat(laps, "LapTime", 3, "mean"),
        "RollingLapTime5": rolling_stat(laps, "LapTime", 5, "mean"),
        "PaceVolatility": rolling_stat(laps, "LapTime", 5, "std", minimum=3),
        "SectorTimeLoss": losses.max(axis=1),
    }


@registry.features(
    "corners", "Prędkość w zakrętach i jej spadek", inputs=(SPEED,),
    columns={SPEED: "średnia z minimalnych prędkości w zakrętach, km/h",
             "CornerSpeedLoss": "spadek względem początku stintu, km/h"})
def corners(laps):
    return {SPEED: laps[SPEED], "CornerSpeedLoss": stint_baseline(laps, SPEED) - clean(laps, SPEED)}


@registry.features(
    "telemetry", "Hamowanie, gaz, przeciążenia i ich suma w stincie", inputs=(*TELEMETRY, "LapTime"),
    columns={**{name: "agregat okrążenia, opis w docs/feature_catalog.md" for name in TELEMETRY},
             "CumulativeBraking": "łączny czas hamowania w stincie, s",
             "CumulativeLateralLoad": "suma LatLoad w stincie"})
def telemetry(laps):
    # Okrążenie bez telemetrii ma pustą sumę, ale nie zeruje kolejnych.
    return {
        **{name: laps[name] for name in TELEMETRY},
        "CumulativeBraking": (laps["Brake_share"] * laps["LapTime"]).groupby(laps["StintId"]).cumsum(),
        "CumulativeLateralLoad": laps["LatLoad"].groupby(laps["StintId"]).cumsum(),
    }


@registry.features(
    "context", "Tor, zespół i kierowca", inputs=("Event", "Team", "Driver"),
    columns={"Track": "nazwa wyścigu", "Team": "zespół", "Driver": "kierowca"},
    categorical=("Track", "Team", "Driver"))
def context(laps):
    return {"Track": laps["Event"], "Team": laps["Team"], "Driver": laps["Driver"]}
