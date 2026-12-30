# Audyt lokalnych danych F1

**Stan 22.12.2026 · baza repozytorium `fb77b2a` · [F1-02](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/3)**

W lokalnym cache można odczytać **53 298 okrążeń z 48 wyścigów** z lat 2024 i 2025. Dane nie są częścią klonu Git. Dostęp pozostałych osób do wspólnej kopii pozostaje niepotwierdzony. Na tym etapie wystarczy lokalny odczyt. Nie pobieraliśmy danych ponownie.

## Najmniejsza przydatna próbka

Proponowane cztery wyścigi 2025 były już analizowane. Zostawiamy je do prac rozwojowych. Łącznie mamy **4048 wierszy** przed filtrami. Do ćwiczenia łączenia tabel wystarczą dwa ostatnie.

| Wyścig | Plik w `cache/tif1/` | Okrążenia | Lokalny agregat w `cache/2025/` |
|---|---|---:|---|
| Austria | `2025_austrian_race.parquet` | 1127 | brak |
| Azerbejdżan | `2025_azerbaijan_race.parquet` | 968 | brak |
| Las Vegas | `2025_las_vegas_race.parquet` | 886 | `las_lapfeat.parquet` |
| Katar | `2025_qatar_race.parquet` | 1067 | `qatar_lapfeat.parquet` |

Dla Las Vegas i Kataru wszystkie **1953** rekordy łączą się z agregatami 1 do 1. Porównanie tabel okrążeń z parsera RAW oraz `tif1` po kluczu sezon, wyścig, kierowca, okrążenie dało zgodność wartości i braków w siedmiu polach — `LapTime`, `Compound`, `TyreLife`, `Stint`, `TrackStatus`, `PitInTime`, `PitOutTime`. Ta kontrola nie obejmowała poszczególnych próbek telemetrii z dwóch różnych bibliotek.

## Co rzeczywiście jest dostępne

Ścieżki danych są względne wobec `F1_ROOT` (domyślnie `./F1-Research`). Rozmiary dotyczą zawartości plików, w jednostkach dziesiętnych. `reuse` oznacza ponowne użycie w podanym zakresie, `recompute` wymaga obliczenia pod nowy cel, `missing` oznacza brak w sprawdzonym miejscu.

| Lokalizacja | Zweryfikowany zakres i rozmiar | Decyzja |
|---|---|---|
| `cache/tif1/2024_*_race.parquet` | 24 pliki, 26 606 wierszy, 2,72 MB | `reuse` po kontroli zdarzeń |
| `cache/tif1/2025_*_race.parquet` | 24 pliki, 26 692 wiersze, 2,73 MB | `reuse` z obsługą braków |
| `cache/tif1/2018_*_race.parquet`, `2019_*_race.parquet` | 21 i 8 plików, łącznie 31 575 wierszy i 3,12 MB według metadanych | `reuse` warunkowo po sprawdzeniu zgodności. Poza bieżącą próbą |
| `cache/tif1/*_qualifying*.parquet` | 77 tabel czasów i 77 tabel wyników, łącznie ok. 4,41 MB | `reuse` opcjonalnie, poza pierwszym modelem |
| `raw/2025/` | Katar i Las Vegas, 2001 plików JSON, 273,16 MB | `reuse` w razie zmiany parsera |
| `cache/2025/{las,qatar}_*` | Parser v2. Tabele okrążeń 127 kB, agregaty 332 kB, zakręty 103 kB, próbki 105,56 MB | `reuse` dla dwóch wyścigów. Do pracy wystarczą małe tabele |
| `cache/2025/*_lapfeat.parquet` dla innych wyścigów oraz agregaty 2024 | Brak lokalnych plików w tych ścieżkach | `missing` dla rozszerzenia H3 |
| Etykiety trzyokrążeniowe, segmenty i podziały grupowe | Brak gotowej wersji zgodnej z tym kontraktem | `recompute` w #6 |
| `cache/tif1/walidacja_state.pkl`, `quali_race_drivers.parquet` | Pliki pomocnicze 159 kB i 11 kB. Stan pickle oceniony tylko po metadanych pliku | `recompute` dla nowego celu. Nie wczytywać jako etykiet |

W obu sezonach 2024–2025 mamy ten sam zestaw nazw GP — Abu Dhabi, Australian, Austrian, Azerbaijan, Bahrain, Belgian, British, Canadian, Chinese, Dutch, Emilia Romagna, Hungarian, Italian, Japanese, Las Vegas, Mexico City, Miami, Monaco, Qatar, Saudi Arabian, Singapore, Spanish, São Paulo i United States. Nie znaleziono lokalnych plików Race z lat 2020–2023 w `cache/tif1`.

Metadane RAW i plik `SOURCE_COMMIT.txt` wskazują [TracingInsights-Archive/2025, f7a5324](https://github.com/TracingInsights-Archive/2025/tree/f7a5324cae589ecdbfbf15a114b784dec180b1f6). Wersji biblioteki użytej przy pierwotnym zapisie `tif1` nie potwierdzono. Dziennik `_fetch_log.csv` zawiera też wpisy treningów i sprintów, których plików tu nie ma. Dlatego zakres liczymy z plików.

## Jakość etykiet na pełnej chronologii

W 48 wyścigach nie wykryto duplikatów klucza ani wewnętrznych luk w numeracji danego kierowcy. To nie gwarantuje kompletności początku i końca przejazdu. Brakuje 67 czasów okrążenia. Pole statusu toru jest wypełnione w każdym wierszu.

| GP 2025 | Brak mieszanki | Brak wieku | Brak stintu |
|---|---:|---:|---:|
| Australia | 0 | 5 | 0 |
| Belgia | 57 | 75 | 0 |
| Miami | 446 | 446 | 446 |
| Razem | 503 | 526 | 446 |

Znaleziono 1690 wjazdów i 1703 wyjazdy. W 1644 przypadkach wyjazd nastąpił na kolejnym okrążeniu tego samego kierowcy, po czasie wjazdu. Poniższe rozłączne grupy opisują sygnały w danych przed filtrowaniem.

| Sygnały w parze wjazd–wyjazd | Liczba | Propozycja v0.1 |
|---|---:|---|
| Dwie różne znane mieszanki | 1165 | wymiana |
| Ta sama znana mieszanka, wyższy numer stintu, niższy wiek | 301 | wymiana |
| Ta sama mieszanka, wyższy numer stintu bez wykazanego spadku wieku | 156 | nieznane |
| Ta sama mieszanka, ten sam stint, wiek rośnie o 1 | 14 | brak wykrytej wymiany |
| Brak informacji o mieszance po co najmniej jednej stronie | 8 | nieznane |

Do ręcznej kontroli pozostają 46 wjazdów i 59 wyjazdów bez pary oraz 13 przejść między różnymi mieszankami bez standardowej pary. Kategorie te mogą na siebie zachodzić. **Liczby zdarzeń nie są liczebnościami klas.** Jeden zjazd może oznaczyć do trzech wcześniejszych okrążeń, część okien odpada.

## Co można wykorzystać z repozytorium

| Ścieżka od katalogu repo | Stan | Decyzja |
|---|---|---|
| `notebooks/Analiza korelacji parametrow F1 - pelna.ipynb` oraz `Raport/` | Austria i Baku, notebook 2,64 MB, HTML i 27 PNG łącznie 13,21 MB | `reuse` parser i agregacje. `recompute` statystyki zależne od etykiety, filtrów lub splitu |
| `notebooks/Analiza korelacji parametrow F1 - Emilia Romagna i Dutch.ipynb`, `raporty/emilia/` | Notebook 2,77 MB, pięć wykresów 1,52 MB i opis | `reuse` odczyt tif1 i metody analiz. Lokalnie brak ich tabel telemetrii |
| Oryginał w `notebooks/` i dwie wersje w `notebooks/archiwum/` | Trzy notebooki, łącznie 2,82 MB | `reuse` jako materiał porównawczy |
| [PR #17](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/pull/17), commit `f4eb30d` | Raport Katar i Las Vegas 17,74 MB, raport strategii 852 kB, cztery skrypty 36 kB. Osobna gałąź | `reuse` odczyt i przykłady. `recompute` etykiety dla nowego zadania |

Dotychczasowe notebooki korzystają ze wspólnego cache według skrótu nazwy GP. Przy łączeniu źródeł trzeba rozdzielić sezon, wyścig, wersję i źródło. Pliki zbiorcze o stałych nazwach w jednym katalogu mogą nadpisać poprzedni raport. [Kontrakt](data_contract.md) opisuje proponowane partycje i manifest.

## Jak odtworzyć kontrolę

Z katalogu repozytorium w środowisku z pandas i pyarrow uruchom poniższe polecenie. [Skrypt](audit_cache.py) czyta istniejące pliki bez dostępu do sieci. Sprawdza tabele Race z dwóch sezonów, pary pit stopów i zgodność tabel z Kataru i Las Vegas. Zestawienie pozostałych zasobów powyżej pochodzi z osobnej inwentaryzacji.

```bash
F1_ROOT=./F1-Research python docs/audit_cache.py
```

Oczekiwany zakres tej kopii to 48 tabel Race, 53 298 okrążeń, 1644 pary i po 886 oraz 1067 dopasowań. Inna liczba plików wskazuje na inny zakres lokalnego cache. Sposób udostępnienia próbki i ostateczny podział pozostają otwarte w #3 i #6.
