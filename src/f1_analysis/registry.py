"""Elementy pipeline'u. Dekorator nad funkcją wystarcza, żeby element był widoczny w eksperymentach.

Funkcje mogą leżeć w dowolnym pliku folderu steps/. Pliki z podkreśleniem na początku są pomijane.
"""
from importlib import import_module
from pathlib import Path
from pkgutil import iter_modules
from types import SimpleNamespace

KINDS = ("features", "eda", "preprocessing", "balancing", "selection", "models")
_items = {kind: {} for kind in KINDS}


def _register(kind, name, description, **options):
    def decorator(function):
        if name in _items[kind]:
            raise ValueError(f"{kind}: nazwa {name} jest użyta dwa razy")
        _items[kind][name] = SimpleNamespace(description=description, function=function, **options)
        return function
    return decorator


def features(name, description, *, inputs, columns, categorical=()):
    """Funkcja(laps) -> słownik kolumn. laps to wszystkie okrążenia jednego kierowcy w jednym wyścigu."""
    return _register("features", name, description, inputs=inputs, columns=columns, categorical=categorical)


def eda(name, description):
    """Funkcja(table, meta, folder) -> jedno zdanie z wynikiem. Wykresy i CSV zapisuje do folder."""
    return _register("eda", name, description)


def preprocessing(name, description):
    """Funkcja(numeric, categorical) -> transformer sklearn."""
    return _register("preprocessing", name, description)


def balancing(name, description):
    """Funkcja(seed) -> sampler imbalanced-learn albo None."""
    return _register("balancing", name, description)


def selection(name, description, *, uses_k):
    """Funkcja(seed, k) -> selektor sklearn albo None. uses_k=False, gdy metoda sama ustala liczbę cech."""
    return _register("selection", name, description, uses_k=uses_k)


def model(name, description, *, grid=None):
    """Funkcja(seed) -> klasyfikator sklearn z predict_proba. grid to parametry GridSearchCV."""
    return _register("models", name, description, grid=grid or {})


def load(kind: str) -> dict:
    for info in iter_modules([str(Path(__file__).parent / "steps")]):
        if not info.name.startswith("_"):
            import_module(f"{__package__}.steps.{info.name}")
    return dict(sorted(_items[kind].items()))
