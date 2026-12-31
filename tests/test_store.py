"""Kilka osób na jednym wspólnym folderze. Osoba to osobny katalog roboczy, jak osobna sesja Colaba."""
import io
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from run_pipeline import Config, PROJECT, pipeline

from f1_analysis import experiment, store
from f1_analysis.data import fetch
from f1_analysis.experiment import Plan, run_experiment
from f1_analysis.report import summarize

CFG = Config.load(PROJECT / "config/synthetic.toml")


class SharedFolderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.shared = self.base / "F1-DATABASE"
        self.shared.mkdir()
        self.plan = Plan(name="test", feature_sets={"a": ["tyres"], "b": ["tyres", "race"]}, models=["logistic"],
                         preprocessing=["standard"], selection=["none"], balancing=["none"], k=[2], folds=3,
                         inner_folds=2, grid=False)

    def person(self, name):
        """Przełącz się na sesję innej osoby i zwróć jej katalog roboczy."""
        for patcher in (patch.dict(os.environ, {"F1_SHARED": str(self.shared), "F1_USER": name}),
                        patch.object(store, "SESSION", name)):
            patcher.start()
            self.addCleanup(patcher.stop)
        return self.base / name

    def table(self, root):
        return pipeline(CFG, root, targets=["table"])

    def experiment(self, root, plan=None):
        output = io.StringIO()
        with redirect_stdout(output):
            ranking = run_experiment(plan or self.plan, root / "artifacts" / CFG.version)
        return ranking, output.getvalue()

    def test_second_person_computes_nothing(self):
        first = self.person("anna")
        self.assertFalse(self.table(first)["features"]["table"].skipped)
        ranking, _ = self.experiment(first)
        second = self.person("piotr")
        with patch("f1_analysis.data.table.compute_features", side_effect=AssertionError("tabela liczona drugi raz")):
            results = self.table(second)
        self.assertTrue(all(r.skipped for stages in results.values() for r in stages.values()))
        with patch.object(experiment, "evaluate", side_effect=AssertionError("wariant liczony drugi raz")):
            copied, output = self.experiment(second)
        self.assertEqual(output.count("ze wspólnego folderu"), 2)
        self.assertEqual(copied["ap_mean"].tolist(), ranking["ap_mean"].tolist())

    def test_claimed_variant_is_left_for_the_end(self):
        root = self.person("anna")
        self.table(root)
        table_sha = experiment.file_hash(root / "artifacts" / CFG.version / "table/table.parquet")
        name, variant = next(self.plan.variants())
        key = experiment.fingerprint(self.plan, variant, ["tyres"], table_sha)
        self.assertIsNone(store.claim("variants", key))
        root = self.person("piotr")
        self.table(root)
        _, output = self.experiment(root)
        self.assertIn(f"{name} | liczy teraz anna", output)
        self.assertLess(output.index("[1/2] b__"), output.index("[2/2] a__"))
        self.assertFalse(list(self.shared.rglob("*.claim")))

    def test_old_claim_expires(self):
        self.person("anna")
        store.claim("variants", "x")
        self.person("piotr")
        self.assertEqual(store.claim("variants", "x"), "anna")
        with patch.object(time, "time", return_value=time.time() + store.CLAIM_SECONDS + 1):
            self.assertIsNone(store.claim("variants", "x"))

    def test_results_stay_separate_and_meet_in_summary(self):
        first = self.person("anna")
        self.table(first)
        self.experiment(first)
        store.publish(first / "artifacts" / CFG.version)
        published = self.shared / "results/anna" / CFG.version / "experiments/test/results.csv"
        before = published.read_bytes()
        second = self.person("piotr")
        directory = second / "artifacts" / CFG.version
        self.table(second)
        self.experiment(second, Plan(**{**vars(self.plan), "folds": 2}))
        store.publish(directory)
        self.assertEqual(published.read_bytes(), before)
        store.collect(directory)
        text = summarize(directory)
        self.assertIn("Eksperyment test\n", text)
        self.assertIn("Eksperyment test@anna", text)
        third = self.person("ola")
        self.table(third)
        self.experiment(third)
        store.collect(third / "artifacts" / CFG.version)
        self.assertIn("test@anna ma te same wyniki co test", summarize(third / "artifacts" / CFG.version))
        self.person("piotr")
        store.publish(directory)
        self.assertFalse(list((self.shared / "results/piotr").rglob("*@*")))

    def test_broken_package_means_computing(self):
        root = self.person("anna")
        self.table(root)
        for path in (self.shared / "store").rglob("*.zip"):
            path.write_bytes(path.read_bytes()[:100])
        self.assertFalse(self.table(self.person("piotr"))["features"]["table"].skipped)

    def test_snapshot_is_never_overwritten(self):
        root = self.person("anna")
        laps = root / "cache/tif1/2025_demo_race.parquet"
        laps.parent.mkdir(parents=True)
        laps.write_bytes(b"pierwsze dane")
        folder = root / "datasets/v1"
        folder.mkdir(parents=True)
        for name in ("coverage.csv", "config.toml"):
            (folder / name).write_text("x", encoding="utf-8")
        races = {"2025/demo": {"laps": {"file": "cache/tif1/2025_demo_race.parquet", "sha256": experiment.file_hash(laps)}}}
        (folder / "manifest.json").write_text(json.dumps({"races": races}), encoding="utf-8")
        self.assertTrue(fetch.freeze_snapshot(root, "v1"))
        laps.write_bytes(b"inne dane")
        self.assertFalse(fetch.freeze_snapshot(root, "v1"))
        other = self.person("piotr")
        self.assertFalse(fetch.load_snapshot(other, "v2"))
        self.assertTrue(fetch.load_snapshot(other, "v1"))
        self.assertEqual((other / "cache/tif1/2025_demo_race.parquet").read_bytes(), b"pierwsze dane")

    def test_package_with_a_model_is_rejected(self):
        root = self.person("anna")
        root.mkdir()
        for name in ("table.parquet", "model.joblib"):
            (root / name).write_text("x")
        store.put("stages", "k", root, ("table.parquet", "model.joblib"))
        other = self.person("piotr")
        self.assertFalse(store.get("stages", "k", other))
        self.assertFalse(list(other.iterdir()))

    def test_cache_grows_from_both_sides(self):
        first, second = self.person("anna"), self.base / "piotr"
        for root, name in ((first, "a"), (second, "b")):
            path = root / f"cache/tif1/{name}.parquet"
            path.parent.mkdir(parents=True)
            path.write_text(name)
            store.push_cache(root, [path])
        self.assertEqual(store.pull_cache(first), 1)
        self.assertEqual((first / "cache/tif1/b.parquet").read_text(), "b")


if __name__ == "__main__":
    unittest.main()
