"""Wspólny folder zespołu (F1_SHARED). Bez tej zmiennej wszystko działa tylko lokalnie.

cache/                   pobrane wyścigi, pliki tylko dochodzą
datasets/<wersja>.zip    zamrożony zbiór: wyścigi, konfiguracja i raport pokrycia
store/<rodzaj>/<odcisk>.zip  policzone wyniki. Ta sama nazwa oznacza te same dane, kod i ustawienia
results/<osoba>/<wersja>/    wykresy, rankingi i model jednej osoby
"""
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path

CLAIM_SECONDS = 1800  # po tym czasie uznajemy, że sesja liczącej osoby padła
SESSION = uuid.uuid4().hex
# Z paczek bierzemy tylko dane. Plik joblib mógłby uruchomić kod.
DATA_FILES = {
    "stages": r"table\.parquet|manifest\.json",
    "variants": r"record\.json|predictions\.parquet",
    "laps": r"(laps|labels)/\d{4}/[a-z0-9_-]+/(laps\.parquet|labels\.parquet|manifest\.json)",
}


def shared() -> Path | None:
    value = os.environ.get("F1_SHARED")
    if not value:
        return None
    path = Path(value)
    if not path.is_dir():
        raise ValueError(f"Nie widzę wspólnego folderu {path}")
    return path


def user() -> str:
    return os.environ.get("F1_USER", "")


def _copy(source: Path, target: Path) -> None:
    """Kopia pod tymczasową nazwą i podmiana. Nikt nie zobaczy uciętego pliku."""
    target.parent.mkdir(parents=True, exist_ok=True)
    pending = target.with_name(f"{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        shutil.copyfile(source, pending)
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)


def save_zip(target: Path, files: dict[str, Path], scratch: Path) -> bool:
    """Spakuj pliki lokalnie i wyślij jednym ruchem. Istniejącej paczki nie nadpisujemy."""
    if target.is_file():
        return False
    pending = scratch / f"{uuid.uuid4().hex}.zip"
    try:
        with zipfile.ZipFile(pending, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, path in files.items():
                archive.write(path, name)
        if target.is_file():
            return False
        _copy(pending, target)
        return True
    finally:
        pending.unlink(missing_ok=True)


def load_zip(source: Path, folder: Path, allowed: str) -> bool:
    """allowed to wzorzec nazw. Paczkę z czymkolwiek innym odrzucamy w całości."""
    if not source.is_file():
        return False
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(source) as archive:
            if extra := [name for name in archive.namelist() if not re.fullmatch(allowed, name)]:
                print(f"Pomijam {source.name}: nieoczekiwane pliki {extra[:3]}", flush=True)
                return False
            archive.extractall(folder)
    except (OSError, zipfile.BadZipFile) as exc:
        # Drive mógł jeszcze nie dosłać całego pliku. Wtedy liczymy sami.
        print(f"Nie udało się odczytać {source.name}: {exc}", flush=True)
        return False
    return True


def _item(kind: str, key: str) -> Path | None:
    root = shared()
    return root / "store" / kind / f"{key}.zip" if root else None


def get(kind: str, key: str, folder: Path) -> bool:
    item = _item(kind, key)
    return bool(item) and load_zip(item, folder, DATA_FILES[kind])


def put(kind: str, key: str, folder: Path, names) -> bool:
    item = _item(kind, key)
    return bool(item) and save_zip(item, {name: folder / name for name in names}, folder)


def claim(kind: str, key: str) -> str | None:
    """Zajmij wynik do policzenia. Zwróć imię, jeśli liczy go już ktoś inny.

    Drive synchronizuje się z opóźnieniem, więc dwie osoby mogą czasem policzyć to samo.
    Kosztuje to tylko czas, bo zapisują identyczny wynik.
    """
    item = _item(kind, key)
    if item is None:
        return None
    path = item.with_suffix(".claim")
    try:
        other = json.loads(path.read_text(encoding="utf-8"))
        if other["session"] != SESSION and time.time() - other["time"] < CLAIM_SECONDS:
            return other["user"] or "ktoś"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"user": user(), "session": SESSION, "time": time.time()}), encoding="utf-8")
    return None


def release(kind: str, key: str) -> None:
    item = _item(kind, key)
    if item is not None:
        item.with_suffix(".claim").unlink(missing_ok=True)


def pull_cache(root: Path) -> int:
    """Skopiuj pobrane już przez kogoś wyścigi, których nie ma lokalnie."""
    source = shared()
    if source is None:
        return 0
    count = 0
    for path in sorted((source / "cache").rglob("*")):
        target = root / path.relative_to(source)
        if path.suffix in (".parquet", ".json") and not target.is_file():
            _copy(path, target)
            count += 1
    return count


def push_cache(root: Path, files) -> None:
    target = shared()
    if target is None:
        return
    for path in files:
        remote = target / path.relative_to(root)
        if path.is_file() and not (remote.is_file() and remote.stat().st_size == path.stat().st_size):
            _copy(path, remote)


def publish(directory: Path) -> None:
    """Wyślij wykresy, rankingi i model do folderu osoby. Cudzych folderów nie dotykamy."""
    root = shared()
    if root is None or not user():
        return
    target = root / "results" / user() / directory.name
    for pattern in ("eda/*", "experiments/*/*.*", "experiments/*/variants/*.json", "final/*/*", "summary.md"):
        for path in directory.glob(pattern):
            name = path.relative_to(directory)
            if path.is_file() and path.suffix != ".tmp" and not any("@" in part for part in name.parts):
                remote = target / name
                if not remote.is_file() or remote.read_bytes() != path.read_bytes():
                    _copy(path, remote)
    print("Wyniki zapisane we wspólnym folderze:", target.relative_to(root), flush=True)


def collect(directory: Path) -> list[str]:
    """Pobierz do podsumowania eksperymenty całego zespołu. Cudze mają nazwę eksperyment@osoba."""
    root = shared()
    if root is None:
        return []
    found = []
    for source in sorted((root / "results").glob(f"*/{directory.name}")):
        owner = source.parent.name
        findings = source / "eda/findings.md"
        if findings.is_file() and not (directory / "eda/findings.md").is_file():
            _copy(findings, directory / "eda/findings.md")
        for experiment in sorted((source / "experiments").glob("*")):
            name = experiment.name if owner == user() else f"{experiment.name}@{owner}"
            target = directory / "experiments" / name
            if owner == user() and target.is_dir():
                continue  # lokalna wersja jest nowsza
            for path in [*experiment.glob("results.csv"), *experiment.glob("variants/*.json")]:
                _copy(path, target / path.relative_to(experiment))
            found.append(name)
    return found
