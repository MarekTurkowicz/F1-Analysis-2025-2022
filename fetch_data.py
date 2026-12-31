"""Pobierz wszystkie wyścigi do cache i przygotuj konfigurację dużego zbioru."""
import argparse
import json
import os
import sys
import warnings
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT / "src"))

from f1_analysis import store
from f1_analysis.data import fetch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=os.environ.get("F1_ROOT") or PROJECT / "F1-Research")
    parser.add_argument("--years", default="2019-2025", help="Zakres 2019-2025 albo lista 2024,2025")
    parser.add_argument("--telemetry", action="store_true", help="Pobierz też telemetrię (znacznie dłużej)")
    parser.add_argument("--retry-incomplete", action="store_true", help="Ponów wyścigi z niepełną telemetrią")
    parser.add_argument("--version", default="full-v1", help="Nazwa zbioru i katalogu wyników")
    parser.add_argument("--allow-missing", action="store_true",
                        help="Zamroź zbiór mimo wyścigów, których nie udało się pobrać")
    args = parser.parse_args()
    # Ostrzeżenie biblioteki sieciowej przy każdym pliku zasłaniało postęp.
    warnings.filterwarnings("ignore", message="Changing TLS settings")
    try:
        root = args.root.expanduser().resolve()
        if fetch.load_snapshot(root, args.version):
            manifest = json.loads((root / "datasets" / args.version / "manifest.json").read_text(encoding="utf-8"))
            years = sorted({key.split("/")[0] for key in manifest["races"]})
            telemetry = sum("telemetry" in files for files in manifest["races"].values())
            print(f"Zbiór {args.version} jest gotowy: {len(manifest['races'])} wyścigów, lata {years[0]}–{years[-1]}, "
                  f"z telemetrią {telemetry}. Inny zakres to nowa nazwa wersji.")
            return
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Błąd: {exc}\n")
    try:
        import tif1
        from tif1.config import get_config
    except ModuleNotFoundError:
        parser.exit(1, "Brak biblioteki. Uruchom python -m pip install -r requirements.txt\n")
    try:
        # Biblioteka trzymała surową telemetrię w pamięci, około 0,7 GB na wyścig. Wyniki zapisujemy sami.
        get_config().set("enable_cache", False)
        if copied := store.pull_cache(root):
            print(f"Pliki ze wspólnego folderu: {copied}", flush=True)
        races = fetch.list_races(tif1, fetch.parse_years(args.years))
        print(f"Wyścigi w kalendarzu: {len(races)}", flush=True)
        failed = fetch.fetch_all(tif1, root, races, telemetry=args.telemetry, retry=args.retry_incomplete)
        report = fetch.build_report(root, races, failed, args.version, str(tif1.__version__))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Błąd: {exc}\n")
    folder = root / "datasets" / args.version
    print(f"\nWyścigi {len(report)} | okrążenia {report.n_laps.sum()} | wymiany {report.changes.sum()} | "
          f"wiersze ML {report.ml_rows.sum()} | z telemetrią {int(report.telemetry_ok.sum())}")
    by_year = report.groupby("year")[["n_laps", "changes", "ml_rows", "positives"]].sum()
    print(by_year.assign(races=report.groupby("year").size(), telemetry=report.groupby("year").telemetry_ok.sum()))
    gaps = report[(report.missing_compound_pct > 5) | (report.missing_age_pct > 5)
                  | (report.telemetry_ok & (report.telemetry_pct < 95))]
    if len(gaps):
        print("Wyścigi z brakami:")
        print(gaps[["race", "n_laps", "telemetry_pct", "missing_compound_pct", "missing_age_pct"]].to_string(index=False))
    if failed:
        print("Nie udało się:", *(f"  {key}: {why}" for key, why in failed.items()), sep="\n")
    print("Raport, manifest i konfiguracja:", folder)
    if store.shared() is None:
        return
    if failed and not args.allow_missing:
        parser.exit(1, "Zbiór nie jest zamrożony, bo brakuje wyścigów. Uruchom ponownie albo dodaj --allow-missing.\n")
    try:
        if not fetch.freeze_snapshot(root, args.version):
            fetch.load_snapshot(root, args.version)  # ktoś zamroził tę wersję w międzyczasie
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Błąd: {exc}\n")
    print(f"Zbiór {args.version} zamrożony we wspólnym folderze")


if __name__ == "__main__":
    main()
