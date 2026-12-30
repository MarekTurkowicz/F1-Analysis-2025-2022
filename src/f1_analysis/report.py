"""Etap 06: wykresy eksperymentów i jedno podsumowanie."""
import pandas as pd

from .steps.eda import COLORS, GREY, INK, make_axes, save

# Propozycja z zadania #12, do zatwierdzenia przez zespół przed obejrzeniem wyników.
TOLERANCE = 0.02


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


def summarize(directory) -> str:
    """Zbierz wnioski z EDA i najlepsze warianty każdego eksperymentu w summary.md."""
    lines = ["# Podsumowanie", "", "Wyniki z walidacji. To nie jest test końcowy.", ""]
    findings = directory / "eda/findings.md"
    if findings.is_file():
        lines += ["## EDA", "", findings.read_text(encoding="utf-8")]
    for path in sorted((directory / "experiments").glob("*/results.csv")):
        ranking = pd.read_csv(path)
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
            small = smallest_good(ranking)
            lines += ["", f"Najmniejszy zbadany zestaw ze spadkiem AP do {TOLERANCE}: **{small['variant']}** "
                          f"({small['mean_columns']:.0f} kolumn, AP {small['ap_mean']:.4f})."]
        lines.append("")
    if len(lines) == 4:
        raise ValueError("Brak wyników. Najpierw uruchom EDA lub eksperyment.")
    text = "\n".join(lines)
    (directory / "summary.md").write_text(text, encoding="utf-8")
    return text
