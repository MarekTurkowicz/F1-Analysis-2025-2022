"""Cechy, selekcja i modele. Testy obejmują też każdy element dodany w steps/."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from run_pipeline import Config, PROJECT, pipeline

import numpy as np
import pandas as pd
import pyarrow as pa

from f1_analysis import registry
from f1_analysis.experiment import (
    Plan, fingerprint, build, compute_metrics, evaluate, make_folds, run_experiment, training_data,
)
from f1_analysis.final import load_final, predict, train_final
from f1_analysis.report import compare_hypotheses, feature_stability, plot_selection, smallest_good, summarize
from f1_analysis.steps.eda import _slopes
from f1_analysis.stages.labels import SPEED, TELEMETRY, annotate
from f1_analysis.data.table import compute_features, load_table


def race(seed=1, n_laps=24, name="Test Grand Prix"):
    """Dwóch kierowców, wymiana na 8. i 16. okrążeniu, SC na 12."""
    rng = np.random.default_rng(seed)
    rows = []
    for driver in ("AAA", "BBB"):
        for lap in range(1, n_laps + 1):
            stint = 1 + (lap > 8) + (lap > 16)
            age = lap - (0, 0, 8, 16)[stint]
            rows.append({
                "RaceId": f"2024/{name}", "DriverId": driver, "Driver": driver, "Team": "T", "Event": name,
                "LapNumber": lap, "LapTime": 90 + .1 * age + rng.normal(0, .02), "TrackStatus": "4" if lap == 12 else "1",
                "PitInTime": lap * 100. if lap in (8, 16) else None,
                "PitOutTime": lap * 100. - 70 if lap in (9, 17) else None,
                "Compound": ("", "SOFT", "MEDIUM", "HARD")[stint], "TyreLife": float(age), "Stint": float(stint),
                "FreshTyre": True, "Position": 1., "Rainfall": False, "Time": lap * 100., "WeatherTime": lap * 100. - 5,
                "Sector1Time": 30., "Sector2Time": 30. + .1 * age, "Sector3Time": 30.,
                "SpeedI1": 300., "SpeedI2": 300., "SpeedFL": 300., "SpeedST": 300.,
                "TrackTemp": 30. + lap, "AirTemp": 20., "Humidity": 50., "Pressure": 1000., "WindSpeed": 2.,
                SPEED: 120. - .5 * age, **{n: float(rng.random()) for n in TELEMETRY},
            })
    return pa.Table.from_pylist(rows)


def ml_data(races=6, n_rows=60):
    rng = np.random.default_rng(0)
    y = np.tile([0, 0, 0, 1], races * n_rows // 4)
    X = pd.DataFrame({"a": y + rng.normal(0, .4, len(y)), "b": rng.normal(size=len(y)),
                      "c": np.nan, "d": rng.choice(["x", "y"], len(y)).astype(object)})
    return X, y, np.repeat([f"r{i}" for i in range(races)], n_rows).astype(object)


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.groups = registry.load("features")

    def test_no_feature_uses_the_future(self):
        """Cechy okrążenia t nie mogą się zmienić, gdy usuniemy wszystko po t."""
        whole = race()
        numbers = np.array(whole["LapNumber"].to_pylist())
        full = compute_features(annotate(whole), self.groups, 24)
        for t in (3, 8, 9, 12, 13, 15, 18, 23):
            truncated = compute_features(annotate(whole.filter(pa.array(numbers <= t))), self.groups, 24)
            for row, number in ((t - 1, t - 1), (2 * t - 1, 24 + t - 1)):
                for name in full:
                    a, b = truncated[name].iloc[row], full[name].iloc[number]
                    same = (pd.isna(a) and pd.isna(b)) or a == b or (
                        not isinstance(a, str) and not pd.isna(a) and not pd.isna(b) and np.isclose(a, b))
                    self.assertTrue(same, f"{name} zagląda w przyszłość na okrążeniu {t}: {a} != {b}")

    def test_known_values(self):
        features = compute_features(annotate(race()), self.groups, 24).iloc[:24].set_index(pd.RangeIndex(1, 25))
        self.assertEqual(features.loc[10, "LapsSinceChange"], 2)
        self.assertEqual(features.loc[20, "CompoundsUsed"], 3)
        self.assertAlmostEqual(features.loc[6, "RaceProgress"], .25)
        self.assertAlmostEqual(features.loc[6, "PaceTrend"], .1, delta=.03)
        # Okrążenie 1 nie jest czyste, więc początek stintu to okrążenia 2-4 (średni wiek 3).
        self.assertAlmostEqual(features.loc[7, "CornerSpeedLoss"], 2.0)
        self.assertAlmostEqual(features.loc[7, "SectorTimeLoss"], .4)
        self.assertTrue(np.isnan(features.loc[13, "PaceDelta"]))
        # Po SC na 12. okrążeniu średnia z trzech wraca dopiero na 15.
        self.assertTrue(features.loc[[13, 14], "RollingLapTime3"].isna().all())
        self.assertFalse(np.isnan(features.loc[15, "RollingLapTime3"]))
        self.assertEqual(features.loc[5, "Track"], "Test Grand Prix")

    def test_late_weather_and_missing_columns(self):
        table = race()
        number = table.schema.get_field_index("WeatherTime")
        late_table = table.set_column(number, "WeatherTime", pa.array([1e9] * len(table)))
        self.assertTrue(compute_features(annotate(late_table), self.groups, 24)["TrackTemp"].isna().all())
        without = compute_features(annotate(table.drop_columns([*TELEMETRY, SPEED])), self.groups, 24)
        self.assertTrue(without[["LatLoad", "CumulativeBraking", "CornerSpeedLoss"]].isna().all().all())
        self.assertEqual(set(self.groups["pace_history"].columns) - set(without), set())


class ExperimentTests(unittest.TestCase):
    def plan(self, **changes):
        base = dict(name="test", feature_sets={"base": ["tyres"]}, models=["logistic"], preprocessing=["standard"],
                    selection=["none"], balancing=["none"], k=[2], folds=3, inner_folds=2, grid=False)
        return Plan(**{**base, **changes})

    def test_every_module_works(self):
        """Każda selekcja, preprocessing, balansowanie i model przechodzi cały trening."""
        X, y, groups = ml_data()
        folds = make_folds(X, y, groups, 3, 42)
        default_variant = {"preprocessing": "standard", "selection": "none", "k": 2, "balancing": "none",
                    "model": "logistic"}
        for kind, field in (("preprocessing",) * 2, ("selection",) * 2, ("balancing",) * 2, ("models", "model")):
            for name, item in registry.load(kind).items():
                with self.subTest(kind=kind, name=name):
                    scores, details = evaluate({**default_variant, field: name}, self.plan(), X, y, groups, ["d"], folds)
                    self.assertTrue(np.isfinite(scores).all())
                    if kind == "selection" and item.uses_k:
                        self.assertTrue(all(len(f["columns"]) == 2 for f in details))
                    if name != "baseline":
                        self.assertGreater(compute_metrics(y, scores, groups)["ap_mean"], .5)

    def test_grid_search_and_grouped_folds(self):
        X, y, groups = ml_data()
        folds = make_folds(X, y, groups, 3, 42)
        self.assertEqual(sorted(np.concatenate([w for _, w in folds])), list(range(len(y))))
        variant = {"preprocessing": "standard", "selection": "none", "k": None, "balancing": "none", "model": "tree"}
        _, details = evaluate(variant, self.plan(grid=True), X, y, groups, ["d"], folds)
        self.assertIn("model__max_depth", details[0]["params"])
        with self.assertRaises(ValueError):
            make_folds(X, y, groups, 7, 42)

    def test_preprocessing_learns_from_training_only(self):
        X, y, groups = ml_data()
        mask = groups != "r0"
        variant = {"preprocessing": "standard", "selection": "none", "k": None, "balancing": "none",
                   "model": "logistic"}
        model = build(variant, list(X), ["d"], 42).fit(X[mask], y[mask])
        average = model.named_steps["preprocessing"].named_transformers_["numeric"][-1].mean_[0]
        self.assertAlmostEqual(average, X.loc[mask, "a"].mean())

    def test_plan_variants_and_errors(self):
        names = [n for n, _ in self.plan(selection=["none", "kbest"], k=[2, 5]).variants()]
        self.assertEqual(len(names), 3)
        for bad in ({"models": ["nie_ma"]}, {"feature_sets": {"x": ["nie_ma"]}}, {"horizon": 2}, {"k": [0]}, {"folds": 1}):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.plan(**bad).validate()
        for path in sorted((PROJECT / "config/experiments").glob("*.toml")):
            with self.subTest(path=path.name):
                self.assertTrue(list(Plan.load(path).variants()))

    def test_from_races_to_ranking_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = Config.load(PROJECT / "config/synthetic.toml")
            result = pipeline(cfg, root, targets=["table"])["features"]["table"]
            self.assertEqual(result.rows, 36)
            self.assertTrue(pipeline(cfg, root, targets=["table"])["features"]["table"].skipped)
            table, meta = load_table(result.path)
            X, y, _, _ = training_data(table, meta, 3)
            self.assertFalse({"Target3", "ChangeEvent", "RaceId", "StintId"} & set(X))
            self.assertEqual(len(y), 9)
            directory = root / "artifacts" / cfg.version
            plan = self.plan(feature_sets={"a": ["tyres"], "b": ["tyres", "race"]})
            self.assertEqual(len(run_experiment(plan, directory)), 2)
            record = directory / "experiments/test/variants/a__standard__none__none__logistic.json"
            saved_at = record.stat().st_mtime_ns
            run_experiment(plan, directory)
            self.assertEqual(record.stat().st_mtime_ns, saved_at)
            # Własna siatka parametrów zmienia odcisk, a dla nieużytego modelu jest błędem.
            tuned = replace(plan, grid=True, grids={"logistic": {"C": [0.5]}})
            tuned.validate()
            self.assertEqual(tuned.model_grid("logistic"), {"C": [0.5]})
            variant = next(plan.variants())[1]
            other = replace(tuned, grids={"logistic": {"C": [2.0]}})
            self.assertNotEqual(fingerprint(tuned, variant, ["tyres"], "x"), fingerprint(other, variant, ["tyres"], "x"))
            with self.assertRaises(ValueError):
                replace(tuned, grids={"forest": {"max_depth": [2]}}).validate()
            # Model z eksperymentu: zapis, odczyt i predykcja bez uczenia.
            path = train_final(plan, directory)
            result = predict(load_final(path), table)
            self.assertEqual(len(result), len(table))
            self.assertTrue(result["score"].between(0, 1).all())
            self.assertTrue(path.with_name("demo.png").is_file())
            with self.assertRaises(ValueError):
                predict(load_final(path), table.drop(columns="TyreLife"))
            with self.assertRaises(ValueError):  # innego ziarna jeszcze nie policzono
                train_final(replace(plan, seed=7), directory)
            self.assertIn("Eksperyment test", summarize(directory))
            run_experiment(replace(plan, seed=7), directory)
            self.assertNotEqual(record.stat().st_mtime_ns, saved_at)
            self.assertEqual(json.loads(record.read_text(encoding="utf-8"))["purpose"], "development")


class ReportTests(unittest.TestCase):
    def test_metrics_of_perfect_scores(self):
        y = np.array([0, 0, 0, 1] * 2)
        result = compute_metrics(y, y.astype(float), np.repeat(["a", "b"], 4).astype(object))
        for name in ("ap_mean", "specificity", "balanced_accuracy", "mcc"):
            self.assertAlmostEqual(result[name], 1)
        self.assertAlmostEqual(result["brier"], 0)

    def test_smallest_set_within_tolerance(self):
        ranking = pd.DataFrame({
            "variant": ["all", "k10", "k5"], "selection": ["none", "kbest", "kbest"], "ap_mean": [.40, .39, .30],
            "mean_columns": [40, 10, 5], **{name: "x" for name in ("feature_set", "preprocessing", "balancing", "model")},
        })
        self.assertEqual(smallest_good(ranking)["variant"], "k10")
        with tempfile.TemporaryDirectory() as tmp:
            plot_selection(ranking, Path(tmp) / "selection.png")
            self.assertTrue((Path(tmp) / "selection.png").is_file())


    def test_hypotheses_and_stability(self):
        shared = {"model": "logistic", "preprocessing": "standard", "selection": "kbest", "k": 1, "balancing": "none",
                  "folds": [{"columns": ["a"]}, {"columns": ["b"]}]}
        races = [f"r{i}" for i in range(8)]
        base = {**shared, "feature_set": "base", "ap_by_race": dict.fromkeys(races, .3)}
        corners = {**shared, "feature_set": "h2_corners", "ap_by_race": dict.fromkeys(races, .4)}
        weather = {**shared, "feature_set": "h3_weather",
                   "ap_by_race": {race: .3 + (-1) ** i * .1 for i, race in enumerate(races)}}
        result = compare_hypotheses([base, corners, weather]).set_index("thesis")
        self.assertAlmostEqual(result.loc["H2 zakręty", "ap_gain"], .1)
        self.assertEqual(result.loc["H2 zakręty", "verdict"], "wsparta")
        self.assertEqual(result.loc["H3 pogoda", "verdict"], "nierozstrzygnięta")
        self.assertEqual(set(feature_stability([base])["fold_share"]), {.5})


class EdaTests(unittest.TestCase):
    def table(self):
        raw = annotate(race(n_laps=24))
        features = compute_features(raw, registry.load("features"), 24)
        base = raw.select(["RaceId", "DriverId", "Eligible", "ChangeEvent", "ChangeNext3"]).to_pandas()
        base = base.rename(columns={"ChangeNext3": "Target3"}).assign(Lap=raw["LapNumber"].to_pylist())
        for h in (1, 5):
            base[f"Target{h}"] = base["Target3"]
        return pd.concat([base, features], axis=1)

    def test_every_analysis_runs(self):
        meta = {"groups": {n: list(g.columns) for n, g in registry.load("features").items()},
                "categorical": [k for g in registry.load("features").values() for k in g.categorical]}
        with tempfile.TemporaryDirectory() as tmp:
            for name, item in registry.load("eda").items():
                with self.subTest(name=name):
                    self.assertIsInstance(item.function(self.table(), meta, Path(tmp)), str)
            gains = pd.read_csv(Path(tmp) / "pace_gain.csv")
            filters = pd.read_csv(Path(tmp) / "row_filters.csv").iloc[0]
            self.assertEqual((filters["laps"], filters["tyre_changes"]), (48, 4))
            self.assertGreater(filters["model_rows"], filters["positives"])
            pairs = pd.read_csv(Path(tmp) / "correlations.csv").set_index(["feature_1", "feature_2"])
            self.assertAlmostEqual(pairs.loc[("RaceProgress", "LapsRemaining"), "spearman"], -1)
        # Wymiana na 8.: przed okrążenia 3-7 (wiek 3-7), po 10, 11, 13, 14 (wiek 2, 3, 5, 6; bez SC na 12.).
        self.assertAlmostEqual(gains.iloc[0]["PaceGain"], .1, delta=.05)

    def test_degradation_is_separated_from_race_progress(self):
        rng = np.random.default_rng(0)
        rows = []
        for i in range(20):
            pit_lap = 15 + i
            for lap in range(1, 61):
                compound, age = ("MEDIUM", lap) if lap <= pit_lap else ("HARD", lap - pit_lap)
                rows.append({"DriverId": str(i), "LapNumber": lap, "TyreLife": age, "Compound": compound,
                                "LapTime": 90 - .05 * lap + {"MEDIUM": .08, "HARD": .03}[compound] * age
                                + rng.normal(0, .05)})
        result = _slopes(pd.DataFrame(rows))
        self.assertAlmostEqual(result["MEDIUM"][1], .08, delta=.01)
        self.assertAlmostEqual(result["HARD"][1], .03, delta=.01)


if __name__ == "__main__":
    unittest.main()
