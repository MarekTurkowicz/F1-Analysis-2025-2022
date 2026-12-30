"""SZABLON. Skopiuj jako np. steps/my_methods.py, zostaw potrzebne fragmenty i zmień nazwy.

Element jest dostępny od razu. Wpisz jego nazwę w config/experiments/*.toml i uruchom notebook w Colabie.
"""
from .. import registry


@registry.features("my_features", "Co mierzy ta grupa", inputs=("LapTime",),
                   columns={"MyFeature": "opis, jednostka"})
def my_features(laps):
    # Okrążenie t może używać tylko danych do t. Bez shift(-1) i średnich z całego wyścigu.
    return {"MyFeature": laps["LapTime"].diff()}


@registry.eda("my_analysis", "Na jakie pytanie odpowiada")
def my_analysis(table, meta, folder):
    table.groupby("Compound")["TyreLife"].describe().to_csv(folder / "my_analysis.csv")
    return "Jedno zdanie z wynikiem"


@registry.selection("my_selection", "Nazwa metody", uses_k=True)
def my_selection(seed, k):
    from sklearn.feature_selection import SelectKBest, mutual_info_classif
    return SelectKBest(mutual_info_classif, k=k)


@registry.model("my_model", "Nazwa modelu", grid={"n_neighbors": [5, 15, 30]})
def my_model(seed):
    from sklearn.neighbors import KNeighborsClassifier
    return KNeighborsClassifier()
