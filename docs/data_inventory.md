# Audyt lokalnych danych F1

**Stan 22.12.2026 · baza repozytorium `fb77b2a` · [F1-02](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/3)**

**Uzupełnienie 30.12.2026 · commit `b1e58a3`.** Doszły: [katalog plików w repozytorium](#katalog-plików-w-repozytorium), [osiem analizowanych wyścigów](#osiem-analizowanych-wyścigów-2025), [nadpisywane pliki](#które-pliki-się-nadpisują) i [stan na Google Drive](#stan-na-google-drive) (niezweryfikowany). W audycie lokalnego cache z 22.12 poprawiliśmy tylko wiersze o etykietach i PR #17, bo te gałęzie są już w `main`. Liczby zostały. Audyt dotyczy komputera autora. W tej kopii repo nie ma folderu `F1-Research`, więc jego liczb nie sprawdziliśmy ponownie.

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
| Etykiety trzyokrążeniowe, segmenty i podziały grupowe | 22.12 brak gotowej wersji. Od 24.12 kod jest w `main` (PR #21, etapy `labels` i `dataset`). Gotowych tabel nie ma w repo | `recompute` runnerem. Reguły i podział czekają na zatwierdzenie w #6 |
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
| `Raport/Katar_LasVegas/`, `Raport/strategia_pitstop/`, `notebooks/strategia_pitstop/` | Raport Katar i Las Vegas 17,74 MB, raport strategii 852 kB, cztery skrypty 36 kB. [PR #17](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/pull/17) połączony z `main` 22.12.2026 | `reuse` odczyt i przykłady. `recompute` etykiety dla nowego zadania |
| `raporty/konrad/` | Miami i Singapur, opis i sześć wykresów, 1,63 MB. [PR #23](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/pull/23) połączony z `main` 30.12.2026 | `reuse` opis. Właściwego notebooka brakuje, szczegóły w katalogu niżej |

Dotychczasowe notebooki korzystają ze wspólnego cache według skrótu nazwy GP. Przy łączeniu źródeł trzeba rozdzielić sezon, wyścig, wersję i źródło. Pliki zbiorcze o stałych nazwach w jednym katalogu mogą nadpisać poprzedni raport. [Kontrakt](data_contract.md) opisuje proponowane partycje i manifest.

## Katalog plików w repozytorium

Stan z commita `b1e58a3` (`main`, 30.12.2026). Rozmiary to rozmiary plików w git, 1 MB = 1 000 000 bajtów. Zmian z innych gałęzi i niezacommitowanych plików tu nie liczymy.

Decyzje: `reuse` = bierzemy tak, jak jest. `recompute` = trzeba policzyć od nowa pod cel `ChangeNext3`. `missing` = pliku nie ma w repo.

### Notebooki

| Ścieżka | Wyścigi (2025) | Rozmiar | Stan | Decyzja i powód |
|---|---|---:|---|---|
| `notebooks/Analiza korelacji parametrow F1 - pelna.ipynb` | Austria, Azerbejdżan | 2,63 MB | Ma zapisane wyniki, bez błędów. Parser v2, źródło RAW | `reuse` parser i cechy telemetrii. `recompute` korelacje, jeśli zmieni się filtr okrążeń |
| `notebooks/Analiza korelacji parametrow F1 - Emilia Romagna i Dutch.ipynb` | Emilia-Romania, Holandia | 2,77 MB | Ma zapisane wyniki, bez błędów. Parser v2, `tif1` 0.9.0 | `reuse` odczyt przez `tif1`. `recompute` jak wyżej |
| `notebooks/Analiza korelacji parametrow F1 - Maiami i Singapore.ipynb` | **Emilia-Romania, Holandia** (nazwa pliku mówi co innego) | 2,77 MB | **Kopia notebooka Emilia/Dutch, bajt w bajt.** Nie ma w niej ani kodu, ani wyników Miami i Singapuru | `missing`. Konrad powinien wgrać właściwy notebook |
| Notebook Kataru i Las Vegas | Katar, Las Vegas | brak pliku | W repo jest tylko raport HTML i wykresy | `missing`. Raport podaje, że użyto tego samego kodu co dla Austrii i Baku |
| `notebooks/Austrian and Azerbaijan Grand Prix parameters corelations.ipynb` | Austria, Azerbejdżan | 1,39 MB | Pierwszy notebook, ma wyniki. Cechy telemetrii wyłączone (`FETCH_TELEMETRY=False`) | `reuse` tylko do porównań |
| `notebooks/archiwum/Austrian and Azerbaijan … (v1).ipynb` | Austria, Azerbejdżan | 1,39 MB | Identyczny z plikiem wyżej | `reuse` tylko jako archiwum |
| `notebooks/archiwum/Opony i pit stopy - hipoteza (v2).ipynb` | Austria, Azerbejdżan | 48 kB | Sam kod, bez wyników | `reuse` pomysły na wykresy. `recompute` wyniki, bo cel to `PitNextLap`, a nie `ChangeNext3` |
| `notebooks/run_pipeline.ipynb` | zależnie od konfiguracji | 9 kB | Uruchamia runner, bez wyników | `reuse` |
| `notebooks/predict.ipynb` | zależnie od modelu | 4 kB | Predykcja z zapisanego modelu, bez wyników | `reuse` |
| `notebooks/Feature selection - pit stop.ipynb` i `Wnioski po analizie/Feature_selection.md` | plan: sezon 2025 bez Monako i mokrych | 55 kB i 7 kB | **Nie ma ich w `main`.** Są w lokalnej gałęzi `feature-selection`. Notebook bez wyników | `missing` w `main`. Po decyzji zespołu `recompute`, bo cel to `PitNextLap` |

### Raporty i wnioski

| Ścieżka | Wyścigi (2025) | Rozmiar | Stan | Decyzja i powód |
|---|---|---:|---|---|
| `Raport/raport_analizy_F1.html` i 17 PNG obok | Austria, Azerbejdżan | 11,28 MB | HTML i wykresy, bez CSV | `reuse` do opisu danych. `recompute` wszystko, co zależy od etykiety |
| `Raport/hipoteza_opony/` | Austria, Azerbejdżan | 1,93 MB | 10 PNG | `reuse` jako ilustracja. Nie jako wynik dla nowego celu |
| `Raport/Katar_LasVegas/` | Katar, Las Vegas | 17,74 MB | HTML i 27 PNG (w tym 10 w `hipoteza_opony/`). Połączone w PR #17 | jak dla Austrii i Azerbejdżanu |
| `Raport/strategia_pitstop/` | 20 suchych wyścigów 2025, dane z 2024 jako wiedza sprzed wyścigu | 852 kB | README i 5 PNG. Połączone w PR #17. Bez Miami, Australii, Wielkiej Brytanii i Belgii | `reuse` wnioski o liczbie zjazdów. To inne pytanie niż `ChangeNext3` |
| `raporty/emilia/` | Emilia-Romania, Holandia | 1,52 MB | README i 5 PNG | `reuse` |
| `raporty/konrad/` | Miami, Singapur | 1,63 MB | README i 6 PNG. Połączone w PR #23. Link do notebooka nie działa | `reuse` opis i wykresy. Liczb nie da się odtworzyć z repo |
| `Wnioski po analizie/` | Austria, Azerbejdżan | 129 kB | 3 pliki MD i 1 PNG | `reuse` |
| Tabele CSV z notebooków (np. `pair_ranking.csv`, `overview.csv`) | wszystkie pary | brak plików | Kod je zapisuje, ale `.gitignore` pomija `*.csv` | `missing` w repo. Szukać na Drive albo policzyć ponownie |

W katalogu nie ma kodu, który tworzy `raport_analizy_F1.html` ani wykresy `missing_matrix`, `outliers_boxplots`, `categorical_bars`, `crosstab_team_compound`, `race_lines` i `violin_box_laptime`. Szukaliśmy ich nazw we wszystkich notebookach i skryptach. Tych plików nie odtworzymy samym uruchomieniem notebooków z repo.

### Kod i dokumentacja

| Ścieżka | Zakres | Rozmiar | Stan | Decyzja i powód |
|---|---|---:|---|---|
| `run_pipeline.py`, `src/f1_analysis/` | wyścigi z pliku konfiguracji | 46 kB | Etapy `laps`, `summary`, `labels`, `dataset`, `train` | `reuse`. Zapisuje wyniki osobno dla każdego wyścigu |
| `config/pilot.toml` | Austria, Azerbejdżan, Katar, Las Vegas | 405 B | Brakuje 4 z 8 analizowanych wyścigów | `reuse`. Rozszerzenie w #5 |
| `config/demo.toml`, `config/synthetic.toml` | dane sztuczne | 480 B | Do testu instalacji | `reuse` |
| `notebooks/strategia_pitstop/` | sezony 2024 i 2025 | 36 kB | 4 skrypty: pobieranie, model, walidacja, wykresy | `reuse` skrypt pobierania. Zapisuje osobny plik na wyścig |
| `tests/` | dane sztuczne | 30 kB | 5 plików | `reuse`. W tym audycie testów nie uruchamialiśmy |
| `docs/audit_cache.py` | 2024 i 2025 | 5 kB | Tylko czyta lokalny cache | `reuse` |
| `docs/` (pozostałe pliki) | – | 76 kB | Kontrakt, etykiety, walidacja, runner, ML, skrót PDF | `reuse` |
| Dane: parquet, JSON, modele | – | brak plików | `.gitignore` pomija `F1-Research/`, `*.parquet` i `*.joblib` | `missing` w repo. Celowo |

## Osiem analizowanych wyścigów 2025

Liczby są przepisane z zapisanych wyników i raportów w repo. Nie liczyliśmy ich ponownie z danych.

| Wyścig | Okrążenia | Czyste okrążenia | Pit stopy | Okrążenia SC/VSC | Telemetria | Źródło liczb |
|---|---:|---:|---:|---:|---|---|
| Austria | 1127 | 984 | 33 | 54 | 1127 z 1127 | notebook „pelna” |
| Azerbejdżan | 968 | 791 | 21 | 77 | 968 z 968 | notebook „pelna” |
| Emilia-Romania | 1207 | 939 | 37 | 207 | 1207 z 1207 | notebook Emilia/Dutch, `raporty/emilia/README.md` |
| Holandia | 1364 | 998 | 40 | 277 | 1364 z 1364 | notebook Emilia/Dutch, `raporty/emilia/README.md` |
| Miami | 1005 | 856 | 19 | 104 | 100% według opisu | tylko `raporty/konrad/readme.md` |
| Singapur | 1229 | 1105 | 23 | 0 | 100% według opisu | tylko `raporty/konrad/readme.md` |
| Katar | 1067 | 904 | 44 | 77 | 100% według raportu | `Raport/Katar_LasVegas/raport_analizy_F1.html` |
| Las Vegas | 886 | 760 | 25 | 73 | 100% według raportu | `Raport/Katar_LasVegas/raport_analizy_F1.html` |
| **Razem** | **8853** | **7337** | **242** | **869** | | suma wierszy |

Jak czytać kolumny:

- **Pit stopy** to okrążenia z wypełnionym `PitInTime`, czyli wjazdy do boksu. To nie to samo co potwierdzona wymiana opon. Pilotaż w [development.md](development.md) podaje mniej wymian: Austria 32, Azerbejdżan 20, Las Vegas 23, Katar 40. Dla pozostałych czterech wyścigów: brak danych.
- **Okrążenia SC/VSC** to okrążenia z kodem 4, 5, 6 lub 7 w `TrackStatus`. Kod 5 to czerwona flaga, więc ona też tu wpada.
- **Czyste okrążenia** to filtr z notebooków. `Eligible` z kontraktu ma inne reguły, więc liczby będą inne.

### Znane problemy danych

| Wyścig | Problem | Co robimy |
|---|---|---|
| Austria | Jedno okrążenie ma średni gaz poza zakresem 0–100% | Sprawdzić przed użyciem `Throttle_mean` |
| Azerbejdżan | Nikt nie jechał na SOFT. `AirTemp` ma tylko 3 różne wartości i wypadła z analizy | Nie wyciągać stąd wniosków o SOFT |
| Emilia-Romania | Brakuje 1,8% czasów sektora 1 i 3,2% `SpeedFL` | Zostawić puste, nie wpisywać zera |
| Holandia | Brakuje 1,6% czasów sektora 1 i 3,1% `SpeedFL`. Najwięcej okrążeń SC/VSC z całej ósemki | Jak wyżej |
| Miami | **Brakuje mieszanki, wieku opon i stintu na 446 z 1005 okrążeń (44,4%)** | Etykiety będą niepełne. Najpierw szukać braków w innym źródle, potem decydować o użyciu |
| Singapur | Zero okrążeń SC/VSC. Braków `TyreLife` i `Stint` nie ma | Można użyć. Nie nadaje się do badania zjazdów pod SC |
| Katar | Limit 25 okrążeń na komplet opon. Część zjazdów wynika z przepisu, a nie ze zużycia | Oznaczyć ten wyścig przy ocenie modelu |
| Las Vegas | `SpeedI2` puste na 100% okrążeń. SOFT tylko na 2 okrążeniach | Nie używać `SpeedI2` jako wspólnej cechy |

### Jakie atrybuty są dostępne

- Jeden wiersz to jedno okrążenie jednego kierowcy. Tabela po połączeniu ma 58 kolumn (zapisane wyniki notebooków „pelna” i Emilia/Dutch).
- Grupy: czasy okrążenia i sektorów, pułapki prędkości, opony i stint, pozycja, pogoda, agregaty telemetrii.
- Wersja parsera w zapisanych wynikach to 2 dla Austrii, Azerbejdżanu, Emilii i Holandii. Dla Kataru i Las Vegas wersję 2 podaje audyt lokalny wyżej. Dla Miami i Singapuru: brak danych.

## Które pliki się nadpisują

Sprawdziliśmy ścieżki zapisu w kodzie. `F1_ROOT` na Colabie to `MyDrive/F1-Research`. Każda osoba ma własny „Mój dysk”, więc nadpisanie grozi na jednym koncie albo we wspólnym folderze.

| Wspólna ścieżka | Kto tam pisze | Co się dzieje |
|---|---|---|
| `cache/2025/analysis_dataset.parquet` | „pelna”, Emilia/Dutch, kopia „Maiami”, archiwum v2 | **Zostaje tylko ostatnia para wyścigów.** Nazwa pliku nie mówi która |
| `reports_emilia_dutch/` i `reports_emilia_dutch.zip` | Emilia/Dutch i kopia „Maiami” | Oba mają ten sam kod. Jeśli ktoś zmieni w kopii tylko listę wyścigów, nadpisze wykresy Emilii i Holandii |
| `reports/` i `reports.zip` | „pelna”, pierwszy notebook, v1, archiwum v2 | „pelna” i v2 zapisują te same nazwy `overview.csv` i `<tor>_clustermap.png`. ZIP pakuje cały folder, więc miesza wyniki |
| Zbiorcze pliki w folderze raportu, np. `pair_ranking.csv`, `top_pairs_dotplot.png` | każdy notebook korelacji | Nazwa nie zawiera wyścigu. Druga para w tym samym folderze kasuje pierwszą |
| `cache/2025/<tor>_{laps,lapfeat,corners,samples}.parquet`, `<tor>_meta.json` | wszystkie notebooki z parserem v2 | Osobny plik na wyścig, więc wyścigi się nie mieszają. Ale RAW i `tif1` mają te same nazwy, a kod sprawdza tylko wersję parsera, nie źródło |
| `raw/2025/<wyścig>/Race/`, `processed/`, `source_manifest.json` | pierwszy notebook i v1 | Folder RAW jest kasowany i kopiowany od nowa przy każdym uruchomieniu z `DOWNLOAD_RAW=True` |
| `Raport/` w repo | rozpakowany `reports.zip` | README każe rozpakować ZIP do `Raport/`. Inna para wyścigów nadpisze wykresy Austrii i Baku |
| `cache/tif1/walidacja_state.pkl` i folder wyników podany w poleceniu | `walidacja.py`, `wykresy.py` | Stałe nazwy. Nowe uruchomienie zastępuje poprzednie |
| `artifacts/<wersja>/…` | runner | Wyścigi mają osobne foldery. Zbiorcze `dataset/`, `splits/`, `cv/`, `metrics/`, `train/` są jedne na wersję. Nie ma blokady przy pracy dwóch osób naraz |

Uwaga na nazwy. `cache/2025/` używa pierwszego słowa (`las`, `emilia`), a `cache/tif1/` pełnej nazwy (`las_vegas`, `emilia_romagna`). W nowych ścieżkach używamy pełnej nazwy.

### Proponowane ścieżki dla każdego wyścigu

To propozycja zgodna z [kontraktem danych](data_contract.md). Pierwszy wiersz już działa w runnerze. Pozostałe trzeba wdrożyć.

| Co zapisujemy | Ścieżka od `F1_ROOT` | Stan |
|---|---|---|
| Wyniki etapów dla wyścigu | `artifacts/<wersja>/<etap>/<rok>/<slug>/` + `manifest.json` | działa w runnerze |
| Agregaty telemetrii | `cache/<rok>/<prefiks>_lapfeat.parquet` + `_meta.json` ze źródłem i wersją parsera. Bez nadpisywania poprawnych plików, sumy kontrolne w `datasets/<wersja>/manifest.json` | `fetch_data.py` ([opis](feature_catalog.md)) |
| Tabela z notebooka korelacji | `artifacts/<wersja>/analysis/<rok>/<slug>/analysis_dataset.parquet` | propozycja |
| Raport jednego wyścigu | `reports/<rok>/<slug>/` | propozycja |
| Porównanie dwóch wyścigów | `reports/<rok>/<slug1>__<slug2>/` | propozycja |

Slugi ośmiu wyścigów: `austrian`, `azerbaijan`, `emilia_romagna`, `dutch`, `miami`, `singapore`, `qatar`, `las_vegas`.

Zasady: stary cache tylko czytamy. Nowy zestaw danych lub reguł dostaje nową `<wersja>`. Dwie osoby nie liczą jednocześnie tej samej wersji.

## Stan na Google Drive

**NIEZWERYFIKOWANY.** Nikt jeszcze nie sprawdził w tym audycie, co leży na Drive. Uzupełnimy tę sekcję wynikiem notebooka Colab, który wypisze pliki i rozmiary.

Tabela pokazuje, czego szukać. Druga kolumna mówi tylko, skąd znamy ścieżkę. To nie jest dowód, że plik dziś istnieje.

| Ścieżka w `MyDrive/F1-Research/` | Skąd znamy ścieżkę | Stan na Drive | Rozmiar |
|---|---|---|---|
| `cache/2025/austrian_*`, `azerbaijan_*` | zapisane wyniki notebooka „pelna” | niezweryfikowane | do uzupełnienia |
| `cache/2025/emilia_*`, `dutch_*` | zapisane wyniki notebooka Emilia/Dutch | niezweryfikowane | do uzupełnienia |
| `cache/2025/miami_*`, `singapore_*` | nazwy wynikają z reguły w kodzie. Brak zapisanego uruchomienia w repo | niezweryfikowane | do uzupełnienia |
| `cache/2025/qatar_*`, `las_*` | audyt lokalny wyżej. Dotyczy innego komputera, nie Drive | niezweryfikowane | do uzupełnienia |
| `cache/2025/analysis_dataset.parquet` | zapisane wyniki obu notebooków. Sprawdzić, które wyścigi są w środku | niezweryfikowane | do uzupełnienia |
| `cache/tif1/` | skrypt `pobierz_dane_tif1.py` | niezweryfikowane | do uzupełnienia |
| `reports/`, `reports_emilia_dutch/` i ich ZIP-y | zapisane wyniki obu notebooków | niezweryfikowane | do uzupełnienia |
| `raw/2025/`, `processed/`, `source_manifest.json` | kod pierwszego notebooka | niezweryfikowane | do uzupełnienia |
| `artifacts/` | kod runnera | niezweryfikowane | do uzupełnienia |

Przy uzupełnianiu zapisz datę, konto Drive, nazwę i rozmiar pliku oraz `parser_version`, `source` i `n_laps` z `*_meta.json`. Dopiero wtedy wpisz `reuse` albo `missing`.

## Co zostało do zamknięcia #3

- Sprawdzić Drive i uzupełnić sekcję wyżej.
- Udostępnić Konradowi i Jakacowi małą próbkę. Propozycja z audytu lokalnego: Katar i Las Vegas. Dostęp zespołu do niej: niepotwierdzony.
- Ustalić podział wyścigów. Lista do rozmowy to osiem wyścigów z tabeli. Wszystkie były już analizowane, więc nadają się do pracy rozwojowej, a nie na niezależny test.
- Wgrać właściwy notebook Miami/Singapur i notebook Kataru/Las Vegas albo zapisać, że ich nie ma.

## Jak odtworzyć kontrolę

Z katalogu repozytorium w środowisku z pandas i pyarrow uruchom poniższe polecenie. [Skrypt](audit_cache.py) czyta istniejące pliki bez dostępu do sieci. Sprawdza tabele Race z dwóch sezonów, pary pit stopów i zgodność tabel z Kataru i Las Vegas. Zestawienie pozostałych zasobów powyżej pochodzi z osobnej inwentaryzacji.

```bash
F1_ROOT=./F1-Research python docs/audit_cache.py
```

Oczekiwany zakres tej kopii to 48 tabel Race, 53 298 okrążeń, 1644 pary i po 886 oraz 1067 dopasowań. Inna liczba plików wskazuje na inny zakres lokalnego cache. Sposób udostępnienia próbki i ostateczny podział pozostają otwarte w #3 i #6.
