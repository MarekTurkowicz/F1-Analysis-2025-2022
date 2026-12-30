"""Konfiguracja jednej wersji danych i jej partii."""
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


def check_name(value: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
        raise ValueError(f"Niepoprawna nazwa: {value!r}")


@dataclass(frozen=True)
class Batch:
    year: int
    race: str
    source: str
    telemetry: str | None = None

    def __post_init__(self):
        check_name(self.race)
        if self.telemetry is not None:
            check_name(self.telemetry)
            if self.source != "tif1":
                raise ValueError("Danych syntetycznych nie łączymy z telemetrią")
        if type(self.year) is not int or not 1900 <= self.year <= 2100:
            raise ValueError(f"Niepoprawny rok: {self.year}")
        if self.source not in ("synthetic", "tif1"):
            raise ValueError(f"Nieznane źródło: {self.source}")
        if (self.source == "synthetic") != (self.race == "demo"):
            raise ValueError("Tylko partia demo korzysta z danych syntetycznych")

    @property
    def key(self) -> str:
        return f"{self.year}/{self.race}"

    def input_file(self, root: Path) -> Path | None:
        if self.source == "synthetic":
            return None
        return root / "cache" / "tif1" / f"{self.year}_{self.race}_race.parquet"


@dataclass(frozen=True)
class Config:
    version: str
    seed: int
    batches: tuple[Batch, ...]
    stages: dict[str, dict]

    def __post_init__(self):
        check_name(self.version)
        if type(self.seed) is not int or not 0 <= self.seed < 2**32:
            raise ValueError("seed musi być liczbą całkowitą z zakresu 0..2**32-1")
        keys = [b.key for b in self.batches]
        if not keys or len(set(keys)) != len(keys):
            raise ValueError("Podaj co najmniej jedną partię. Partie muszą być unikalne.")
        if not isinstance(self.stages, dict) or not all(isinstance(v, dict) for v in self.stages.values()):
            raise ValueError("Opcje etapu podaj w tabeli [stages.nazwa]")

    @classmethod
    def load(cls, path: Path) -> "Config":
        with path.open("rb") as stream:
            raw = tomllib.load(stream)
        try:
            batches = tuple(Batch(**item) for item in raw.pop("batches"))
            return cls(batches=batches, **raw)
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Niepoprawna konfiguracja {path}: {exc}") from exc
