# Zbiór rozwojowy do prognozowania wymiany opon

Procedura implementuje robocze reguły `change-next-3-v0.1` z [PR #19](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/pull/19). Przed właściwymi eksperymentami zespół powinien zatwierdzić reguły i wybrać niezależne wyścigi testowe. Tutaj wszystkie grupy służą do pracy rozwojowej.

## Jak rozpocząć pracę

Po [instalacji runnera](runner.md) wybierz jedno z poniższych poleceń w katalogu repozytorium.

```bash
# Bez danych F1. Trzy sztuczne grupy, dziewięć obserwacji modelowych.
python run_pipeline.py --config config/synthetic.toml --stage dataset

# Cztery wyścigi 2025 z lokalnej pamięci podręcznej.
python run_pipeline.py --config config/pilot.toml --stage dataset

# Sama chronologia i etykiety, np. dla Kataru.
python run_pipeline.py --config config/pilot.toml --stage labels --batch 2025/qatar
```

W [notebooku](../notebooks/run_pipeline.ipynb) ustaw odpowiednio `config_file` i `stage`. Przy budowie całego zbioru pozostaw `batch` puste. To chroni wspólny podział przed przypadkowym nadpisaniem wynikiem z jednego wyścigu. Przykład syntetyczny służy wyłącznie do sprawdzenia kodu.

### Pliki wejściowe dla pilotażu

W katalogu danych `F1_ROOT` (domyślnie `F1-Research`) umieść poniższe pliki.

- `cache/tif1/2025_<race>_race.parquet` dla `austrian`, `azerbaijan`, `qatar` i `las_vegas`,
- `cache/2025/<prefix>_lapfeat.parquet` i `cache/2025/<prefix>_meta.json` dla prefiksów `qatar` i `las`.

Pole `telemetry` w [konfiguracji](../config/pilot.toml) wskazuje prefiks agregatów. Gdy je podasz, etap sprawdzi oba pliki, rok, nazwę wyścigu i wersję parsera v2. Duplikat lub klucz spoza wyścigu przerywa operację. Przy braku pasującego pomiaru okrążenie zostaje w tabeli z pustą wartością prędkości. Przy braku agregatów można w kopii konfiguracji usunąć odpowiednie pola `telemetry` i nadać nową wartość `version`. W źródłach danych nic się nie zmienia.

## Co dostaje zespół

Ścieżki są względne wobec `F1_ROOT/artifacts/pilot-v1/` lub `F1_ROOT/artifacts/synthetic-v1/`. Każdy wynik ma obok siebie `manifest.json`.

| Plik | Zastosowanie |
|---|---|
| `labels/<rok>/<race>/labels.parquet` | Kontrola zdarzeń i EDA na pełnej chronologii. Zawiera też okrążenia wyłączone, przyczyny wykluczeń i pola przyszłości |
| `dataset/development.parquet` | Jedna tabela do modelowania. Klucze, siedem dopuszczonych cech i znane etykiety wyłącznie dla wierszy kwalifikujących się do prognozy |
| `splits/splits.json` | Lista wyścigów, podziały grupowe, wersje, seed, skrót pliku danych, definicja kolumn, liczebności klas i pokrycie telemetrii |

Do pracy nad preprocessingiem, selekcją i modelem użyj funkcji z [development.py](../src/f1_analysis/development.py). Przykład działa w katalogu repozytorium po wykonaniu przebiegu syntetycznego.

```python
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path("src").resolve()))
from f1_analysis.development import load_development

root = Path(os.environ.get("F1_ROOT", "F1-Research"))
X, y, groups, keys, cv = load_development(root / "artifacts/synthetic-v1")
for train, valid in cv:
    assert set(groups[i] for i in train).isdisjoint(groups[i] for i in valid)
    print(len(train), len(valid))
```

Dla pilotażu zamień `synthetic-v1` na `pilot-v1`. Funkcja sprawdza manifesty obu wyników, zgodność zbioru z podziałem i rozłączność grup. Zwraca tabelę PyArrow `X`, kolumnę PyArrow `y`, listę grup `RaceId`, tabelę kluczy oraz pary indeksów wierszy do walidacji. Indeksy dotyczą dokładnie tej kolejności. Po odfiltrowaniu wierszy trzeba odtworzyć podziały dla pozostałych grup. Po zmianie kodu, wejść lub konfiguracji najpierw uruchom runner ponownie.

## Jak czytać etykiety i historię

- `ChangeEvent` opisuje wjazd na danym okrążeniu. Potwierdzeniem jest późniejszy wyjazd na kolejnym okrążeniu i zmiana znanej mieszanki lub wzrost numeru stintu połączony ze spadkiem wieku opon tej samej mieszanki. Przejazd z tym samym stintem i mieszanką oraz wiekiem wyższym o jeden oznacza 0. Sprzeczne lub niewystarczające sygnały dają brak.
- `ChangeNext3` po okrążeniu t obejmuje wjazdy na t+1, t+2 i t+3. Pełne okno z dowolną potwierdzoną wymianą ma 1, także gdy nastąpiła pod SC. Bez wymiany i bez niepewności ma 0. Niepełne okno zawsze ma brak. Przy wjeździe na końcu okna wyjazd na t+4 może potwierdzić zdarzenie. `EventReason` i `LabelReason` wyjaśniają decyzje.
- `Eligible` zależy od informacji dostępnych do t. Wyłączamy pierwsze okrążenie, wjazdy, wyjazdy, status inny niż dokładnie 1, niepoprawne czasy oraz braki mieszanki lub wieku opony. Przyczyna w `ExclusionReason` to pierwszy pasujący warunek. Przy uczeniu pomijamy dodatkowo nieznane etykiety.
- `StintId` wskazuje początek obserwowanego kompletu. Po niepewnej granicy lub luce pozostaje pusty do kolejnej potwierdzonej zmiany. `SegmentId` identyfikuje ciągłą historię bez przerw, neutralizacji i zmian warunków deszczowych. Nieznany stan deszczu lub pomiar pogody z przyszłości odcina historię.
- Do `X` trafiają `LapNumber`, `Compound`, `TyreLife`, `LapTime` w sekundach, trend czasu z dwóch lub trzech kolejnych pomiarów `LapTimeTrend3` w s/okr., `CornerMinSpeed_mean` oraz różnica względem poprzedniego okrążenia `CornerSpeedDelta` w km/h. Pierwsze okrążenie segmentu nie ma trendu ani różnicy. Cechy dotyczą wyłącznie ukończonych okrążeń. Transformacje uczące się należy dopasowywać wewnątrz treningowych części podziałów.

## Wynik lokalnego pilotażu

| GP 2025 | Okrążenia | Wykryte wymiany | Wyłączone z prognozy | Kwalifikujące się z nieznaną etykietą | Użyte | Klasa 1 | Klasa 0 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Austria | 1127 | 32 | 132 | 48 | 947 | 91 | 856 |
| Azerbejdżan | 968 | 20 | 172 | 57 | 739 | 47 | 692 |
| Las Vegas | 886 | 23 | 126 | 52 | 708 | 48 | 660 |
| Katar | 1067 | 40 | 145 | 59 | 863 | 116 | 747 |
| **Razem** | **4048** | **115** | **575** | **216** | **3257** | **302** | **2955** |

Jeden zjazd może oznaczyć do trzech wcześniejszych okrążeń. W Katarze VER zjechał na 7. okrążeniu i wyjechał na 8. na kolejnych oponach MEDIUM. Okrążenia 4–6 mają etykietę 1. Na 11. historia tempa zaczyna się od nowa.

Każdy z czterech wyścigów jest raz grupą walidacyjną, a trzy pozostałe tworzą część treningową. Pilotaż wymaga obu klas w każdym wyścigu. W `splits.json` lista `test` pozostaje pusta. Prędkość w zakrętach jest dostępna tylko dla Kataru i Las Vegas. Porównanie wpływu tej cechy wymaga tych samych obserwacji po obu stronach. Dwa wyścigi wystarczają do testu technicznego, a wiarygodna ocena wymaga szerszego pokrycia.
