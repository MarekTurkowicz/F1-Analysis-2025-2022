# Kontrakt danych v0.1

Propozycja dla [F1-00](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/18). Ustala wspólną postać tabel na potrzeby implementacji. Ścieżki wynikowe i moduły opisane poniżej są planowane. Istniejące wejścia opisuje [audyt](data_inventory.md).

## Jeden wiersz i jeden zegar

Klucz obserwacji to `(RaceId, DriverId, LapNumber)`. Prognozę liczymy po ukończeniu okrążenia `t`, gdy znane są jego czas i dostępne pomiary. Wartości później skorygowane przez sędziów lub opublikowane z opóźnieniem wymagają potwierdzenia dostępności. To eksperyment retrospektywny.

| Pole | Typ i jednostka | Sposób użycia |
|---|---|---|
| `Year`, `Event`, `Session` | liczba całkowita, tekst, tekst | Tylko sesja Race. Nazwę wydarzenia zachowujemy w oryginale |
| `RaceId`, `DriverId` | tekst | `2025/Qatar Grand Prix` i np. `VER`. Identyfikatory służą do łączenia i grupowania |
| `LapNumber` | liczba całkowita od 1 | Konwersja z float tylko dla wartości całkowitych. Powtórzenie klucza zatrzymuje partię |
| `LapTime`, `Sector1Time` … `Sector3Time` | sekundy, liczby rzeczywiste | Tylko ukończone okrążenia. Brak czasu nie oznacza zera |
| `Compound`, `TyreLife` | tekst, wiek w okrążeniach | Zachowujemy faktyczny wiek używanego kompletu. Puste ciągi, None i UNKNOWN oznaczają brak |
| `Stint`, `PitInTime`, `PitOutTime` | numer, dwa czasy w sekundach od początku sesji | Do rekonstrukcji zdarzeń i kontroli. Pusty czas wjazdu jest typowy poza boksem |
| `TrackStatus`, `Rainfall` | ciąg kodów, wartość logiczna | Status `124` obejmuje SC. Nie konwertujemy ciągu statusów na pojedynczy kod liczbowy |
| `TrackTemp`, `AirTemp`, `WeatherTime` | °C, °C, sekundy od początku sesji | Ostatni pomiar dostępny do końca t. Porównaj WeatherTime z czasem końca okrążenia w tej samej sesji |
| `CornerMinSpeed_mean` | km/h, opcjonalne | Średnia minimów prędkości w zakrętach. Brak telemetrii pozostaje pusty |
| `StintId`, `SegmentId` | tekst, możliwy brak | W obrębie wyścigu i kierowcy identyfikujemy początek kompletu i początek ciągłej historii |
| `Eligible`, `ExclusionReason` | wartość logiczna i tekst | Kwalifikacja na podstawie informacji do t. Przyczyna wyłączenia służy do audytu |
| `ChangeEvent`, `ChangeNext3` | 0, 1 lub brak | Zdarzenie na danym okrążeniu oraz [etykieta na trzy kolejne](problem_and_hypotheses.md). Poza macierzą cech |

## Kolejność obliczeń

1. **Dane.** Zachowaj wszystkie okrążenia, także wjazdy, wyjazdy i neutralizacje. Uzupełnij sezon agregatów z metadanych. Połącz telemetrię lewostronnie po pełnym kluczu z kontrolą relacji 1 do 1. Raportuj braki, nadmiarowe klucze i liczbę wierszy przed i po połączeniu.
2. **Etykiety.** Z pełnej chronologii utwórz osobną tabelę zdarzeń i etykiet. Oznacz przyczyny niepewności. Nie przesuwaj okna po skasowaniu okrążeń.
3. **Stinty.** Po potwierdzonej zmianie na j nowy komplet zaczyna się na j+1. Identyfikator zawiera wyścig, kierowcę i numer pierwszego zaobserwowanego okrążenia kompletu. Przy niepewnej granicy oznacz niepewność i przerwij historię. Sam wzrost `Stint` nie wystarcza do potwierdzenia wymiany.
4. **Segmenty.** Do prognozy wybieraj okrążenia po pierwszym, z dokładnie `TrackStatus == "1"`, bez wjazdu i wyjazdu, z dodatnim czasem i znaną mieszanką oraz wiekiem. Status 2, 4, 5, 6, 7 lub brak statusu przerywa segment. Po przerwie, restarcie, zmianie kompletu, zmianie `Rainfall` lub luce w numeracji pierwszy poprawny wiersz zaczyna nowy segment. Nie łącz historii przez nieznany stan deszczu. Początek segmentu to numer pierwszego poprawnego okrążenia w grupie wyścig–kierowca. Stint może obejmować kilka segmentów.
5. **Cechy.** Obliczaj historię w kolejności rosnącej wewnątrz segmentu. Trend to nachylenie prostej dopasowanej do dwóch lub trzech ostatnich czasów względem numeru okrążenia, z t włącznie. Po przerwie trend pozostaje pusty do następnego pomiaru. Zmiana prędkości to różnica t minus t−1. Postęp licz względem planowanego dystansu znanego przed startem. Jeśli go brakuje, użyj samego numeru okrążenia.
6. **Przekazanie do ML.** Dołącz etykiety po kluczu. Wiersze uczące muszą spełniać `Eligible` i mieć znane `ChangeNext3`. Przy predykcji wystarczy `Eligible`. Zwróć osobno cechy `X`, etykiety `y`, grupy `RaceId` i klucze w tej samej kolejności.

## Co blokujemy w cechach

- Przyszłe okrążenia, długość zakończonego stintu, czas do zjazdu, mieszankę po zmianie, pozycję końcową i faktyczną liczbę okrążeń całego wyścigu.
- Zdarzenia, przyszłe statusy, flagi niepewności etykiety, identyfikatory podziału, czasy wjazdu i wyjazdu. Dla pierwszego modelu pomijamy też flagi `Deleted`, `IsAccurate` oraz `IsPersonalBest`.
- Centrowane okna, uzupełnianie braków z przyszłości i normalizację względem średniej całego wyścigu. Transformacje dopasowywane do danych należą do treningowej części każdego foldu.

**Test chronologii.** Zmień wartości lub usuń rekordy po t. Cechy i kwalifikacja w t muszą pozostać takie same. Etykieta może się zmienić.

## Co przekazują sobie etapy

| Etap | Wynik do odbioru | Co można sprawdzić od razu |
|---|---|---|
| Dane #5 | Tabela okrążeń Parquet i manifest na wyścig | Unikalność klucza, sekundy, pokrycie telemetrii |
| Etykiety #6 | Tabela po tym samym kluczu i `splits.json` | Wjazd na granicy okna, brak pełnego horyzontu, rozłączność grup |
| EDA #7 i preprocessing #9 | Wnioski dla części rozwojowej, lista cech i transformator z `fit/transform` | Brak odczytu przyszłości, obsługa nowej kategorii |
| Selekcja #10 i trening #11 | Wariant bez selekcji, selektor, estymator i predykcje walidacyjne | Te same wiersze, podziały i nazwy cech |
| Ewaluacja #13 | Zapisany pipeline, schemat wejścia i predykcje | Zgodność wyników przed i po wczytaniu |

Proponowany katalog wyników to `$F1_ROOT/artifacts/<wersja>/<etap>/<rok>/<slug_wyścigu>/`. Mapowanie nazwy na slug musi być jednoznaczne. Manifest zapisuje źródło, wersję schematu i parsera, sumy kontrolne wejść, wersję kodu, konfigurację, seed, liczbę wierszy, status i pliki wynikowe. Ponowne użycie wymaga zgodności wejść, kodu i konfiguracji oraz kompletnych wyników ze statusem sukcesu. Wynik częściowy pozostaje poza zbiorem gotowych partii.
