"""Uruchamianie tych samych etapów z terminala i z notebooka."""
import argparse
import json
import os
import sys
from dataclasses import asdict, replace
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT / "src"))

from f1_analysis import config, runner, store
from f1_analysis.config import Config
from f1_analysis.development import assemble
from f1_analysis.runner import Stage, run
from f1_analysis.stages import labels as labels_module, laps as laps_module
from f1_analysis.stages.labels import label_batch, telemetry_inputs
from f1_analysis.stages.laps import prepare
from f1_analysis.stages.summary import summarize

STAGES = (
    Stage("laps", prepare, "laps.parquet"),
    Stage("summary", summarize, "summary.json", needs=("laps",)),
)
LABELS = Stage("labels", label_batch, "labels.parquet", needs=("laps",),
               extra_inputs=telemetry_inputs)


def bundle_key(cfg) -> str:
    """Odcisk paczki okrążeń i etykiet. Poprawność każdego pliku i tak sprawdza runner."""
    code = [runner.code_hash(Path(module.__file__)) for module in (runner, config, laps_module, labels_module)]
    return runner.fingerprint({"config": asdict(cfg), "code": code, "python": runner.python_version(),
                               "pyarrow": runner.pyarrow.__version__})


def pipeline(cfg, root, *, targets=(), batches=(), force=False):
    targets = list(targets or ("summary",))
    training = "train" in targets
    table = "table" in targets
    combined = training or "dataset" in targets
    if combined or table:
        if batches or len(cfg.batches) < 2:
            raise ValueError("Etapy dataset, table i train wymagają całej konfiguracji z co najmniej dwiema partiami. "
                             "Użyj --config config/synthetic.toml lub config/pilot.toml bez --batch.")
        targets = [name for name in targets if name not in ("dataset", "table", "train")] + ["labels"]
    if table:
        try:
            from f1_analysis.data.table import build_table
        except ModuleNotFoundError as exc:
            raise ValueError(f"{exc}. Uruchom python -m pip install -r requirements.txt") from exc
    if training:
        try:
            from f1_analysis.training import train
        except ModuleNotFoundError as exc:
            raise ValueError(f"{exc}. Uruchom python -m pip install -r requirements.txt") from exc
    local = replace(cfg, stages={key: opts for key, opts in cfg.stages.items() if key not in ("cv", "dataset")})
    share = table and not force and store.shared() is not None
    directory = root / "artifacts" / cfg.version
    if share and not (directory / "labels").is_dir():
        store.get("laps", bundle_key(local), directory)
    results = run(local, root, (*STAGES, LABELS), targets=targets, batches=batches, force=force)
    if share:
        files = [path.relative_to(directory).as_posix() for stages in results.values() for name in ("laps", "labels")
                 for path in (stages[name].path, stages[name].path.with_name("manifest.json"))]
        store.put("laps", bundle_key(local), directory, files)
    labels = dict(results)
    if combined:
        results["development"] = assemble(cfg, root, results, force)
    if table:
        results["features"] = build_table(cfg, root, labels, force)
    if training:
        results["ml"] = train(cfg, root, results["development"], force)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=PROJECT / "config/demo.toml")
    parser.add_argument("--root", type=Path, default=os.environ.get("F1_ROOT") or PROJECT / "F1-Research")
    parser.add_argument("--stage", action="append", choices=[s.name for s in STAGES] + ["labels", "dataset", "table", "train"],
                        help="Etap docelowy z zależnościami. Opcję można powtarzać.")
    parser.add_argument("--batch", action="append", default=[], help="Partia ROK/wyścig, np. 2025/qatar")
    parser.add_argument("--force", action="store_true", help="Przelicz cały wybrany plan od początku")
    args = parser.parse_args()
    try:
        cfg = Config.load(args.config)
        results = pipeline(cfg, args.root.expanduser().resolve(),
                           targets=args.stage, batches=args.batch, force=args.force)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Błąd: {exc}\n")
    for batch, stages in results.items():
        for name, result in stages.items():
            status = "pominięto" if result.skipped else "wykonano"
            print(f"{batch} | {name} | {status} | {result.rows} wierszy | {result.path}")
    if "ml" in results:
        report = json.loads(results["ml"]["metrics"].path.read_text(encoding="utf-8"))
        print("Walidacja rozwojowa • AP uśrednione po wyścigach, F1 po doborze progu")
        for name, row in report["variants"].items():
            label = name + (" (diagnostyka)" if name == report["diagnostic"] else "")
            print(f"{label} | AP {row['mean_ap']:.4f} | F1 {row['f1']:.4f} | próg {row['threshold']:.4f}")
        print("Model demonstracyjny:", report["selected"])


if __name__ == "__main__":
    main()
