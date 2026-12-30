"""Testy bez sieci, konta Google i rzeczywistych danych kierowców."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from run_pipeline import PROJECT, STAGES
from f1_analysis.config import Batch, Config
from f1_analysis.runner import run


def broken_stage(ctx):
    ctx.output.write_text("niepełny wynik")
    raise RuntimeError("awaria operacji")


def missing_output(ctx):
    return 0


class RunnerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = Config.load(PROJECT / "config/demo.toml")

    def demo(self, cfg=None, stages=STAGES, **kwargs):
        return run(cfg or self.cfg, self.root, stages, **kwargs)["2025/demo"]

    def test_demo_outputs_and_resume(self):
        results = self.demo()
        self.assertEqual(list(results), ["laps", "summary"])
        self.assertFalse(any(r.skipped for r in results.values()))
        laps = pq.read_table(results["laps"].path)
        self.assertEqual(len(laps), 12)
        self.assertEqual(laps["PitInTime"].null_count, 11)
        self.assertIn("4", laps["TrackStatus"].to_pylist())
        summary = json.loads(results["summary"].path.read_text())
        self.assertEqual([row["count"] for row in summary["drivers"]], [2, 4])
        for r in results.values():
            manifest = json.loads(r.path.with_name("manifest.json").read_text())
            self.assertEqual(manifest["status"], "success")
            self.assertEqual(manifest["rows"], r.rows)
            self.assertEqual(manifest["spec"]["seed"], self.cfg.seed)
        self.assertTrue(all(r.skipped for r in self.demo().values()))
        self.assertFalse(any(r.skipped for r in self.demo(force=True).values()))

    def test_targets_and_local_config_invalidation(self):
        self.assertEqual(list(self.demo(targets=["laps"])), ["laps"])
        stages = self.demo(targets=["summary"])
        self.assertTrue(stages["laps"].skipped)
        self.assertFalse(stages["summary"].skipped)
        cfg = replace(self.cfg, stages={"summary": {"min_laps": 3}})
        changed = self.demo(cfg)
        self.assertTrue(changed["laps"].skipped)
        self.assertFalse(changed["summary"].skipped)
        report = json.loads(changed["summary"].path.read_text())
        self.assertIsNone(report["drivers"][0]["median_s"])
        self.assertFalse(any(r.skipped for r in self.demo(replace(cfg, seed=7)).values()))

    def test_code_change_invalidates_descendants_even_if_output_identical(self):
        helper = self.root / "shared.py"
        stages = (replace(STAGES[0], helpers=(helper,)), STAGES[1])
        helper.write_text("A = 1")
        self.demo(stages=stages)
        self.assertTrue(all(r.skipped for r in self.demo(stages=stages).values()))
        helper.write_text("A = 2")
        self.assertFalse(any(r.skipped for r in self.demo(stages=stages).values()))

    def test_damaged_missing_or_incomplete_artifacts(self):
        path = self.demo()["summary"].path
        for bad in ["{", "null", '{"status":"running"}', '{"status":"failed"}']:
            path.with_name("manifest.json").write_text(bad)
            self.assertFalse(self.demo()["summary"].skipped)
        path.write_text("błąd")
        self.assertFalse(self.demo()["summary"].skipped)
        path.unlink()
        self.assertFalse(self.demo()["summary"].skipped)

    def test_failure_does_not_publish_partial_file_or_reuse_failed_manifest(self):
        output = self.demo()["summary"].path
        original = output.read_bytes()
        for func, error in [(broken_stage, RuntimeError), (missing_output, ValueError)]:
            stages = (STAGES[0], replace(STAGES[1], execute=func))
            with self.assertRaises(error):
                self.demo(stages=stages)
            self.assertEqual(output.read_bytes(), original)
            failed = json.loads(output.with_name("manifest.json").read_text())
            self.assertEqual(failed["status"], "failed")
            resumed = self.demo()
            self.assertTrue(resumed["laps"].skipped)
            self.assertFalse(resumed["summary"].skipped)

    def pilot_fixture(self):
        table = pq.read_table(self.demo()["laps"].path).drop(["RaceId", "DriverId"])
        cfg = Config.load(PROJECT / "config/pilot.toml")
        batches = cfg.batches[:2]
        for batch in batches:
            path = batch.input_file(self.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            data = table.set_column(table.schema.get_field_index("Event"), "Event",
                                    pa.array([batch.race.title() + " Grand Prix"] * len(table)))
            pq.write_table(data, path)
        return replace(cfg, batches=batches)

    def test_changed_input_only_invalidates_its_own_batch(self):
        cfg = self.pilot_fixture()
        first, second = cfg.batches
        only = run(cfg, self.root, STAGES, batches=[second.key])
        self.assertEqual(list(only), [second.key])
        run(cfg, self.root, STAGES)
        source = first.input_file(self.root)
        pq.write_table(pq.read_table(source).slice(1), source)
        results = run(cfg, self.root, STAGES)
        self.assertEqual(results[first.key]["laps"].rows, 11)
        self.assertFalse(any(r.skipped for r in results[first.key].values()))
        self.assertTrue(all(r.skipped for r in results[second.key].values()))

    def test_missing_source_and_duplicate_laps(self):
        cfg = self.pilot_fixture()
        first, second = cfg.batches
        source = second.input_file(self.root)
        table = pq.read_table(source)
        source.unlink()
        with self.assertRaises(FileNotFoundError):
            run(cfg, self.root, STAGES)
        folder = self.root / "artifacts" / cfg.version
        failed = folder / "laps" / second.key / "manifest.json"
        self.assertEqual(json.loads(failed.read_text())["status"], "failed")
        self.assertFalse((folder / "summary" / second.key).exists())
        pq.write_table(pa.concat_tables([table, table]), source)
        with self.assertRaisesRegex(ValueError, "klucz"):
            run(cfg, self.root, STAGES)
        pq.write_table(table, source)
        results = run(cfg, self.root, STAGES)
        self.assertTrue(all(r.skipped for r in results[first.key].values()))
        self.assertFalse(any(r.skipped for r in results[second.key].values()))

    def test_reject_invalid_plans_before_running(self):
        with self.assertRaises(ValueError):
            Batch(2025, "../invalid", "tif1")
        with self.assertRaises(ValueError):
            replace(self.cfg, batches=self.cfg.batches * 2)
        with self.assertRaises(ValueError):
            self.demo(targets=["typo"])
        with self.assertRaises(ValueError):
            self.demo(batches=["2025/unknown"])
        with self.assertRaisesRegex(ValueError, "Cykl"):
            self.demo(stages=(replace(STAGES[0], needs=("summary",)), STAGES[1]))
        self.assertFalse((self.root / "artifacts").exists())

    def test_cli_root_and_exit_status(self):
        cmd = [sys.executable, str(PROJECT / "run_pipeline.py")]
        env = dict(os.environ, F1_ROOT=str(self.root))
        subprocess.run(cmd + ["--stage", "laps"], env=env, cwd=self.root, check=True, capture_output=True)
        self.assertTrue((self.root / "artifacts/demo-v1/laps/2025/demo/laps.parquet").exists())
        failure = subprocess.run(cmd + ["--config", str(PROJECT / "config/pilot.toml")],
                                 env=env, cwd=self.root, capture_output=True)
        self.assertNotEqual(failure.returncode, 0)
