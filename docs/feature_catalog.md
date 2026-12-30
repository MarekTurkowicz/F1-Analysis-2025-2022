# Zbiór do nauki: skąd się bierze i co zawiera

Zadanie [#5](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/5). Uruchamiasz [notebook](../notebooks/tyre_pipeline.ipynb) w Google Colab. Wyniki trafiają na Drive do `MyDrive/F1-Research`.

## Zakres

- **Wszystkie wyścigi (tylko Race), w których doszło do wymiany opon.** Domyślnie sezony 2019–2025. Nie odrzucamy wyścigów mokrych ani Monaco.
- Sezon 2018 pomijamy domyślnie. Miał inne nazwy mieszanek (np. HYPERSOFT), których reguły etykiet nie rozpoznają.
- **Cel wielkości: co najmniej 1 000 000 wartości** (wiersze × cechy, bez pustych pól). Notebook liczy to na końcu.
- Szacunek przed pobraniem: ok. 150 wyścigów, ok. 136 tys. wierszy i ok. 5 mln wartości. Podstawa to średnia z [audytu](data_inventory.md) (53 298 okrążeń w 48 wyścigach) i odsetek użytych wierszy z [pilotażu](development.md). Rzeczywiste liczby poda notebook.

## Pliki na Drive

| Plik w `F1-Research/` | Zawartość |
|---|---|
| `cache/tif1/{rok}_{wyścig}_race.parquet` | pełna chronologia okrążeń jednego wyścigu |
| `cache/{rok}/{prefiks}_lapfeat.parquet`, `_meta.json` | agregaty telemetrii, wspólne z notebookami analizy |
| `datasets/full-v1/coverage.csv` | jakość każdego wyścigu: wymiany, braki, telemetria, udział mokrych opon |
| `datasets/full-v1/manifest.json` | pliki z rozmiarem i sumą kontrolną, błędy, propozycja testu |
| `datasets/full-v1/config.toml` | konfiguracja runnera z wyścigami rozwojowymi |
| `artifacts/full-v1/table/table.parquet` | **gotowa tabela z wszystkimi cechami**, używana przez EDA i eksperymenty |
| `artifacts/full-v1/experiments/<nazwa>/results.csv` | ranking wariantów z walidacji |

## Cechy

Wszystkie są znane po ukończeniu okrążenia, dla którego robimy prognozę.

| Grupa | Kolumny | Jednostka |
|---|---|---|
| Opony i przebieg | `LapNumber`, `Compound`, `TyreLife`, `Position` | okrążenia, mieszanka, miejsce |
| Tempo | `LapTime`, `LapTimeTrend3`, `Sector1Time`–`Sector3Time` | s, s/okr. |
| Pułapki prędkości | `SpeedI1`, `SpeedI2`, `SpeedFL`, `SpeedST` | km/h |
| Pogoda | `AirTemp`, `TrackTemp`, `Humidity`, `Pressure`, `WindSpeed` | °C, %, hPa, m/s |
| Prędkość | `Speed_mean`, `Speed_max`, `Speed_p10`, `CornerMinSpeed_mean`, `CornerSpeedDelta` | km/h |
| Styl jazdy | `Throttle_mean`, `FullThrottle_share`, `Brake_share`, `Brake_events`, `Coast_share`, `GearShifts`, `RPM_mean` | %, udział czasu 0–1, liczba, obr./min |
| Przeciążenia | `LatAcc_absmean`, `LatAcc_p95`, `BrakeDecel_p05`, `TractionAcc_p95`, `LatLoad`, `LongLoad` | jednostki źródła |
| Ruch na torze | `DRS_share`, `DirtyAir_share`, `GapAhead_median_s` | udział czasu 0–1, s |

Obecne modele używają siedmiu cech z [ml.md](ml.md). Pozostałe czekają w zbiorze na selekcję cech ([#10](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/10)).

## Na co uważać

- **Test jest propozycją.** Odkładamy co trzeci wyścig 2025 spoza ośmiu opisanych w raportach korelacji. Zespół musi go zatwierdzić przed eksperymentami. [PR #17](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/pull/17) analizował strategię także w tych wyścigach.
- **Mokre wyścigi** mają zjazdy wywołane pogodą. Ich udział jest w kolumnie `wet_pct`.
- **Miami 2025** ma dużo braków w danych o oponach, więc część wierszy odpadnie.
- **Wartości bezwzględne** (czas, prędkość) zależą od toru. Przed modelowaniem trzeba je znormalizować ([#9](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/9)).
- Jeden wyścig na podział walidacyjny oznacza przy tym zbiorze ponad 100 treningów na model. Przed etapem `train` warto pogrupować wyścigi w kilka podziałów ([#11](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/11)).
