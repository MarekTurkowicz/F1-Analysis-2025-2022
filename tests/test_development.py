"""Integracja partii, telemetrii, etykiet i podziału grupowego."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from run_pipeline import Config, PROJECT, pipeline
from f1_analysis.development import FEATURES, fold_indices, load_development
from f1_analysis.stages.labels import SPEED, telemetry_inputs
from f1_analysis.stages.laps import _demo


class DevelopmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = Config.load(PROJECT / "config/synthetic.toml")
        self.directory = self.root / "artifacts" / self.cfg.version

    def build(self):
        return pipeline(self.cfg, self.root, targets=["dataset"])

    def test_cv_and_feature_contract(self):
        results = self.build()
        x, y, groups, keys, cv = load_development(self.directory)
        self.assertEqual(len(cv), 3)
        self.assertEqual(len(x), 9)
        self.assertEqual(x.column_names, list(FEATURES))
        self.assertFalse({"RaceId", "StintId", "ChangeEvent", "ChangeNext3", "PitInTime"} & set(x.column_names))
        self.assertEqual(x[SPEED].null_count, 9)
        self.assertEqual(y.null_count, 0)
        self.assertEqual(keys["RaceId"].to_pylist(), groups)
        self.assertEqual(keys["LapNumber"].to_pylist(), x["LapNumber"].to_pylist())
        validated = []
        for train, valid in cv:
            self.assertTrue({groups[i] for i in train}.isdisjoint(groups[i] for i in valid))
            self.assertEqual({y[i].as_py() for i in valid}, {0, 1})
            self.assertEqual({y[i].as_py() for i in train}, {0, 1})
            validated.extend(valid)
        self.assertEqual(sorted(validated), list(range(len(y))))
        report = json.loads(results["development"]["splits"].path.read_text())
        self.assertEqual(report["test"], [])
        self.assertEqual(report["seed"], self.cfg.seed)
        for counts in report["counts"].values():
            self.assertEqual(counts["laps"], counts["labels_rows"])
            self.assertEqual(counts["used"], counts["used_positive"] + counts["used_negative"])
            self.assertEqual(counts["used"] + counts["eligible_unknown"]
                             + sum(counts["excluded"].values()), counts["laps"])
        self.assertTrue(all(r.skipped for stages in self.build().values() for r in stages.values()))

    def test_split_rejects_leakage_and_incomplete_validation(self):
        a = {"train": ["b"], "validation": ["a"]}
        b = {"train": ["a"], "validation": ["b"]}
        for bad in ([a], [a, a, b], [a, dict(b, train=["a", "b"])], [a, dict(b, train=[])]):
            with self.assertRaises(ValueError):
                fold_indices(["a", "b"], bad)
        with self.assertRaises(ValueError):
            pipeline(self.cfg, self.root, targets=["dataset"], batches=["2025/demo"])
        self.assertFalse(self.directory.exists())

    def test_detect_damage_and_resume(self):
        output = self.build()["development"]
        output["splits"].path.write_text("{}")
        with self.assertRaises(ValueError):
            load_development(self.directory)
        repaired = self.build()["development"]
        self.assertTrue(repaired["dataset"].skipped)
        self.assertFalse(repaired["splits"].skipped)
        self.cfg = replace(self.cfg, seed=5)
        self.assertFalse(any(r.skipped for r in self.build()["development"].values()))

    def pilot_fixture(self):
        config = Config.load(PROJECT / "config/pilot.toml")
        self.cfg = replace(config, batches=config.batches[2:])
        for batch in self.cfg.batches:
            path = batch.input_file(self.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            event = batch.race.replace("_", " ").title() + " Grand Prix"
            raw = _demo(batch.year, 7).to_pylist()
            pq.write_table(pa.Table.from_pylist([dict(row, Event=event) for row in raw]), path)
            inputs = telemetry_inputs(batch, self.root)
            inputs["meta"].parent.mkdir(parents=True, exist_ok=True)
            inputs["meta"].write_text(json.dumps({"year": batch.year, "event": event, "parser_version": 2}))
            partial = [{"Event": event, "Driver": "AAA", "LapNumber": 2, SPEED: 160.0}]
            pq.write_table(pa.Table.from_pylist(partial), inputs["telemetry"])
        return telemetry_inputs(self.cfg.batches[0], self.root)

    def test_left_join_and_telemetry_invalidation(self):
        inputs = self.pilot_fixture()
        results = self.build()
        table = pq.read_table(results["2025/qatar"]["labels"].path)
        self.assertEqual(len(table), 12)
        self.assertEqual(table[SPEED].null_count, 11)
        speed = pq.read_table(inputs["telemetry"])
        pq.write_table(speed.set_column(3, SPEED, pa.array([170.0])), inputs["telemetry"])
        changed = self.build()
        self.assertTrue(changed["2025/qatar"]["laps"].skipped)
        self.assertFalse(changed["2025/qatar"]["labels"].skipped)
        self.assertTrue(changed["2025/las_vegas"]["labels"].skipped)
        self.assertFalse(changed["development"]["dataset"].skipped)
        self.assertFalse(changed["development"]["splits"].skipped)

    def test_invalid_telemetry(self):
        inputs = self.pilot_fixture()
        source = inputs["telemetry"]
        speed = pq.read_table(source)
        for invalid in [pa.concat_tables([speed, speed]), speed.set_column(2, "LapNumber", pa.array([88]))]:
            pq.write_table(invalid, source)
            with self.assertRaisesRegex(ValueError, "telemetrii|Telemetria"):
                self.build()
        pq.write_table(speed, source)
        meta = json.loads(inputs["meta"].read_text())
        inputs["meta"].write_text(json.dumps(dict(meta, year=2024)))
        with self.assertRaisesRegex(ValueError, "Niezgodny"):
            self.build()
        source.unlink()
        with self.assertRaises(FileNotFoundError):
            self.build()

    def test_missing_class_stops_aggregate(self):
        self.pilot_fixture()
        path = self.cfg.batches[0].input_file(self.root)
        rows = [r for r in pq.read_table(path).to_pylist() if r["Driver"] == "AAA"]
        pq.write_table(pa.Table.from_pylist(rows), path)
        with self.assertRaisesRegex(ValueError, "obu klas"):
            self.build()
        manifest = self.root / "artifacts" / self.cfg.version / "dataset/manifest.json"
        self.assertEqual(json.loads(manifest.read_text())["status"], "failed")
