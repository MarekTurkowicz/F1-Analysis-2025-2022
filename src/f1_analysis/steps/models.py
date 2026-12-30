"""Modele i małe siatki GridSearchCV."""
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

from .. import registry


@registry.model("baseline", "Stała częstość klasy, bez uczenia")
def baseline(seed):
    return DummyClassifier(strategy="prior")


@registry.model("logistic", "Regresja logistyczna (liniowa)",
                grid={"C": [0.01, 0.1, 1.0], "class_weight": [None, "balanced"]})
def logistic(seed):
    return LogisticRegression(max_iter=2000, random_state=seed)


@registry.model("tree", "Pojedyncze drzewo decyzyjne",
                grid={"max_depth": [4, 8, 12], "min_samples_leaf": [20, 100]})
def tree(seed):
    return DecisionTreeClassifier(random_state=seed)


@registry.model("forest", "Las losowy", grid={"max_depth": [8, 16], "min_samples_leaf": [5, 25]})
def forest(seed):
    return RandomForestClassifier(n_estimators=200, max_features="sqrt", random_state=seed)


@registry.model("boosting", "Gradient boosting na histogramach",
                grid={"learning_rate": [0.05, 0.1], "max_leaf_nodes": [15, 31]})
def boosting(seed):
    return HistGradientBoostingClassifier(random_state=seed)
