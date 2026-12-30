"""Kontrole walidacji, selekcji i ponownego użycia zapisanego modelu."""
import json
import tempfile
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from run_pipeline import Config, PROJECT, pipeline

if find_spec("sklearn") is None:
    raise unittest.SkipTest("Testy ML wymagają requirements-ml.txt")

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sklearn.metrics import average_precision_score, f1_score

from f1_analysis import ml
from f1_analysis.development import TARGET, load_development
from f1_analysis.prediction import load_model, predict


class MLTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = Config.load(PROJECT / "config/synthetic.toml")
        self.directory = self.root / "artifacts" / self.cfg.version

    def train(self, cfg=None):
        return pipeline(cfg or self.cfg, self.root, targets=["train"])

    def test_threshold_maximum_and_tie(self):
        y = np.array([1, 0, 0, 1])
        scores = np.array([0.9, 0.6, 0.4, 0.1])
        self.assertAlmostEqual(ml.best_threshold(y, scores), 0.9)
        for scores in [np.array([0.1, 0.9, 0.3, 0.3]), np.full(4, 0.25)]:
            threshold = ml.best_threshold(y, scores)
            self.assertEqual((f1_score(y, scores >= threshold), threshold),
                             max((f1_score(y, scores >= t), t) for t in scores))

    def test_training_only_statistics_and_unseen_category(self):
        self.train()
        X, y, groups, _, cv = load_development(self.directory)
        train, valid = cv[0]
        frame = X.to_pandas()
        frame.loc[valid, "Compound"] = "HARD"
        frame.loc[valid, "LapTime"] = 1000.0
        frame.loc[valid, "CornerMinSpeed_mean"] = 205.0
        model = ml.build_model("logistic_kbest", seed=9, k=3)
        model.fit(frame.iloc[train], y.to_numpy()[train])
        preprocessing = model.named_steps["preprocess"]
        self.assertNotIn("Compound_HARD", preprocessing.get_feature_names_out())
        numerical = preprocessing.named_transformers_["numeric"]
        self.assertLess(numerical["scale"].mean_.max(), 100)
        self.assertTrue(np.isfinite(model.predict_proba(frame.iloc[valid])).all())
        self.assertEqual(len(model[:-1].get_feature_names_out()), 3)
        with self.assertRaisesRegex(ValueError, "Nieszczelny"):
            ml.score_folds(frame, y.to_numpy(), groups, [(train + valid, valid)],
                           "logistic", seed=9, k=3)

    def test_saved_validation_scores_and_ranking(self):
        outputs = self.train()["ml"]
        report = json.loads(outputs["metrics"].path.read_text())
        data = pq.read_table(outputs["cv"].path).to_pandas()
        self.assertFalse(data.duplicated(report["keys"]).any())
        self.assertEqual(len(data), 9)
        self.assertEqual(data.groupby("RaceId").fold.nunique().max(), 1)
        self.assertEqual(report["diagnostic"], ml.DIAGNOSTIC)
        self.assertEqual(report["selected"], max(ml.VARIANTS, key=lambda n: report["variants"][n]["mean_ap"]))
        for name, result in report["variants"].items():
            values = []
            for fold, valid in data.groupby("fold"):
                train = data[data.fold != fold]
                if name == "dummy":
                    np.testing.assert_allclose(valid[name], train[TARGET].mean())
                values.append(average_precision_score(valid[TARGET], valid[name]))
                self.assertEqual(result["folds"][fold]["alarms"], int((valid[name] >= result["threshold"]).sum()))
            self.assertAlmostEqual(result["mean_ap"], np.mean(values))
            self.assertAlmostEqual(result["f1"], f1_score(data[TARGET], data[name] >= result["threshold"]))

    def test_saved_model_and_schema(self):
        self.train()
        bundle = load_model(self.directory)
        X = load_development(self.directory)[0].to_pandas()
        out = predict(bundle, X[X.columns[::-1]])
        np.testing.assert_allclose(out.score, bundle["pipeline"].predict_proba(X)[:, 1])
        self.assertEqual(out.alarm.tolist(), (out.score >= bundle["threshold"]).tolist())
        for invalid in [X.assign(ChangeNext3=1), X.drop(columns="TyreLife"),
                        X.assign(Compound="UNKNOWN"), X.assign(LapTime=np.inf), X.assign(LapNumber=1)]:
            with self.assertRaises(ValueError):
                predict(bundle, invalid)

    def test_resume_recompute_and_damaged_joblib(self):
        self.train()
        self.assertTrue(all(r.skipped for r in self.train()["ml"].values()))
        options = dict(self.cfg.stages, cv={"k": 2})
        cfg = replace(self.cfg, stages=options)
        results = self.train(cfg)
        self.assertTrue(all(r.skipped for r in results["development"].values()))
        self.assertFalse(any(r.skipped for r in results["ml"].values()))
        results["ml"]["train"].path.write_bytes(b"uszkodzony model")
        with patch("joblib.load") as loader, self.assertRaisesRegex(ValueError, "uszkodzony"):
            load_model(self.directory)
        loader.assert_not_called()
        fixed = self.train(cfg)["ml"]
        self.assertFalse(fixed["train"].skipped)
        self.assertTrue(fixed["cv"].skipped)
        self.assertEqual(load_model(self.directory)["seed"], self.cfg.seed)

    def test_forbid_partial_data_and_invalid_k(self):
        with self.assertRaises(ValueError):
            pipeline(self.cfg, self.root, targets=["train"], batches=["2025/demo"])
        with self.assertRaisesRegex(ValueError, "cv.k"):
            self.train(replace(self.cfg, stages={"cv": {"k": 0}}))
        self.assertFalse((self.directory / "train/model.joblib").exists())
