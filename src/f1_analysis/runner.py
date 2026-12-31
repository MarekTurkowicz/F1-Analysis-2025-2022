"""Etap zapisuje jeden artefakt na partię lub na cały zbiór."""
import hashlib
import inspect
import json
import platform
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from time import monotonic
from typing import Callable

import pyarrow

from . import config, store
from .config import Batch, Config, check_name


@dataclass(frozen=True)
class Context:
    batch: Batch | None
    seed: int
    options: dict
    inputs: dict[str, Path]
    output: Path
    version: str


@dataclass(frozen=True)
class Stage:
    name: str
    execute: Callable[[Context], int]
    filename: str
    needs: tuple[str, ...] = ()
    # Dodatkowe moduły wpływające na wynik operacji.
    helpers: tuple[Path, ...] = ()
    extra_inputs: Callable[[Batch, Path], dict[str, Path]] | None = None
    packages: tuple[str, ...] = ()
    # Wynik trafia do wspólnego folderu i może pochodzić od innej osoby.
    shared: bool = False

    def __post_init__(self):
        check_name(self.name)
        if (not self.filename or Path(self.filename).name != self.filename
                or self.filename in ("..", "manifest.json")):
            raise ValueError(f"Niepoprawna nazwa pliku: {self.filename}")


@dataclass(frozen=True)
class Result:
    path: Path
    fingerprint: str
    rows: int
    skipped: bool


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def code_hash(path: Path) -> str:
    """Skrót kodu niezależny od końców linii, czyli taki sam na Windowsie i w Colabie."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def python_version() -> str:
    return ".".join(platform.python_version_tuple()[:2])


def fingerprint(spec: dict) -> str:
    data = json.dumps(spec, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def _write_manifest(path: Path, data: dict):
    # Czytelnik zawsze widzi kompletny dokument, nawet po przerwaniu zapisu.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / path.name
        pending.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pending.replace(path)


def _cached(manifest: Path, output: Path, key: str) -> Result | None:
    try:
        saved = json.loads(manifest.read_text(encoding="utf-8"))
        if (saved["status"] == "success" and saved["fingerprint"] == key
                and fingerprint(saved["spec"]) == key
                and saved["output"]["sha256"] == file_hash(output)
                and type(saved["rows"]) is int and saved["rows"] >= 0):
            return Result(output, key, saved["rows"], True)
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        pass
    return None


def _execute(stage: Stage, cfg: Config, batch: Batch | None, root: Path,
             previous: dict[str, Result], force: bool) -> Result:
    folder = root / "artifacts" / cfg.version / stage.name
    if batch is not None:
        folder /= batch.key
    folder.mkdir(parents=True, exist_ok=True)
    manifest = folder / "manifest.json"
    output = folder / stage.filename
    started = monotonic()
    record = {
        "stage": stage.name, "batch": batch.key if batch else None,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        inputs = {name: previous[name].path for name in stage.needs}
        if batch and not stage.needs and (source := batch.input_file(root)) is not None:
            inputs["source"] = source
        if batch and stage.extra_inputs:
            inputs.update(stage.extra_inputs(batch, root))
        spec = {
            "version": cfg.version, "batch": asdict(batch) if batch else None, "seed": cfg.seed,
            "stage": stage.name, "options": cfg.stages.get(stage.name, {}),
            "python": python_version(), "pyarrow": pyarrow.__version__,
            "code_sha256": {
                "runner": code_hash(Path(__file__)),
                "config": code_hash(Path(inspect.getfile(config))),
                "stage": code_hash(Path(inspect.getfile(stage.execute))),
                "helpers": [code_hash(path) for path in stage.helpers],
            },
            "operation": stage.execute.__qualname__,
            "inputs": {name: {"file": path.name, "sha256": file_hash(path)}
                       for name, path in inputs.items()},
            "upstream": {name: previous[name].fingerprint for name in stage.needs},
            "filename": stage.filename,
        }
        if stage.packages:
            spec["packages"] = {name: version(name) for name in stage.packages}
        key = fingerprint(spec)
        if not force and (cached := _cached(manifest, output, key)):
            return cached
        if (stage.shared and not force and store.get("stages", key, folder)
                and (cached := _cached(manifest, output, key))):
            return cached
        record.update(status="running", spec=spec, fingerprint=key)
        _write_manifest(manifest, record)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            pending = Path(tmp) / stage.filename
            ctx = Context(batch, cfg.seed, spec["options"].copy(), inputs, pending, cfg.version)
            rows = stage.execute(ctx)
            if type(rows) is not int or rows < 0 or not pending.is_file() or not pending.stat().st_size:
                raise ValueError(f"Brak poprawnego wyniku etapu {stage.name}")
            info = {"file": stage.filename, "sha256": file_hash(pending), "bytes": pending.stat().st_size}
            pending.replace(output)
        record.update(status="success", rows=rows, output=info, seconds=monotonic() - started)
        _write_manifest(manifest, record)
        if stage.shared:
            store.put("stages", key, folder, (manifest.name, output.name))
        return Result(output, key, rows, False)
    except Exception as exc:
        record.update(status="failed", error=f"{type(exc).__name__}: {exc}", seconds=monotonic() - started)
        _write_manifest(manifest, record)
        raise


def _plan(stages, targets):
    registry = {stage.name: stage for stage in stages}
    if len(registry) != len(stages):
        raise ValueError("Powtarzająca się nazwa etapu")
    ordered = {}
    visiting = set()

    def add(name):
        if name in ordered:
            return
        if name in visiting:
            raise ValueError(f"Cykl zależności etapu {name}")
        if name not in registry:
            raise ValueError(f"Nieznany etap: {name}")
        visiting.add(name)
        for parent in registry[name].needs:
            add(parent)
        visiting.remove(name)
        ordered[name] = registry[name]

    for target in targets or registry:
        add(target)
    return ordered.values()


def run(cfg: Config, root: Path, stages: tuple[Stage, ...], *,
        targets=(), batches=(), force=False) -> dict[str, dict[str, Result]]:
    """Uruchom wybrane etapy wraz z ich zależnościami i zwróć wyniki według partii."""
    unknown = cfg.stages.keys() - {s.name for s in stages}
    if unknown:
        raise ValueError(f"Konfiguracja dla nieznanych etapów: {sorted(unknown)}")
    selected = set(batches)
    missing = selected - {batch.key for batch in cfg.batches}
    if missing:
        raise ValueError(f"Nieznane partie: {sorted(missing)}")
    plan = _plan(stages, targets)
    results = {}
    for batch in cfg.batches:
        if selected and batch.key not in selected:
            continue
        previous = {}
        for stage in plan:
            previous[stage.name] = _execute(stage, cfg, batch, root, previous, force)
        results[batch.key] = previous
    return results


def run_collection(cfg: Config, root: Path, stage: Stage, inputs: dict[str, Result],
                   *, force=False) -> Result:
    """Zbiorczy etap dostaje wyniki wszystkich wymaganych partii jako nazwane wejścia."""
    if set(stage.needs) != inputs.keys() or not inputs:
        raise ValueError(f"Niekompletne wejścia etapu {stage.name}")
    return _execute(stage, cfg, None, root, inputs, force)
