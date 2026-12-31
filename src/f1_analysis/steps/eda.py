"""Analizy o oponach. Używają tylko wyścigów rozwojowych, bez testowych."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from .. import registry

DRY_COMPOUNDS = ("SOFT", "MEDIUM", "HARD")
COLORS = {"SOFT": "#eb6834", "MEDIUM": "#2a78d6", "HARD": "#1baf7a"}  # rozróżnialne przy daltonizmie
INK, GREY = "#191919", "#666666"


def make_axes(title, x, y, size=(8, 4.5)):
    fig, ax = plt.subplots(figsize=size, layout="constrained")
    ax.set_title(title, loc="left", color=INK)
    ax.set_xlabel(x, color=GREY)
    ax.set_ylabel(y, color=GREY)
    ax.tick_params(colors=GREY, length=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#d0d0d0")
    ax.grid(axis="y", color="#ececec", linewidth=.8)
    ax.set_axisbelow(True)
    return fig, ax


def save(fig, path):
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _slopes(race):
    """Czas ~ wiek opon (osobno dla mieszanek) + mieszanka + numer okrążenia + stała kierowcy.

    W jednym stincie wiek i numer okrążenia rosną razem. Rozdziela je dopiero kilka stintów kierowcy,
    dlatego wszystkie mieszanki liczymy w jednym równaniu.
    """
    counts = race["Compound"].value_counts()
    compounds = [m for m in DRY_COMPOUNDS if counts.get(m, 0) >= 100]
    data = race[race["Compound"].isin(compounds)]
    if not compounds:
        return {}
    X = pd.DataFrame({f"age_{m}": data["TyreLife"].where(data["Compound"] == m, 0.0) for m in compounds})
    for m in compounds[1:]:
        X[m] = (data["Compound"] == m).astype(float)
    X["LapNumber"] = data["LapNumber"]
    X = (X - X.groupby(data["DriverId"]).transform("mean")).to_numpy()
    y = (data["LapTime"] - data["LapTime"].groupby(data["DriverId"]).transform("mean")).to_numpy()
    if np.linalg.matrix_rank(X) < X.shape[1]:
        return {}
    coefficients = np.linalg.lstsq(X, y, rcond=None)[0]
    return {m: (int(counts[m]), float(coefficients[i])) for i, m in enumerate(compounds)}


@registry.eda("tyre_age", "H1: wiek opon a tempo, osobno dla mieszanek")
def tyre_age(table, meta, folder):
    data = table[table["Eligible"] & table["Compound"].isin(DRY_COMPOUNDS)]
    data = data.dropna(subset=["LapTime", "TyreLife", "LapNumber"])
    # Okrążenia wolniejsze o ponad 7% od mediany wyścigu to błędy i ruch, nie zużycie.
    data = data[data["LapTime"] < 1.07 * data.groupby("RaceId")["LapTime"].transform("median")]
    rows = []
    for name, race in data.groupby("RaceId"):
        for compound, (count, slope) in _slopes(race).items():
            rows.append({"RaceId": name, "Compound": compound, "n_laps": count, "s_per_lap": slope})
    slopes = pd.DataFrame(rows, columns=["RaceId", "Compound", "n_laps", "s_per_lap"])
    slopes.to_csv(folder / "degradation_by_race.csv", index=False)

    curve = data.groupby(["Compound", "TyreLife"])["PaceLoss"].agg(["median", "count"]).reset_index()
    curve.to_csv(folder / "pace_loss_by_age.csv", index=False)
    fig, ax = make_axes("Strata tempa a wiek opon (bez korekty na paliwo)", "Wiek opon [okrążenia]",
                   "Mediana straty do początku stintu [s]")
    for compound in DRY_COMPOUNDS:
        line = curve[(curve["Compound"] == compound) & (curve["count"] >= 200)]
        if len(line):
            ax.plot(line["TyreLife"], line["median"], color=COLORS[compound], linewidth=2, label=compound)
            ax.annotate(compound, (line["TyreLife"].iloc[-1], line["median"].iloc[-1]),
                        xytext=(5, 0), textcoords="offset points", va="center", color="#191919")
    ax.axhline(0, color="#999999", linewidth=.8)
    if ax.lines[:-1]:
        ax.legend(frameon=False)
    save(fig, folder / "pace_loss_by_age.png")
    if slopes.empty:
        return "Za mało danych na nachylenia"
    n = slopes["s_per_lap"]
    return f"H1: mediana {n.median():+.3f} s na okrążenie wieku opon, dodatnia w {(n > 0).mean():.0%} z {len(n)} przypadków"


@registry.eda("tyre_change", "H5: zysk tempa po wymianie opon")
def tyre_change(table, meta, folder):
    window, minimum = 5, 3
    rows = []
    for (race, driver), laps in table.groupby(["RaceId", "DriverId"], sort=False):
        laps = laps.set_index("Lap")
        clean = laps["LapTime"].where(laps["Eligible"])
        for lap in laps.index[laps["ChangeEvent"] == 1]:
            # lap to wjazd do boksu, lap + 1 to wyjazd. Oba pomijamy.
            before = clean.reindex(range(lap - window, lap)).dropna()
            after = clean.reindex(range(lap + 2, lap + 2 + window)).dropna()
            if len(before) < minimum or len(after) < minimum or lap + 1 not in laps.index:
                continue
            rows.append({
                "RaceId": race, "DriverId": driver, "Lap": lap,
                "from": laps.at[lap, "Compound"], "to": laps.at[lap + 1, "Compound"],
                "tyre_age": laps.at[lap, "TyreLife"], "TrackTemp": laps.at[lap, "TrackTemp"],
                "RaceProgress": laps.at[lap, "RaceProgress"], "PaceGain": before.mean() - after.mean(),
            })
    gains = pd.DataFrame(rows, columns=["RaceId", "DriverId", "Lap", "from", "to", "tyre_age", "TrackTemp",
                                          "RaceProgress", "PaceGain"])
    gains.to_csv(folder / "pace_gain.csv", index=False)
    dry = gains[gains["from"].isin(DRY_COMPOUNDS) & gains["to"].isin(DRY_COMPOUNDS)]
    if dry.empty:
        return "Brak wymian z kompletem okrążeń przed i po"
    dry.groupby(["from", "to"])["PaceGain"].agg(["median", "count"]).to_csv(folder / "pace_gain_by_compound.csv")
    fig, ax = make_axes("Zysk tempa po wymianie opon", "Średnia przed − średnia po [s]. Powyżej 0 = szybciej po wymianie",
                   "Liczba wymian")
    ax.hist(dry["PaceGain"].clip(-5, 5), bins=40, color="#2a78d6", edgecolor="white", linewidth=1)
    ax.axvline(dry["PaceGain"].median(), color="#191919", linewidth=1.5)
    ax.annotate(f"mediana {dry['PaceGain'].median():+.2f} s", (dry["PaceGain"].median(), ax.get_ylim()[1]),
                xytext=(6, -12), textcoords="offset points", color="#191919")
    save(fig, folder / "pace_gain.png")
    return (f"H5: mediana zysku {dry['PaceGain'].median():+.2f} s, szybciej po {(dry['PaceGain'] > 0).mean():.0%} "
            f"z {len(dry)} wymian na suchych oponach. Zysk obejmuje też ubytek paliwa i ruch na torze")


@registry.eda("stint_length", "Długość stintów zakończonych wymianą, według mieszanki")
def stint_length(table, meta, folder):
    stint_ends = table[(table["ChangeEvent"] == 1) & table["Compound"].isin(DRY_COMPOUNDS)
                   & table["LapsSinceChange"].notna()]
    stint_ends.groupby(["Track", "Compound"])["LapsSinceChange"].describe().to_csv(folder / "stints_by_track.csv")
    stint_ends.groupby("Compound")["LapsSinceChange"].describe().to_csv(folder / "stints_by_compound.csv")
    series_list = [(m, stint_ends.loc[stint_ends["Compound"] == m, "LapsSinceChange"]) for m in DRY_COMPOUNDS]
    series_list = [(m, s) for m, s in series_list if len(s)]
    if not series_list:
        return "Brak zakończonych stintów"
    fig, ax = make_axes("Długość stintu zakończonego wymianą", "", "Okrążenia", (6, 4.5))
    box = ax.boxplot([s for _, s in series_list], patch_artist=True, widths=.5, showfliers=False,
                         medianprops={"color": "#191919", "linewidth": 2})
    ax.set_xticks(range(1, len(series_list) + 1), [f"{m}\nn={len(s)}" for m, s in series_list])
    for patch, (compound, _) in zip(box["boxes"], series_list):
        patch.set(facecolor=COLORS[compound], edgecolor="none")
    save(fig, folder / "stints_by_compound.png")
    return "Mediana stintu: " + ", ".join(f"{m} {s.median():.0f}" for m, s in series_list) + " okr."


@registry.eda("feature_vs_class", "Rozkład klas i siła pojedynczych cech")
def feature_vs_class(table, meta, folder):
    classes = {}
    for horizon in (1, 3, 5):
        target = table.loc[table["Eligible"], f"Target{horizon}"]
        classes[horizon] = {"negatives": int((target == 0).sum()), "positives": int((target == 1).sum()),
                           "unknown": int(target.isna().sum())}
    pd.DataFrame(classes).T.rename_axis("horizon").to_csv(folder / "class_balance.csv")
    data = table[table["Eligible"] & table["Target3"].notna()]
    rows = []
    for group, columns in meta["groups"].items():
        for name in columns:
            if name in meta["categorical"]:
                continue
            known = data[data[name].notna()]
            y = known["Target3"].astype(int)
            if y.nunique() < 2:
                continue
            rows.append({"group": group, "feature": name, "coverage": len(known) / len(data),
                            "auc": roc_auc_score(y, known[name]),
                            "median_0": known.loc[y == 0, name].median(),
                            "median_1": known.loc[y == 1, name].median()})
    if not rows:
        return "Za mało danych"
    result = pd.DataFrame(rows)
    result["strength"] = (result["auc"] - .5).abs()
    result = result.sort_values("strength", ascending=False, ignore_index=True)
    result.to_csv(folder / "feature_vs_class.csv", index=False)
    top = result.head(15).iloc[::-1]
    fig, ax = make_axes("Pojedyncze cechy a wymiana w ciągu 3 okrążeń",
                   "AUC − 0,5 (0 = brak związku, minus = niska wartość przed wymianą)", "", (8, 6))
    ax.grid(axis="y", visible=False)
    ax.barh(top["feature"], top["auc"] - .5, color="#2a78d6", height=.6)
    ax.axvline(0, color="#999999", linewidth=.8)
    save(fig, folder / "feature_vs_class.png")
    return "Najsilniejsze pojedyncze cechy: " + ", ".join(result["feature"].head(5))


def numeric_features(meta):
    return [name for columns in meta["groups"].values() for name in columns if name not in meta["categorical"]]


@registry.eda("data_quality", "Braki, rozkłady i wartości odstające")
def data_quality(table, meta, folder):
    data = table[table["Eligible"]]
    if data.empty:
        return "Brak czystych okrążeń"
    names = [name for columns in meta["groups"].values() for name in columns]
    missing = data[names].isna()
    missing.groupby(data["RaceId"]).mean().to_csv(folder / "missing_by_race.csv")
    numbers = data[numeric_features(meta)]
    low, high = numbers.quantile(.25), numbers.quantile(.75)
    margin = 1.5 * (high - low)
    stats = numbers.describe().T
    # Odsetek liczony tylko ze znanych wartości.
    stats["outliers"] = ((numbers < low - margin) | (numbers > high + margin)).sum() / numbers.notna().sum()
    stats["missing"] = missing.mean()
    stats.rename_axis("feature").to_csv(folder / "feature_statistics.csv")

    share = missing.mean().sort_values(ascending=False)
    top = share[share > 0].head(20).iloc[::-1]
    if len(top):
        fig, ax = make_axes("Cechy z największą liczbą braków", "Braki na czystych okrążeniach [%]", "", (8, 6))
        ax.grid(axis="y", visible=False)
        ax.barh(top.index, 100 * top, color="#2a78d6", height=.6)
        ax.set_xlim(0, 100)
        save(fig, folder / "missing_values.png")
    return (f"{len(data)} czystych okrążeń, {len(names)} cech. Bez żadnych danych: {(share == 1).sum()}, "
            f"z brakami powyżej 20%: {((share > .2) & (share < 1)).sum()}")


@registry.eda("correlations", "Pearson i Spearman między cechami, bez różnic między wyścigami")
def correlations(table, meta, folder):
    data = table[table["Eligible"]]
    names = numeric_features(meta)
    # Bez odjęcia mediany wyścigu korelacje opisywałyby głównie różnice między torami.
    centered = data[names] - data.groupby("RaceId")[names].transform("median")
    centered = centered.loc[:, centered.nunique() > 1]
    names = list(centered)
    if len(names) < 2:
        return "Za mało zmiennych cech"
    pearson, spearman = centered.corr("pearson"), centered.corr("spearman")
    rows = [{"feature_1": a, "feature_2": b, "pearson": pearson.at[a, b], "spearman": spearman.at[a, b]}
            for i, a in enumerate(names) for b in names[i + 1:]]
    pairs = pd.DataFrame(rows).dropna(subset=["spearman"])
    pairs = pairs.sort_values("spearman", key=abs, ascending=False, ignore_index=True)
    pairs.to_csv(folder / "correlations.csv", index=False)

    size = max(6, .27 * len(names))
    fig, ax = plt.subplots(figsize=(size + 1.5, size), layout="constrained")
    image = ax.imshow(spearman, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_title("Korelacja Spearmana po odjęciu mediany wyścigu", loc="left", color=INK)
    ax.set_xticks(range(len(names)), names, rotation=90, fontsize=8)
    ax.set_yticks(range(len(names)), names, fontsize=8)
    ax.tick_params(colors=GREY, length=0)
    ax.spines[:].set_visible(False)
    fig.colorbar(image, ax=ax, shrink=.6)
    save(fig, folder / "correlations.png")
    strong = pairs[pairs["spearman"].abs() >= .9]
    examples = ", ".join(f"{r.feature_1}–{r.feature_2}" for r in strong.head(3).itertuples())
    return f"{len(strong)} par cech z |rho| ≥ 0,9" + (f", np. {examples}" if examples else "")


@registry.eda("row_filters", "Ile okrążeń i wymian zostaje po filtrach etapu 03")
def row_filters(table, meta, folder):
    known = table["Eligible"] & table["Target3"].notna()
    counts = pd.DataFrame({
        "RaceId": table["RaceId"], "laps": 1, "tyre_changes": table["ChangeEvent"] == 1,
        "eligible": table["Eligible"], "model_rows": known, "positives": known & (table["Target3"] == 1),
    }).groupby("RaceId").sum()
    counts.to_csv(folder / "row_filters.csv")
    total = counts.sum()
    steps = [("Wszystkie okrążenia", total["laps"]), ("Czyste okrążenia", total["eligible"]),
             ("Ze znaną etykietą", total["model_rows"]), ("Wymiana w ciągu 3 okrążeń", total["positives"])]
    fig, ax = make_axes("Okrążenia po kolejnych filtrach", "Liczba okrążeń", "", (8, 3.2))
    ax.grid(axis="y", visible=False)
    bars = ax.barh([name for name, _ in steps][::-1], [value for _, value in steps][::-1], color="#2a78d6", height=.6)
    ax.bar_label(bars, padding=4, color=INK, fmt="%d")
    ax.margins(x=.12)
    save(fig, folder / "row_filters.png")
    share = total["positives"] / total["model_rows"] if total["model_rows"] else 0
    return (f"Z {total['laps']} okrążeń zostaje {total['model_rows']}, klasa 1 to {share:.1%}. "
            f"Potwierdzone wymiany: {total['tyre_changes']}")
