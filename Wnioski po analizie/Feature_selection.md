# Wyznaczanie minimalnego zbioru cech (Feature Selection)

← [Wnioski](Wnioski.md) · [Analiza danych](Analiza_danych.md) · [Hipotezy i model](Hipotezy_i_model.md)

**Cel modelu:** czy kierowca powinien zmienić opony, czyli etykieta `PitNextLap` = kierowca zjedzie do boksu na koniec **następnego** okrążenia.
**Wiersz danych:** jedno okrążenie jednego kierowcy. Cechy pochodzą wyłącznie z danych znanych **na koniec bieżącego okrążenia** (bez wycieku informacji z in-lapa).
**Dane:** **wszystkie rozegrane wyścigi sezonu 2025**. Brakujące wyścigi notebook pobiera sam przez `tif1`, tym samym kodem i do tego samego cache co pozostałe notebooki. Pomijamy:
- wyścigi deszczowe (opony INTER/WET), bo tam zjazdy wynikają z pogody,
- Monaco, bo w 2025 obowiązywały tam 2 pit stopy, więc zjazdy wynikają z regulaminu.

Same 4 wcześniej analizowane wyścigi dają ok. 131 zjazdów; cały sezon to kilkaset.

> **Uwaga:** klasa pozytywna jest bardzo rzadka (IR ok. 33–45), a część zjazdów wynika z SC/VSC i decyzji rywali ([Hipotezy_i_model.md](Hipotezy_i_model.md), hipoteza 2). Dlatego:
> - metryka: **PR-AUC (average precision)**, a nie accuracy. Punkt odniesienia = odsetek okrążeń z pit stopem,
> - walidacja **po wyścigach**: okrążenia jednego wyścigu są w całości w treningu albo w teście. Przy ≤ 6 wyścigach każdy wyścig jest testem osobno, przy więcej: `GroupKFold` z 5 grupami. Losowy podział zawyża wyniki, bo okrążenia z jednego wyścigu są do siebie podobne.

---

## 0. Przygotowanie zbioru kandydatów

**Wykluczone (z podaniem powodu):**
- wyciek z przyszłości: `PitInTime`, `IsPitInLap` (zjazd w bieżącym okrążeniu), wszystko z następnego okrążenia,
- identyfikatory: `Driver`, `DriverNumber`, `Team`, `Event`,
- kopie innych kolumn: zegary sesji (= `LapNumber`), `Tel_Duration` (= `LapTime`), `WindDirection` (kąt).

**Wiersze:** bez in-lapów, bez 1. i ostatniego okrążenia wyścigu.

**Cechy pochodne (liczone tylko z przeszłości danego kierowcy):**
| cecha | znaczenie |
|---|---|
| `RaceProgress`, `LapsRemaining` | postęp wyścigu, liczba pozostałych okrążeń |
| `PaceDelta_stint` | czas okrążenia minus najlepsze czyste okrążenie w bieżącym stincie (degradacja) |
| `PaceDelta_roll3` | to samo, średnia z 3 ostatnich czystych okrążeń |
| `LapTimeNorm` | czas okrążenia / mediana czystych okrążeń wyścigu (porównywalny między torami) |
| `CompoundsUsed` | liczba różnych mieszanek użytych do tej pory (na suchym wymagane 2) |
| `Compound_*` | mieszanka (one-hot) |
| `UnderSC_VSC` | SC/VSC w bieżącym okrążeniu |

Pozostałe kandydatki: `TyreLife`, `Stint`, `Position`, `FreshTyre`, pogoda, pułapki prędkości, czasy sektorów, wszystkie agregaty telemetrii (`CornerMinSpeed_mean`, `LatAcc_absmean`, `DirtyAir_share`, `GapAhead_median_s`, …).

---

## Etap 1: redukcja bez modelu (usuwanie nadmiarowości)

Cel: usunąć cechy, które nic nie wnoszą albo powtarzają informację innych.

1. **Filtr jakości**
   - braki danych > 30% → usuwamy,
   - prawie stała wartość (np. `Rainfall` na suchych wyścigach) → usuwamy.
2. **Pary definicyjne** (z notebooka „pelna”): z każdej zostaje jedna cecha.
   - `LapTime` = suma sektorów,
   - `RaceProgress` ≈ `LapNumber`,
   - `Speed_max` ↔ `SpeedST`, `DRS_share` ↔ `DirtyAir_share` ↔ `GapAhead_median_s`,
   - {`LatAcc_absmean`, `LatAcc_p95`, `LatLoad`}, {`Throttle_mean`, `FullThrottle_share`, `Coast_share`}, {`Brake_share`, `Brake_events`}.
3. **Klastry korelacji**
   - ρ Spearmana liczony osobno dla każdego wyścigu, odległość = 1 − mediana |ρ| z wyścigów,
   - klasteryzacja hierarchiczna (average linkage), cięcie przy |ρ| ≥ 0,8,
   - z każdego klastra jeden przedstawiciel: ten o największej informacji o celu (mutual information z `PitNextLap`), a przy remisie łatwiejszy do interpretacji.
   - Spodziewane klastry z dotychczasowej analizy:
     - {`Speed_mean`, `CornerMinSpeed_mean`, `LatAcc_absmean`, `LatLoad`} (tempo w zakrętach),
     - {`SpeedST`, `Speed_max`, `DRS_share`},
     - {`LapNumber`, `RaceProgress`, `LapsRemaining`, `TrackTemp`, `Pressure`} (upływ wyścigu; pogoda zależy od toru).
4. **VIF:** iteracyjnie usuwamy cechę o największym VIF, aż wszystkie mają VIF < 10 (formalny dowód braku współliniowości).
5. **Sprawdzenie między torami:** czy klastry wychodzą podobne na Austrii/Baku i Emilii/Dutch.

**Wynik etapu 1:** ok. 15–25 nienadmiarowych cech + dendrogram + tabela VIF przed i po.

---

## Etap 2: wybór minimalnego zbioru pod cel `PitNextLap`

Na cechach z etapu 1, zawsze z walidacją po wyścigach:

1. **Filtr (ranking jednej cechy):** mutual information i korelacja punktowo-dwuseryjna z `PitNextLap`, osobno dla każdego wyścigu.
2. **Embedded:**
   - regresja logistyczna z karą L1 (`class_weight='balanced'`): które współczynniki zostają ≠ 0 przy rosnącej karze,
   - gradient boosting (`HistGradientBoostingClassifier`) + **permutation importance** na wyścigu odłożonym do testu.
3. **Wrapper:** forward selection (dodajemy po jednej cesze tę, która najbardziej podnosi PR-AUC w CV). Wynik to krzywa „liczba cech → PR-AUC (średnia ± odch. std.)”.
4. **Wybór minimum, reguła 1-SE:** najmniejsza liczba cech, której PR-AUC mieści się w 1 odchyleniu standardowym od najlepszego wyniku.
5. **Stabilność:** stability selection (L1 na 100 próbach bootstrap) daje odsetek prób, w których cecha została wybrana. Do zbioru minimalnego wchodzą cechy wybierane stabilnie (np. ≥ 60%) i potwierdzone przez forward selection.
6. **Sprawdzenie końcowe** (PR-AUC i ROC-AUC na każdym wyścigu, z modelu, który go nie widział):
   - punkt odniesienia: sam `TyreLife`,
   - wszystkie cechy z etapu 1,
   - **minimalny zbiór**.

   Jeśli minimalny zbiór nie jest istotnie gorszy od wszystkich cech, to jest wynik.
   - Opcjonalnie (`NESTED_CHECK=True`): selekcja zagnieżdżona (wybór cech tylko na wyścigach treningowych, test na odłożonych), żeby wynik nie był zawyżony przez to, że cechy wybraliśmy na tych samych danych.

**Wynik etapu 2:**
- krzywa liczba cech → PR-AUC z zaznaczonym minimum,
- tabela zgodności metod (MI / L1 / permutation / forward / stabilność),
- końcowa lista cech z jednozdaniowym uzasadnieniem każdej.

---

## Czego się spodziewamy (do weryfikacji)

- `TyreLife` (najpewniej razem z mieszanką), `RaceProgress`/`LapsRemaining`, `CompoundsUsed`, `UnderSC_VSC`, wskaźnik degradacji (`PaceDelta_*` albo prędkość w zakrętach).
- Jeśli PR-AUC zostanie blisko punktu odniesienia, wniosek brzmi: „z danych o samym aucie nie da się przewidzieć zjazdu, bo decyduje strategia”. To też poprawny wynik. Wtedy można wrócić do celu pośredniego, czyli **modelu tempa/degradacji** (cel `LapTime`), opisanego w [Hipotezy_i_model.md](Hipotezy_i_model.md).

## Pliki
- notebook: [`notebooks/Feature selection - pit stop.ipynb`](../notebooks/Feature%20selection%20-%20pit%20stop.ipynb) (Colab; pierwsze uruchomienie pobiera sezon, ok. 20 min),
- wyniki: `MyDrive/F1-Research/reports_feature_selection/` (PNG + CSV + `minimal_feature_set.json`, na końcu ZIP),
- wnioski: ten plik, sekcja „Wyniki” po uruchomieniu.

## Wyniki
*Do uzupełnienia po uruchomieniu notebooka (lista punktów w jego ostatniej sekcji).*
