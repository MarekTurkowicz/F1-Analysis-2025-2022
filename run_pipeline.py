"""Uruchamianie tych samych etapów z terminala i z notebooka."""
import argparse
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT / "src"))

from f1_analysis.config import Config
from f1_analysis.runner import Stage, run
from f1_analysis.stages.laps import prepare
from f1_analysis.stages.summary import summarize

STAGES = (
    Stage("laps", prepare, "laps.parquet"),
    Stage("summary", summarize, "summary.json", needs=("laps",)),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=PROJECT / "config/demo.toml")
    parser.add_argument("--root", type=Path, default=os.environ.get("F1_ROOT") or PROJECT / "F1-Research")
    parser.add_argument("--stage", action="append", choices=[s.name for s in STAGES],
                        help="Etap docelowy z zależnościami. Opcję można powtarzać.")
    parser.add_argument("--batch", action="append", default=[], help="Partia ROK/wyścig, np. 2025/qatar")
    parser.add_argument("--force", action="store_true", help="Przelicz cały wybrany plan od początku")
    args = parser.parse_args()
    try:
        cfg = Config.load(args.config)
        results = run(cfg, args.root.expanduser().resolve(), STAGES,
                      targets=args.stage, batches=args.batch, force=args.force)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Błąd: {exc}\n")
    for batch, stages in results.items():
        for name, result in stages.items():
            status = "pominięto" if result.skipped else "wykonano"
            print(f"{batch} | {name} | {status} | {result.rows} wierszy | {result.path}")


if __name__ == "__main__":
    main()
