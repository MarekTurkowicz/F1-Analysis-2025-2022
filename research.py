"""Badania na gotowej tabeli: lista elementów, EDA i eksperymenty."""
import argparse
import os
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT / "src"))

from f1_analysis import registry
from f1_analysis.config import check_name


def list_modules():
    for kind in registry.KINDS:
        print(f"\n{kind}/")
        for name, item in registry.load(kind).items():
            print(f"  {name:20} {item.description}")


def eda(directory, chosen):
    from f1_analysis.data.table import load_table

    path = directory / "table/table.parquet"
    if not path.is_file():
        raise ValueError(f"Brak {path}. Najpierw uruchom run_pipeline.py --stage table")
    analyses = registry.load("eda")
    if unknown := set(chosen) - set(analyses):
        raise ValueError(f"Nieznane analizy: {sorted(unknown)}. Dostępne: {', '.join(analyses)}")
    table, meta = load_table(path)
    folder = directory / "eda"
    folder.mkdir(exist_ok=True)
    findings = []
    for name in chosen or analyses:
        findings.append(f"- **{name}**: {analyses[name].function(table, meta, folder)}")
        print(findings[-1], flush=True)
    if not chosen:
        (folder / "findings.md").write_text("\n".join(findings) + "\n", encoding="utf-8")
    print("Wykresy i tabele:", folder)


def summary(directory):
    """Zbierz wnioski z EDA i najlepsze warianty każdego eksperymentu w jednym pliku."""
    import pandas as pd

    lines = ["# Podsumowanie", "", "Wyniki z walidacji. To nie jest test końcowy.", ""]
    findings = directory / "eda/findings.md"
    if findings.is_file():
        lines += ["## EDA", "", findings.read_text(encoding="utf-8")]
    for path in sorted((directory / "experiments").glob("*/results.csv")):
        best = pd.read_csv(path).head(5)
        lines += [f"## Eksperyment {path.parent.name}", "", "| Wariant | Kolumny | AP | AUC | F1 |", "|---|---:|---:|---:|---:|"]
        lines += [f"| {r.variant} | {r.mean_columns:.0f} | {r.ap_mean:.4f} | {r.auc:.4f} | {r.f1:.4f} |"
                  for r in best.itertuples()]
        lines.append("")
    if len(lines) == 4:
        raise ValueError("Brak wyników. Najpierw uruchom EDA lub eksperyment.")
    (directory / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["list", "eda", "experiment", "summary"])
    parser.add_argument("items", nargs="*", help="Nazwy analiz albo pliki TOML eksperymentów")
    parser.add_argument("--root", type=Path, default=os.environ.get("F1_ROOT") or PROJECT / "F1-Research")
    parser.add_argument("--version", default="full-v1")
    parser.add_argument("--force", action="store_true", help="Policz ponownie gotowe warianty")
    args = parser.parse_args()
    try:
        check_name(args.version)
        directory = args.root.expanduser().resolve() / "artifacts" / args.version
        if args.command == "list":
            list_modules()
        elif args.command == "eda":
            eda(directory, args.items)
        elif args.command == "summary":
            summary(directory)
        else:
            from f1_analysis.experiment import Plan, run_experiment

            if not args.items:
                raise ValueError("Podaj plik eksperymentu, np. config/experiments/quick.toml")
            # Najpierw sprawdzamy wszystkie pliki, żeby literówka nie wyszła po godzinie liczenia.
            for plan in [Plan.load(Path(path)) for path in args.items]:
                ranking = run_experiment(plan, directory, args.force)
                print(ranking[["variant", "mean_columns", "ap_mean", "auc", "f1"]].head(10).to_string(index=False))
    except ModuleNotFoundError as exc:
        parser.exit(1, f"{exc}. Uruchom python -m pip install -r requirements.txt\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Błąd: {exc}\n")


if __name__ == "__main__":
    main()
