# Analiza danych F1 (ZSSI)

Badamy, czy po ukończeniu okrążenia można przewidzieć wymianę opon w ciągu kolejnych trzech okrążeń. Horyzont i reguły oznaczania wymian są propozycją do przeglądu.

![F1 pit stop prediction pipeline: data, labels, features, EDA, preprocessing, selection, models](docs/pipeline.gif)

## Etapy i metody

Bolid na animacji przejeżdża przez kolejne etapy pipeline’u. W każdym używamy tych metod:

| Etap | Gdzie w kodzie | Metody |
|---|---|---|
| Dane | [`data/`](src/f1_analysis/data) | pobieranie wyścigów z sezonów 2019–2025 (tylko Race): okrążenia, pogoda, telemetria |
| Etykiety | [`stages/`](src/f1_analysis/stages) | klasa 1: zmiana opon w ciągu 3 kolejnych okrążeń, klasa 0: brak zmiany |
| Cechy | [`steps/features.py`](src/f1_analysis/steps/features.py) | `tyres` (opony), `race` (przebieg wyścigu), `weather` (pogoda), `pace` (tempo), `pace_history` (trend tempa), `corners` (zakręty), `telemetry` (hamowanie, gaz, przeciążenia), `context` (tor, zespół, kierowca) |
| EDA | [`steps/eda.py`](src/f1_analysis/steps/eda.py) | `tyre_age` (wiek opon a tempo), `tyre_change` (zysk po wymianie), `stint_length` (długość stintów), `feature_vs_class` (siła pojedynczych cech) |
| Preprocessing | [`steps/preprocessing.py`](src/f1_analysis/steps/preprocessing.py) | skalowanie: `standard`, `robust`; balansowanie klas: `oversample`, `undersample` |
| Selekcja cech | [`steps/selection.py`](src/f1_analysis/steps/selection.py) | `kbest` (filtr), `rfe` (wrapper), `l1` i `tree_importance` (metody wbudowane) |
| Modele | [`steps/models.py`](src/f1_analysis/steps/models.py) | `baseline` (punkt odniesienia), `logistic` (regresja logistyczna), `tree` (drzewo decyzyjne), `forest` (las losowy), `boosting` (gradient boosting) |

Warianty porównujemy w [`config/experiments/`](config/experiments). Jak dodać własną metodę, opisuje [docs/pipeline.md](docs/pipeline.md).

**[Przeczytaj dwustronicowy skrót (PDF)](docs/start.pdf)** · [Źródło LaTeX](docs/start.tex) · [Plan pracy równoległej #18](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/18)

## Od czego zacząć

| Chcę… | Pierwszy krok |
|---|---|
| zrozumieć etykiety i tezy | [Prześledź zmianę opon w Katarze](docs/problem_and_hypotheses.md) |
| sprawdzić dostępne lokalnie dane | [Odtwórz audyt i wybierz próbkę](docs/data_inventory.md) |
| przygotować własny etap analizy | [Sprawdź schemat tabel, klucze i dostępność cech](docs/data_contract.md) |
| **uruchomić cały pipeline** (dane, testy, EDA, modele) | [Notebook w Colabie](notebooks/run_pipeline.ipynb), opis danych w [katalogu cech](docs/feature_catalog.md) |
| dodać cechę, selekcję, model lub eksperyment | [Rozbudowa pipeline’u](docs/pipeline.md) |
| dopisać swoją część sprawozdania | [Instrukcja i rozdziały LaTeX](report/README.md) |
| przygotować slajdy | [Plan prezentacji](docs/presentation.md) |
| porównać modele | [Sprawdź podziały wyścigów, wybór modelu według AP i progu według F1](docs/validation_protocol.md) |

Dokumenty opisują proponowany przebieg eksperymentu. Wspólny runner i pilotażowy zbiór rozwojowy są już w repozytorium (niżej). Aby zbudować PDF, uruchom `tectonic docs/start.tex` w katalogu repozytorium. Do odtworzenia układu użyj fontu IBM Plex Sans.

## Dotychczasowa analiza eksploracyjna

[Wnioski z Austrii i Baku](Wnioski%20po%20analizie/Wnioski.md) · [Emilia-Romania i Holandia](raporty/emilia/README.md)

## Struktura repozytorium

| Ścieżka | Co zawiera |
|---|---|
| `notebooks/Analiza korelacji parametrow F1 - pelna.ipynb` | główny notebook: pobranie danych (raz, z cache), EDA, korelacje, raport |
| `notebooks/Austrian and Azerbaijan Grand Prix parameters corelations.ipynb` | pierwszy notebook (oryginał) |
| `notebooks/archiwum/` | wcześniejsze wersje, w tym notebook hipotezy o oponach (v2) |
| `Wnioski po analizie/Wnioski.md` | najważniejsze wnioski z analizy danych, prostym językiem |
| `Wnioski po analizie/Analiza_danych.md` | opis analizy krok po kroku, z wykresami |
| `Wnioski po analizie/Hipotezy_i_model.md` | hipotezy (opony, pit stopy) i plan modelu |
| `Raport/` | wykresy PNG i `raport_analizy_F1.html` (otwórz lokalnie w przeglądarce); `Raport/hipoteza_opony/` to wykresy hipotezy |
| [Katar i Las Vegas](Raport/Katar_LasVegas/raport_analizy_F1.html) | raport HTML z porównaniem wyścigów 2025 i analizą zużycia opon (otwórz lokalnie) |
| [Strategia pit stopów](Raport/strategia_pitstop/README.md) | walidacja prognoz liczby i terminu zjazdów na danych z sezonów 2024 i 2025, wykresy i instrukcja uruchomienia |
| [Runner](docs/runner.md) | sprawdzenie tabel i podsumowanie okrążeń w [notebooku](notebooks/run_pipeline.ipynb) lub terminalu |
| `raporty/<imię>/` | raporty i notebooki poszczególnych osób z zespołu |

Tabel CSV nie trzymamy w repozytorium. Notebook generuje je razem z wykresami (`reports.zip`).

## Jak uruchomić notebook analizy Austrii i Baku

1. Otwórz notebook w **Google Colab** (albo w VS Code przez rozszerzenie Google Colab → *Select Kernel → Colab*).
2. *Uruchom wszystko*. Za pierwszym razem dane (~280 MB) pobiorą się do pamięci podręcznej (cache) na Google Drive (`MyDrive/F1-Research`). Kolejne uruchomienia czytają już tylko cache.
3. Wyniki trafiają do `MyDrive/F1-Research/reports/` i pobierają się jako `reports.zip`. Rozpakuj go do `Raport/`, jeśli chcesz zaktualizować repozytorium. Pliki CSV zostaną lokalnie, git je pomija.

Kolejne wyścigi dodajesz, dopisując je do `EVENTS` w komórce konfiguracji. Pobiorą się tylko nowe.

## Runner projektu · pilotaż

Zacznij od [notebooka](notebooks/run_pipeline.ipynb) lub terminala w katalogu repozytorium. Przykład wymaga Pythona 3.11+ i PyArrow. Działa na 12 syntetycznych okrążeniach bez konta Google, pobierania danych F1 i trenowania modelu.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_pipeline.py
python run_pipeline.py
```

Pierwszy przebieg tworzy tabelę okrążeń i podsumowanie dwóch kierowców. Drugi powinien wypisać „pominięto” przy obu etapach. Wyniki są w `F1-Research/artifacts/demo-v1/`. [Instrukcja runnera](docs/runner.md) opisuje Colab, wybór wyścigu, pracę z lokalnymi tabelami, wznowienie po błędzie i dodawanie własnego etapu.

### Zbiór rozwojowy i walidacja

Uruchom `python run_pipeline.py --config config/synthetic.toml --stage dataset`, aby przetestować etykiety, cechy i podział po wyścigach na danych syntetycznych. Dla czterech lokalnych wyścigów 2025 użyj `config/pilot.toml`. [Instrukcja zbioru rozwojowego](docs/development.md) zawiera wyniki pilotażu i przykład wczytania danych do dalszej pracy.

### Pierwsze modele i prognoza

Zainstaluj `python -m pip install -r requirements.txt` i wykonaj `python run_pipeline.py --config config/synthetic.toml --stage train`. Otwórz [notebook predykcji](notebooks/predict.ipynb) w tym samym środowisku. [Instrukcja ML](docs/ml.md) opisuje też porównanie modeli na czterech wyścigach i problem z alarmami w Las Vegas.

## Zasady dla zespołu

- Własne analizy wrzucaj do `raporty/<twoje-imię>/`: notebook + krótki `README.md` z wnioskami + wykresy PNG.
- Przed commitem notebooka zrób **Clear All Outputs**, chyba że wyniki są potrzebne. Notebooki z obrazkami ważą dużo.
- Nie commituj danych (`F1-Research/`, `*.parquet`, `*.csv`, RAW JSON). Wspólne dane są na Drive zespołu, a [instrukcja pracy](docs/pipeline.md#jak-pracujemy-w-sześć-osób) opisuje, jak z nich korzystać.
- Wnioski piszemy prostym językiem: co widać → co to znaczy → co z tym robimy.
