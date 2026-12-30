"""Pobieranie bez sieci. Bibliotekę tif1 zastępuje prosta atrapa."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import run_pipeline
from run_pipeline import Config, pipeline

import numpy as np
import pandas as pd

from f1_analysis.data import fetch
from f1_analysis.development import EXTRA, FEATURES, load_development
from f1_analysis.stages.laps import _demo


def samples(shift=0.0, count=40):
    return pd.DataFrame({
        "Time": pd.to_timedelta(np.arange(count) * 0.25, unit="s"), "RPM": 10000, "nGear": 5,
        "Speed": np.linspace(200, 100, count) + shift, "Throttle": 100.0, "Brake": False, "DRS": 0,
        "Distance": np.linspace(0, 1000, count), "DriverAhead": None, "DistanceToDriverAhead": np.nan,
        "AccelerationX": 1.0, "AccelerationY": -2.0,
    })


class FakeSession:
    def __init__(self, laps, telemetry):
        self.laps, self.telemetry = laps, telemetry

    def get_circuit_info(self):
        return SimpleNamespace(corners=pd.DataFrame({"Number": [1], "Distance": [500.0]}))

    def fetch_all_laps_telemetry(self):
        return self.telemetry


class FakeTif1:
    """Dwa rozegrane wyścigi, testy zimowe i wyścig z przyszłości."""
    __version__ = "test"

    def __init__(self, changes=True):
        self.calls, self.changes = [], changes
        self.missing = set()

    def get_event_schedule(self, year):
        return pd.DataFrame({
            "RoundNumber": [0, 2, 1, 3],
            "EventName": ["Pre-Season Testing", "São Paulo Grand Prix", "Qatar Grand Prix", "Dutch Grand Prix"],
            "EventDate": pd.to_datetime([f"{year}-02-01", f"{year}-05-01", f"{year}-04-01", "2200-01-01"]),
        })

    def get_session(self, year, event, name):
        assert name == "Race"
        self.calls.append((year, event))
        if event in self.missing:
            raise RuntimeError("brak danych")
        laps = _demo(year, 1).to_pandas().drop(columns=["Year", "Session", "Event"])
        if not self.changes and event.startswith("Qatar"):
            laps = laps[laps.Driver == "BBB"].reset_index(drop=True)
        for column in ("LapTime", "PitInTime", "PitOutTime"):
            laps[column] = pd.to_timedelta(laps[column], unit="s")
        telemetry = {(r.Driver, int(r.LapNumber)): samples(r.LapNumber) for r in laps.itertuples()}
        return FakeSession(laps, telemetry)


class FetchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tif1 = FakeTif1()
        self.races = fetch.list_races(self.tif1, [2025])

    def fetch(self, **options):
        return fetch.fetch_all(self.tif1, self.root, self.races, **{"telemetry": True, **options})

    def test_names_years_and_calendar(self):
        self.assertEqual(self.races, [(2025, "Qatar Grand Prix"), (2025, "São Paulo Grand Prix")])
        self.assertEqual(fetch.race_slug("São Paulo Grand Prix"), "sao_paulo")
        self.assertEqual(fetch.telemetry_prefix("Las Vegas Grand Prix"), "las")
        self.assertEqual(fetch.race_slug("70th Anniversary Grand Prix"), "70th_anniversary")
        self.assertEqual(fetch.parse_years("2023-2025"), [2023, 2024, 2025])
        self.assertEqual(fetch.parse_years("2024,2025"), [2024, 2025])
        self.assertEqual([y for y, _ in fetch.list_races(self.tif1, [2024, 2025])], [2025, 2025, 2024, 2024])
        for bad in ("2025-2024", "2010-2012", "abc"):
            with self.assertRaises(ValueError):
                fetch.parse_years(bad)

    def test_features_and_bad_lap(self):
        row = fetch.lap_features(samples(), [500.0])
        self.assertAlmostEqual(row["Tel_Duration"], 9.75)
        self.assertEqual(row["FullThrottle_share"], 1.0)
        self.assertAlmostEqual(row["LatAcc_absmean"], 2.0)
        self.assertTrue(140 < row["CornerMinSpeed_mean"] < 150)
        self.assertTrue(np.isnan(row["GapAhead_median_s"]))
        self.assertIsNone(fetch.lap_features(samples(count=5), [500.0]))
        self.assertIsNone(fetch.lap_features(pd.DataFrame(), [500.0]))
        session = FakeSession(None, {("AAA", 1): samples(), ("AAA", 2): pd.DataFrame(), ("CCC", 1): samples()})
        table, rejected = fetch.telemetry_table(session, "Qatar Grand Prix", {("AAA", 1), ("AAA", 2)})
        self.assertEqual((len(table), rejected), (1, 2))

    def test_resume_and_one_failed_race(self):
        self.tif1.missing = {"Qatar Grand Prix"}
        self.assertEqual(list(self.fetch()), ["2025/qatar"])
        self.tif1.missing = set()
        self.tif1.calls.clear()
        self.assertEqual(self.fetch(), {})
        self.assertEqual(self.tif1.calls, [(2025, "Qatar Grand Prix")])
        self.tif1.calls.clear()
        self.assertEqual(self.fetch(retry=True), {})
        self.assertEqual(self.tif1.calls, [])
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_existing_laps_are_kept_when_adding_telemetry(self):
        self.fetch(telemetry=False)
        files = fetch.paths(self.root, *self.races[0])
        before = files["laps"].read_bytes()
        self.assertFalse(files["telemetry"].exists())
        self.fetch()
        self.assertEqual(files["laps"].read_bytes(), before)
        self.assertTrue(fetch.telemetry_status(self.root, *self.races[0])["usable"])

    def test_foreign_telemetry_is_not_used(self):
        self.fetch()
        files = fetch.paths(self.root, *self.races[0])
        table = pd.read_parquet(files["telemetry"])
        table.loc[0, "LapNumber"] = 99
        table.to_parquet(files["telemetry"], index=False)
        self.assertFalse(fetch.telemetry_status(self.root, *self.races[0])["usable"])

    def test_report_config_and_pipeline(self):
        self.races = fetch.list_races(self.tif1, [2023, 2024])
        self.fetch()
        report = fetch.build_report(self.root, self.races, {}, "test-v1", "test")
        self.assertEqual(report.year.tolist(), [2023, 2023, 2024, 2024])
        self.assertEqual(report.changes.tolist(), [1] * 4)
        folder = self.root / "datasets/test-v1"
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["races"]["2024/sao_paulo"]), 3)
        cfg = Config.load(folder / "config.toml")
        self.assertEqual(len(cfg.batches), 4)
        results = pipeline(cfg, self.root, targets=["dataset"])
        x, y, _, _, cv = load_development(self.root / "artifacts/test-v1")
        self.assertEqual(x.column_names, [*FEATURES, *EXTRA])
        self.assertEqual(len(cv), 4)
        self.assertEqual(x["Speed_mean"].null_count, 0)
        self.assertEqual(x["AirTemp"].null_count, len(x))
        splits = json.loads(results["development"]["splits"].path.read_text(encoding="utf-8"))
        self.assertEqual(splits["values"], sum(len(x) - x[name].null_count for name in x.column_names))

    def test_races_without_changes_are_left_out(self):
        self.tif1 = FakeTif1(changes=False)
        self.races = fetch.list_races(self.tif1, [2023, 2024])
        self.fetch()
        fetch.build_report(self.root, self.races, {}, "test-v1", "test")
        folder = self.root / "datasets/test-v1"
        self.assertEqual([b.key for b in Config.load(folder / "config.toml").batches],
                         ["2023/sao_paulo", "2024/sao_paulo"])
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["without_changes"], ["2023/qatar", "2024/qatar"])

    def test_test_proposal_excludes_analysed_races(self):
        names = [f"2025/r{i}" for i in range(7)]
        report = pd.DataFrame({"year": [2024] + [2025] * 8, "race": ["2024/x", "2025/qatar", *names]})
        self.assertEqual(fetch.pick_test(report), ["2025/r2", "2025/r5"])


if __name__ == "__main__":
    unittest.main()
