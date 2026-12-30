"""Metody selekcji cech. Działają wewnątrz każdego podziału treningowego."""
from functools import partial

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.feature_selection import RFE, SelectFromModel, SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC

from .. import registry


@registry.selection("none", "Wszystkie cechy zestawu", uses_k=False)
def none(seed, k):
    return None


@registry.selection("kbest", "Filtr: k cech o najwyższym F z analizy wariancji", uses_k=True)
def kbest(seed, k):
    return SelectKBest(f_classif, k=k)


@registry.selection("rfe", "Wrapper: usuwanie najsłabszych cech regresji logistycznej", uses_k=True)
def rfe(seed, k):
    return RFE(LogisticRegression(max_iter=1000, random_state=seed), n_features_to_select=k, step=0.1)


@registry.selection("l1", "Metoda wbudowana: kara L1 zeruje zbędne cechy", uses_k=False)
def l1(seed, k):
    return SelectFromModel(LinearSVC(penalty="l1", dual=False, C=0.01, max_iter=5000, random_state=seed),
                           threshold=1e-8)


def _limit(X, k):
    return min(k, X.shape[1])


@registry.selection("tree_importance", "Metoda wbudowana: k cech najważniejszych dla ExtraTrees", uses_k=True)
def tree_importance(seed, k):
    model = ExtraTreesClassifier(n_estimators=100, min_samples_leaf=20, random_state=seed)
    return SelectFromModel(model, threshold=-np.inf, max_features=partial(_limit, k=k))
