"""Przygotowanie danych i niezbalansowane klasy. Wszystko dopasowuje się tylko na wyścigach treningowych."""
from imblearn.over_sampling import RandomOverSampler
from imblearn.under_sampling import RandomUnderSampler
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, RobustScaler, StandardScaler

from .. import registry


def _columns(numeric, categorical, scaler):
    return ColumnTransformer([
        ("numeric", make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), scaler), numeric),
        ("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical),
    ], verbose_feature_names_out=False)


@registry.preprocessing("standard", "Mediana w miejsce braków, standaryzacja, one-hot")
def standard(numeric, categorical):
    return _columns(numeric, categorical, StandardScaler())


@registry.preprocessing("robust", "Jak standard, ale skalowanie medianą i kwartylami")
def robust(numeric, categorical):
    return _columns(numeric, categorical, RobustScaler())


@registry.balancing("none", "Bez zmian proporcji klas")
def none(seed):
    return None


@registry.balancing("oversample", "Powielenie wierszy klasy 1")
def oversample(seed):
    return RandomOverSampler(random_state=seed)


@registry.balancing("undersample", "Losowe usunięcie wierszy klasy 0")
def undersample(seed):
    return RandomUnderSampler(random_state=seed)
