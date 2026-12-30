"""Etapy zbiorcze CV, raportu i zapisu modelu demonstracyjnego."""
import json
import platform
from pathlib import Path

import joblib
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from . import development, ml
from .development import FEATURES, TARGET, load_development
from .runner import Context, Stage, file_hash, run_collection


def _data(ctx):
    directory = ctx.inputs["dataset"].parent.parent
    x, y, groups, keys, cv = load_development(directory)
    return x.to_pandas(), y.to_numpy(), groups, keys, cv


def cross_validate(ctx: Context) -> int:
    k = ctx.options.get("k", 3)
    if ctx.options.keys() - {"k"} or type(k) is not int or k < 1:
        raise ValueError("Opcja cv.k musi być dodatnią liczbą całkowitą")
    x, y, groups, keys, folds = _data(ctx)
    predictions = keys.append_column(TARGET, pa.array(y))
    details = {}
    for name in (*ml.VARIANTS, ml.DIAGNOSTIC):
        scores, fold_ids, details[name] = ml.score_folds(
            x, y, groups, folds, name, seed=ctx.seed, k=k,
        )
        predictions = predictions.append_column(name, pa.array(scores))
    predictions = predictions.append_column("fold", pa.array(fold_ids))
    metadata = {
        "version": ctx.version, "label_version": development.LABEL_VERSION,
        "purpose": "development", "seed": ctx.seed, "k": k,
        "dataset_sha256": file_hash(ctx.inputs["dataset"]),
        "splits_sha256": file_hash(ctx.inputs["splits"]),
        "features": FEATURES, "keys": keys.column_names, "target": TARGET,
        "python": platform.python_version(),
        "packages": ml.versions(), "folds": details,
    }
    pq.write_table(predictions.replace_schema_metadata({"cv": json.dumps(metadata)}), ctx.output)
    return len(predictions)


def evaluate(ctx: Context) -> int:
    predictions = pq.ParquetFile(ctx.inputs["cv"]).read()
    report = json.loads(predictions.schema.metadata[b"cv"])
    folds = report.pop("folds")
    y = predictions[TARGET].to_numpy()
    ids = predictions["fold"].to_numpy()
    variants = {name: ml.summarize(y, predictions[name].to_numpy(), folds[name], ids)
                for name in folds}
    report.update(
        variants=variants, rows=len(y), positives=int(y.sum()),
        diagnostic=ml.DIAGNOSTIC,
        selected=max(ml.VARIANTS, key=lambda n: variants[n]["mean_ap"]),
    )
    ctx.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return len(variants)


def fit_demo(ctx: Context) -> int:
    report = json.loads(ctx.inputs["metrics"].read_text(encoding="utf-8"))
    if (report["purpose"] != "development" or report["version"] != ctx.version
            or report["dataset_sha256"] != file_hash(ctx.inputs["dataset"])
            or report["splits_sha256"] != file_hash(ctx.inputs["splits"])):
        raise ValueError("Raport i dane treningowe pochodzą z różnych przebiegów")
    x, y, _, _, _ = _data(ctx)
    selected = report["selected"]
    model = ml.build_model(selected, seed=ctx.seed, k=report["k"]).fit(x, y)
    bundle = {
        "pipeline": model, "variant": selected, "features": list(FEATURES),
        "columns": model[:-1].get_feature_names_out().tolist(),
        "threshold": report["variants"][selected]["threshold"],
        "target": TARGET, "version": ctx.version, "purpose": "development",
        "label_version": report["label_version"], "packages": report["packages"],
        "python": report["python"], "seed": ctx.seed,
        "dataset_sha256": report["dataset_sha256"], "splits_sha256": report["splits_sha256"],
    }
    joblib.dump(bundle, ctx.output, compress=3)
    # Odczytujemy wyłącznie właśnie zapisany przez nas plik tymczasowy.
    restored = joblib.load(ctx.output)
    if not np.allclose(model.predict_proba(x), restored["pipeline"].predict_proba(x)):
        raise ValueError("Predykcje zmieniły się po odczycie modelu")
    return len(y)


def train(cfg, root, inputs, force=False):
    shared = {"helpers": (Path(ml.__file__), Path(development.__file__)), "packages": ml.PACKAGES}
    validation = Stage("cv", cross_validate, "predictions.parquet", needs=("dataset", "splits"), **shared)
    metrics = Stage("metrics", evaluate, "metrics.json", needs=("cv",), **shared)
    fit = Stage("train", fit_demo, "model.joblib", needs=("dataset", "splits", "metrics"), **shared)
    scores = run_collection(cfg, root, validation, inputs, force=force)
    report = run_collection(cfg, root, metrics, {"cv": scores}, force=force)
    model = run_collection(cfg, root, fit, {**inputs, "metrics": report}, force=force)
    return {"cv": scores, "metrics": report, "train": model}
