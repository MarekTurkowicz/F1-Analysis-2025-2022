# Walidacja rekomendacji „kiedy zjechać na pit stop” (sezon 2025)

**Pytanie:** na ile celnie da się przed wyścigiem wskazać optymalną strategię — liczbę zjazdów i moment pierwszego zjazdu?

**Dane:** tylko kwalifikacje i wyścig. Treningów nie używamy, bo nie pomagają przewidywać strategii wyścigu.

**Krótka odpowiedź:**
- Liczbę zjazdów model trafia w 2/3 wyścigów.
- Moment pierwszego zjazdu przed wyścigiem: z dokładnością średnio **±8.6 okrążenia**.
- W dniu wyścigu, gdy znana jest mieszanka startowa: **±7.7 okrążenia**.
- Kwalifikacje dają tylko tyle, co wiedza „jak jeżdżono tu rok temu”.
- Rekomendacja ma sens jako **liczba zjazdów i okno**, nie jako konkretne okrążenie.

## Jak liczone

- **Dane:** czasy okrążeń i wyniki kwalifikacji pobrane przez bibliotekę `tif1` (TracingInsights). Na Katarze i Las Vegas dają dokładnie te same wartości co parser z notebooka.
- **Zakres:** 20 suchych wyścigów 2025. Wykluczone: Australia, Wielka Brytania, Belgia (deszcz) i Miami (brak mieszanki opon w danych).
- **Model:**
  - czas okrążenia = paliwo + tempo mieszanki + degradacja × wiek opony + kierowca;
  - strata na pit stopie liczona z okrążeń wjazdu i wyjazdu;
  - przeszukiwane są wszystkie strategie z 1–3 zjazdami, z co najmniej 2 mieszankami i z zasadami 2025: w Monako 2 zjazdy obowiązkowe, w Katarze maks. 25 okrążeń na komplet;
  - **okno** = okrążenia, w których strata do optimum jest ≤ 1 s;
  - ograniczenia fizyczne: miększa mieszanka jest szybsza i szybciej się zużywa, a degradacja ≥ 0. Dodałem je po diagnostyce na tych samych danych; bez nich zdarzały się absurdy typu „SOFT przez 63 okrążenia”.
- **Dane sprzed wyścigu:**
  - parametry toru (degradacja, strata w boksie) z wyścigu na tym samym torze w 2024;
  - pozycja w kwalifikacjach 2025 → przewidywana mieszanka startowa, według tego, na czym w 2024 startowali kierowcy z miejsc 1–10 i 11–20.
- **Korekta zachowania zespołów:** na wyścigach 2024 zmierzone, o ile zespoły odchylają 1. zjazd od optimum czasowego, osobno dla mieszanki startowej. Startujący na SOFT zjeżdżają ok. 6 okrążeń wcześniej, na MEDIUM ok. 4 wcześniej, na HARD ok. 4 później.
- **Po fakcie („wyrocznia”):** parametry z samego wyścigu 2025. To górna granica tego, co ten model może osiągnąć.

## Wyniki

| Co sprawdzamy | Wynik |
|---|---|
| Strata na pit stopie (z wyścigu 2024) | średni błąd **1.5 s** |
| Degradacja opon (z wyścigu 2024) | średni błąd 0.027 s/okr. przy typowych 0.03–0.06; korelacja tylko 0.49 |
| Liczba zjazdów | zgodna z optimum po fakcie w **12/18** wyścigów, z wyborem większości zespołów w 11/18 |
| Mieszanka startowa kierowcy | z pozycji w kwalifikacjach **70%** trafień; „najczęstsza na tym torze w 2024” 69%; strategia modelu dla wszystkich 51% |
| Strata czasu rekomendacji względem optimum po fakcie | mediana **3.4 s** (średnio 6.5 s, maks. 24 s); zespoły 2.9 s; równe stinty 2.7 s |

**Okrążenie 1. zjazdu** — średni błąd bezwzględny (MAE). Każda obserwacja to pierwszy zjazd jednego kierowcy w jednym wyścigu. Z 308 obserwacji dla 277 była dostępna prognoza na podstawie sezonu 2024. Dla 268 można było policzyć medianę co najmniej dwóch innych kierowców z tą samą strategią.

| Co wiadomo w chwili prognozy | MAE [okr.] |
|---|---|
| *granica szumu:* mediana innych kierowców z tą samą strategią (po fakcie) | 4.2 |
| *po fakcie:* model z parametrami z tego wyścigu, znana strategia zespołu | 6.0 |
| model z 2024 + korekta, znana strategia zespołu (liczba zjazdów i mieszanka startowa) | 6.6 |
| **dzień wyścigu:** model z 2024 + korekta, znana mieszanka startowa | **7.7** |
| przed wyścigiem: model z 2024 + mieszanka startowa z kwalifikacji | 8.7 |
| przed wyścigiem: model z 2024, bez kwalifikacji | 8.6 |
| przed wyścigiem: równe stinty, liczba zjazdów jak w 2024 | 8.6 |

*Granica szumu:* nawet znając medianę zjazdów innych kierowców z tą samą strategią, mylilibyśmy się średnio o ok. 4 okrążenia. Tyle różnią się decyzje zespołów w obrębie jednej strategii.

## Wnioski

1. **Najważniejsza decyzja to liczba zjazdów.** Gdy jest trafiona, strata wynosi ok. 2 s; gdy nie, ok. 13 s. Model oparty na wyścigu z poprzedniego roku trafia w 2/3 wyścigów.
2. **Konkretnego okrążenia nie da się przewidzieć.** Wokół optimum czas zmienia się bardzo mało (±4–5 okrążeń kosztuje < 1 s), więc o momencie zjazdu decyduje sytuacja na torze.
3. **Kwalifikacje mówią, kto pojedzie inną strategią, ale tylko jako prawdopodobieństwo.** Z miejsc 16–20 na HARD startuje 34% kierowców, z pierwszej piątki 3%. Ponieważ inna strategia to nawet z końca stawki mniejszość, prognoza „z kwalifikacji” prawie zawsze wskazuje to samo co „najczęstsza na tym torze” (70% vs 69%). Pozycja startowa nie wiąże się ani z liczbą zjazdów, ani z tym, czy zespół zjeżdża przed czy po optimum.
4. **Pomaga znajomość mieszanki startowej plus korekta zachowania zespołów:** błąd spada z 8.6 do 7.7 okrążenia. Zespoły systematycznie zjeżdżają wcześniej niż optimum czasowe, zwłaszcza na SOFT — to prawdopodobnie podcięcie (*undercut*), którego model nie uwzględnia.
5. **Przed wyścigiem model nie jest lepszy od prostej heurystyki** „równe stinty, liczba zjazdów jak rok temu”. Jego wartość jest głównie wyjaśniająca: pokazuje, *dlaczego* 1 albo 2 zjazdy (degradacja kontra strata w alei serwisowej).

Strata czasu jest mierzona w tym samym uproszczonym modelu (bez ruchu na torze i walki o pozycję). Dlatego wynik 2.9 s dla zespołów nie oznacza, że zespoły „tracą czas” — one optymalizują pozycję, nie czas.

## Co dalej

- **Lepsza prognoza liczby zjazdów:** kilka lat historii toru zamiast jednego wyścigu, z oceną niepewności.
- **Rekomendacja w trakcie wyścigu,** aktualizowana po każdym okrążeniu na podstawie tempa w bieżącym stincie. Tu jest największa szansa na zejście poniżej 7 okrążeń błędu.
- **Uwzględnić walkę o pozycję:** podcięcie, ruch na torze (odstępy do rywali, pozycja po zjeździe), Safety Car. Oceniać też pozycję na mecie, nie tylko czas.

## Pliki

- `okna_zjazdu_2025.png` — okno przewidziane, okno optymalne po fakcie i faktyczne zjazdy, wyścig po wyścigu.
- `blad_timingu.png` — błąd prognozy 1. zjazdu w zależności od tego, co wiadomo.
- `mieszanka_startowa_kwalifikacje.png` — mieszanka startowa wg pozycji w kwalifikacjach i trafność jej prognozy.
- `strata_czasu.png` — ile kosztuje rekomendacja przed wyścigiem w porównaniu z heurystyką i zespołami.
- `parametry_przed_wyscigiem.png` — degradacja i strata na pit stopie: z 2024 vs po fakcie.
- `walidacja_*.csv` — pełne wyniki: wyścigi, kierowcy, parametry, mieszanka startowa (pliki CSV są lokalne, git je pomija).

## Uruchomienie

Kod jest w [`notebooks/strategia_pitstop/`](../../notebooks/strategia_pitstop/). `tif1` wymaga Pythona ≥ 3.11 i pandas ≥ 3; w Colabie instalacja podniesie pandas i może wymagać restartu środowiska.

```bash
pip install tif1 statsmodels seaborn pyarrow "matplotlib>=3.10"
python notebooks/strategia_pitstop/pobierz_dane_tif1.py F1-Research/cache/tif1
python notebooks/strategia_pitstop/walidacja.py F1-Research/cache/tif1 Raport/strategia_pitstop
python notebooks/strategia_pitstop/wykresy.py F1-Research/cache/tif1/walidacja_state.pkl Raport/strategia_pitstop
```
