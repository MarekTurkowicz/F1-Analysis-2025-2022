"""Etap 06: wykresy eksperymentów i jedno podsumowanie."""
import json
from collections import Counter

import numpy as np
import pandas as pd

from .steps.eda import COLORS, GREY, INK, make_axes, save

# Propozycja z zadania #12, do zatwierdzenia przez zespół przed obejrzeniem wyników.
TOLERANCE = 0.02
# Teza, zestaw z badaną informacją, zestaw porównawczy. Nazwy z config/experiments/hypotheses.toml.
COMPARISONS = (("H2 zakręty", "h2_corners", "base"), ("H3 pogoda", "h3_weather", "base"),
               ("H4 historia tempa", "h4_history", "h4_single"))


def smallest_good(ranking: pd.DataFrame, tolerance=TOLERANCE):
    """Najmniejszy zbadany wariant, którego AP jest gorsze od najlepszego najwyżej o tolerance."""
    good = ranking[ranking["ap_mean"] >= ranking["ap_mean"].max() - tolerance]
    return good.sort_values(["mean_columns", "ap_mean"], ascending=[True, False]).iloc[0]


def plot_selection(ranking: pd.DataFrame, path):
    """Jakość a liczba kolumn. Każda metoda selekcji to jedna linia, model i reszta ustawień są stałe."""
    settings = ["feature_set", "preprocessing", "balancing", "model"]
    best = ranking.sort_values("ap_mean", ascending=False).iloc[0]
    data = ranking[(ranking[settings] == best[settings]).all(axis=1)]
    fig, ax = make_axes(f"Ile cech wystarcza ({best['model']})", "Średnia liczba kolumn po kodowaniu",
                        "Średnie AP z wyścigów")
    colors = list(COLORS.values())
    for i, (name, rows) in enumerate(data.groupby("selection")):
        rows = rows.sort_values("mean_columns")
        color = colors[i] if i < len(colors) else GREY
        ax.plot(rows["mean_columns"], rows["ap_mean"], color=color, linewidth=2, marker="osD^vPX"[i % 7], markersize=8,
                label=name)
        ax.annotate(name, (rows["mean_columns"].iloc[-1], rows["ap_mean"].iloc[-1]), xytext=(8, 0),
                    textcoords="offset points", va="center", color=INK)
    ax.axhline(best["ap_mean"] - TOLERANCE, color=GREY, linewidth=.8, linestyle="--")
    ax.margins(x=.15)
    ax.legend(frameon=False)
    save(fig, path)


def read_records(folder, ranking: pd.DataFrame) -> list[dict]:
    return [json.loads((folder / "variants" / f"{name}.json").read_text(encoding="utf-8")) for name in ranking["variant"]]


def compare_hypotheses(records: list[dict], seed=42) -> pd.DataFrame:
    """Różnica AP w tych samych wyścigach. Przedział 95% z losowania całych wyścigów (bootstrap)."""
    settings = ("model", "preprocessing", "selection", "k", "balancing")
    ap = {(r["feature_set"], *(r[name] for name in settings)): r["ap_by_race"] for r in records}
    rows = []
    for thesis, tested, reference in COMPARISONS:
        for key in sorted((key for key in ap if key[0] == tested), key=str):
            other = ap.get((reference, *key[1:]))
            if other is None:
                continue
            difference = np.array([value - other[race] for race, value in ap[key].items() if race in other])
            draws = np.random.default_rng(seed).choice(difference, (2000, len(difference))).mean(axis=1)
            low, high = np.quantile(draws, [.025, .975])
            verdict = "wsparta" if low > 0 else "niewsparta" if high < 0 else "nierozstrzygnięta"
            rows.append({"thesis": thesis, "model": key[1], "races": len(difference), "ap_gain": difference.mean(),
                         "low": low, "high": high, "better_races": (difference > 0).mean(), "verdict": verdict})
    return pd.DataFrame(rows)


def feature_stability(records: list[dict]) -> pd.DataFrame:
    """W jakiej części foldów każda metoda selekcji wybrała daną kolumnę."""
    rows = []
    for record in records:
        if record["selection"] == "none":
            continue
        counts = Counter(column for fold in record["folds"] for column in fold["columns"])
        rows += [{"selection": record["selection"], "k": record["k"], "model": record["model"], "feature": name,
                  "fold_share": count / len(record["folds"])} for name, count in counts.most_common()]
    return pd.DataFrame(rows)


def summarize(directory) -> str:
    """Zbierz wnioski z EDA i najlepsze warianty każdego eksperymentu w summary.md."""
    lines = ["# Podsumowanie", "", "Wyniki z walidacji. To nie jest test końcowy.", ""]
    findings = directory / "eda/findings.md"
    if findings.is_file():
        lines += ["## EDA", "", findings.read_text(encoding="utf-8")]
    seen = {}
    # Najpierw własne eksperymenty, potem cudze (eksperyment@osoba).
    for path in sorted((directory / "experiments").glob("*/results.csv"), key=lambda p: ("@" in p.parent.name, str(p))):
        ranking = pd.read_csv(path)
        content = ranking.drop(columns="seconds", errors="ignore").sort_values("variant").to_csv(index=False)
        if content in seen:
            lines += [f"Eksperyment {path.parent.name} ma te same wyniki co {seen[content]}.", ""]
            continue
        seen[content] = path.parent.name
        records = read_records(path.parent, ranking)
        # Wyniki sprzed dodania tych metryk pokazujemy z pustą wartością.
        for name in ("balanced_accuracy", "mcc"):
            if name not in ranking:
                ranking[name] = float("nan")
        lines += [f"## Eksperyment {path.parent.name}", "",
                  "| Wariant | Kolumny | AP | AUC | F1 | Balanced accuracy | MCC |", "|---|---:|---:|---:|---:|---:|---:|"]
        lines += [f"| {r.variant} | {r.mean_columns:.0f} | {r.ap_mean:.4f} | {r.auc:.4f} | {r.f1:.4f} | "
                  f"{r.balanced_accuracy:.4f} | {r.mcc:.4f} |" for r in ranking.head(5).itertuples()]
        if ranking["selection"].nunique() > 1:
            plot_selection(ranking, path.with_name("selection.png"))
            stability = feature_stability(records)
            stability.to_csv(path.with_name("feature_stability.csv"), index=False)
            # Wariant, w którym cecha odpadła, liczy się jako 0.
            tested = sum(record["selection"] != "none" for record in records)
            always = (stability.groupby("feature")["fold_share"].sum() / tested).sort_values(ascending=False).head(10)
            small = smallest_good(ranking)
            lines += ["", f"Najmniejszy zbadany zestaw ze spadkiem AP do {TOLERANCE}: **{small['variant']}** "
                          f"({small['mean_columns']:.0f} kolumn, AP {small['ap_mean']:.4f}).", "",
                      "Najczęściej wybierane: " + ", ".join(f"{name} ({share:.0%})" for name, share in always.items()) + "."]
        theses = compare_hypotheses(records)
        if len(theses):
            theses.to_csv(path.with_name("hypotheses.csv"), index=False)
            lines += ["", "| Teza | Model | Zysk AP | 95% | Lepiej w wyścigach | Wynik |", "|---|---|---:|---:|---:|---|"]
            lines += [f"| {r.thesis} | {r.model} | {r.ap_gain:+.4f} | {r.low:+.4f} do {r.high:+.4f} | "
                      f"{r.better_races:.0%} z {r.races} | {r.verdict} |" for r in theses.itertuples()]
        lines.append("")
    if len(lines) == 4:
        raise ValueError("Brak wyników. Najpierw uruchom EDA lub eksperyment.")
    text = "\n".join(lines)
    (directory / "summary.md").write_text(text, encoding="utf-8")
    return text
