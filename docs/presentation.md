# Prezentacja wyników: plan slajdów i demo

**Wersja robocza · 30.12.2026 · [F1-15, zadanie #16](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/16)**

To plan, nie gotowe slajdy. Końcowych wyników jeszcze nie ma. Liczby z pilotażu to **wyniki rozwojowe z 4 wyścigów** i na slajdzie muszą być tak podpisane.

- **gotowe**: treść i materiał są w repo, wystarczy złożyć slajd.
- **czeka na #X**: slajd można ułożyć, ale brakuje wyniku z zadania #X.

| # | Slajd | Status | Mówi (propozycja) |
|---:|---|---|---|
| 1 | Problem i tezy | gotowe, zespół zatwierdza definicję w #2 | Marek |
| 2 | Dane i etykieta | czeka na #5 i #6 | Marek |
| 3 | EDA | czeka na #7, część ogólna gotowa | Jakac |
| 4 | Preprocessing i walidacja | czeka na #6 i #9, schemat można rysować | Konrad |
| 5 | Selekcja cech | czeka na #10 i #12 | Emilka |
| 6 | Eksperymenty i GridSearchCV | czeka na #11 | Kazimiruk |
| 7 | Porównanie końcowe i demo | czeka na #13 | Kazimiruk |
| 8 | Wnioski i ograniczenia | czeka na #14 | Jakac |

Slajd dodatkowy ze źródłami czeka na #8. Razem 9 slajdów, czyli w limicie 5–10.

## 1. Slajdy

Tytuły slajdów 5–8 są robocze. Po otrzymaniu wyników tytuł ma mówić, co wyszło.

### Slajd 1. Przewidujemy, czy kierowca zmieni opony w ciągu 3 okrążeń

- Prognozę robimy po ukończeniu okrążenia, tylko z danych znanych w tej chwili.
- Odtwarzamy decyzje zespołów. Nie szukamy najlepszego momentu zjazdu.
- Trzy tezy: pomaga wiek i mieszanka opon (H1), zmiana tempa (H2), prędkość w zakrętach (H3).

**Na slajdzie:** oś okrążeń 3–8 z przykładu Verstappena w Katarze, strona 1 pliku [start.pdf](start.pdf).
**Jedno zdanie:** „Pytamy, co zespół zaraz zrobi, a nie co powinien zrobić”.
**Źródło:** [problem_and_hypotheses.md](problem_and_hypotheses.md).
**Status:** gotowe. Horyzont i reguły są nadal propozycją do zatwierdzenia w #2.

### Slajd 2. Wymiana opon to rzadkie zdarzenie, a sam zjazd jej nie dowodzi

- Jeden wiersz to jeden kierowca po jednym okrążeniu.
- Pilotaż (dane rozwojowe, 4 wyścigi 2025): 4048 okrążeń, 115 wykrytych wymian, 3257 użytych wierszy, w tym 302 z etykietą 1.
- Jeden zjazd daje do 3 dodatnich wierszy, więc 302 to nie liczba pit stopów.
- Niepewne przypadki oznaczamy jako nieznane i nie używamy ich w ocenie.

**Na slajdzie:** tabela „Wynik lokalnego pilotażu” z [development.md](development.md#wynik-lokalnego-pilotażu), skrócona do kolumn: okrążenia, wymiany, użyte, klasa 1. Po #5 i #6 zastąpić liczbami z pełnego zbioru.
**Jedno zdanie:** „W Katarze Verstappen zmienił MEDIUM na MEDIUM, więc sama nazwa mieszanki ukryłaby wymianę”.
**Źródła:** [development.md](development.md), [problem_and_hypotheses.md](problem_and_hypotheses.md).
**Status:** czeka na #5 (zbiór) i #6 (etykiety na pełnym zbiorze, podział). Wersja pilotażowa gotowa.

### Slajd 3. Zużycie opon widać w danych, ale zależy od toru

- Austria: opona traci ok. 0,05–0,06 s na okrążenie (MEDIUM i HARD). Baku: HARD ok. 0,015 s, MEDIUM bez istotnej straty.
- Czas okrążenia idzie w parze z prędkością w zakrętach na wszystkich 6 torach z tabeli poniżej.
- Pogoda zmienia się razem z upływem wyścigu, więc jej wpływu nie da się tu oddzielić.

**Na slajdzie, wykres główny:** [krzywe degradacji, Austria i Baku](../Raport/hipoteza_opony/degradation_curves.png). Jest czytelny i pokazuje różnicę torów. Trzeba wyjaśnić oś „DegDelta”: strata w sekundach po korekcie na paliwo.
**Obok mała tabela:** ρ Spearmana dla czasu okrążenia i średniej minimalnej prędkości w zakrętach, czyste okrążenia:

| Tor | ρ | Źródło |
|---|---:|---|
| Austria | −0,90 | [Wnioski.md](../Wnioski%20po%20analizie/Wnioski.md) |
| Baku | −0,86 | [Wnioski.md](../Wnioski%20po%20analizie/Wnioski.md) |
| Emilia Romagna | −0,88 | [raport Emilki](../raporty/emilia/README.md) |
| Holandia | −0,93 | [raport Emilki](../raporty/emilia/README.md) |
| Miami | −0,91 | [raport Konrada](../raporty/konrad/readme.md) |
| Singapur | −0,79 | [raport Konrada](../raporty/konrad/readme.md) |

**Do zrobienia (#7):** wykres cech dla klasy 0 i 1, tylko na części treningowej.
**Zapas:** [krzywe degradacji, Katar i Las Vegas](../Raport/Katar_LasVegas/hipoteza_opony/degradation_curves.png), [okrążenia zjazdów, Katar i Las Vegas](../Raport/Katar_LasVegas/hipoteza_opony/pit_laps.png).
**Nie wstawiać w całości:** wykresów `top_pairs_dotplot.png` (30 par drobnym drukiem, nieczytelne z sali) i map klastrów.
**Jedno zdanie:** „Ten sam wiek opony znaczy co innego w Austrii i w Baku”.
**Źródło liczb o oponach:** [Wnioski.md, punkt 5](../Wnioski%20po%20analizie/Wnioski.md).
**Status:** czeka na #7. Część ogólna gotowa.

### Slajd 4. Model oceniamy na wyścigach, których nie widział

- Do jednej grupy trafia cały wyścig ze wszystkimi kierowcami. Nie mieszamy okrążeń z jednego wyścigu między treningiem i walidacją.
- Uzupełnianie braków, skalowanie, kodowanie i wybór cech liczymy tylko na części treningowej.
- Historia tempa zaczyna się od nowa po zjeździe, neutralizacji i przerwie w danych.
- Test końcowy otwieramy raz, po zamrożeniu modelu i progu.

**Na slajdzie:** do zrobienia, prosty schemat: dane rozwojowe → podziały po wyścigach → wybór modelu (AP) → próg (F1) → jeden test. Treść jest w [validation_protocol.md](validation_protocol.md). Listę wyścigów testowych daje #6, a wybrane warianty preprocessingu #9.
**Jedno zdanie:** „Losowy podział okrążeń zawyżyłby wynik, bo okrążenia z jednego wyścigu są do siebie podobne”.
**Status:** czeka na #6 (zamrożony podział) i #9 (ostateczny preprocessing). W pilotażu lista testowa jest pusta ([development.md](development.md)).

### Slajd 5. (roboczy) Ile cech naprawdę wystarczy?

- Porównujemy pełny zestaw z co najmniej trzema metodami selekcji.
- Dopuszczalny spadek AP ustalamy przed obejrzeniem rankingu.
- Osobno liczymy cechy źródłowe i kolumny po kodowaniu mieszanki.
- Wynik rozwojowy z 4 wyścigów: SelectKBest po treningu na wszystkich czterech zostawił 3 kolumny, czyli 2 cechy źródłowe: wiek opon i mieszankę.

**Na slajdzie:** do zrobienia, wykres jakość a liczba cech oraz `feature_selection_comparison.csv` (#12, na podstawie metod z #10).
**Jedno zdanie:** „Szukamy najmniejszego dobrego zestawu spośród sprawdzonych, a nie jedynego możliwego”.
**Źródło:** [ml.md](ml.md).
**Status:** czeka na #10 i #12.

### Slajd 6. (roboczy) Czy strojenie i bardziej złożone modele pomogły?

- Wszystkie modele porównujemy na tych samych wierszach i podziałach.
- Potrzebne modele: punkt odniesienia, regresja logistyczna, drzewo, las losowy, z GridSearchCV dla co najmniej dwóch.
- Pokazujemy też próby, które nie pomogły.

**Na slajdzie:** do zrobienia, tabela średniego AP z rozrzutem po wyścigach (#11). Na razie w repo jest tylko pilotaż. Drzewa, lasu i GridSearchCV nie ma jeszcze w [ml.py](../src/f1_analysis/ml.py).

**Wyniki rozwojowe, 4 wyścigi, to nie jest test końcowy** ([ml.md](ml.md#jak-czytać-wyniki-pilotażu)):

| Wariant | Średnia AP ± odch. std. | F1 |
|---|---:|---:|
| Częstość klasy (punkt odniesienia) | 0,0905 ± 0,0283 | 0,1697 |
| Regresja logistyczna | 0,3064 ± 0,0511 | 0,1994 |
| Regresja z SelectKBest | 0,3364 ± 0,0566 | 0,2567 |
| Bez telemetrii (diagnostyka poza rankingiem) | 0,3657 ± 0,0991 | 0,3453 |

**Jedno zdanie:** „Najpierw sprawdzamy, czy model jest lepszy od prostego punktu odniesienia, potem go ulepszamy”.
**Status:** czeka na #11. Gdy przyjdą wyniki, tabela pilotażu wypada ze slajdu.

### Slajd 7. (roboczy) Jak model działa na nowych wyścigach

- AP, F1, precyzja i czułość z jednego testu końcowego, obok punktu odniesienia.
- Wynik osobno dla każdego wyścigu, bo średnia może ukryć słaby tor.
- Potem krótkie demo (część 2).

**Na slajdzie:** do zrobienia, macierz pomyłek, krzywa precision–recall i tabela per wyścig (#13).
**Przykład, po co wynik per wyścig (rozwojowy):** w Las Vegas model alarmował przy 708 z 708 obserwacji. W całym pilotażu 893 z 1069 alarmów były fałszywe ([ml.md](ml.md#jak-czytać-wyniki-pilotażu)).
**Jedno zdanie:** „Patrzymy nie tylko, ile wymian model wykrył, ale też ile razy zaalarmował niepotrzebnie”.
**Status:** czeka na #13.

### Slajd 8. (roboczy) Co wiemy, a czego nie

- Przy każdej tezie H1–H3 jedno słowo: wsparta, niewsparta albo nierozstrzygnięta.
- 3–5 najważniejszych wniosków, także negatywnych.
- Ograniczenia: mało wymian, różnice między torami, braki telemetrii.
- Przewidywanie decyzji to nie rekomendacja strategii.

**Na slajdzie:** do zrobienia, tabela teza → porównanie → wynik (#14, `docs/research_conclusions.md`).
**Zapas na pytanie „kiedy najlepiej zjechać?”:** [błąd prognozy pierwszego zjazdu](../Raport/strategia_pitstop/blad_timingu.png). To **osobna analiza z innym modelem**. Średni błąd to 7,7 okrążenia przy znanej mieszance startowej i 8,6 przed wyścigiem, tyle samo co prosta zasada „równe stinty” ([README strategii](../Raport/strategia_pitstop/README.md)). Drobne napisy trzeba powiększyć.
**Nie wstawiać:** [strata_czasu.png](../Raport/strategia_pitstop/strata_czasu.png). Część niebieskich punktów jest zasłonięta, a wykres łatwo błędnie odczytać.
**Jedno zdanie:** „Mówimy wprost, które tezy się obroniły, a których dane nie rozstrzygają”.
**Status:** czeka na #14.

### Slajd dodatkowy. Źródła

Dane: [TracingInsights-Archive/2025](https://github.com/TracingInsights-Archive/2025) i biblioteka `tif1`. Publikacje: do zrobienia, `docs/literature_review.md` (#8).

## 2. Demo: `notebooks/predict.ipynb`

**Cel:** pokazać, że zapisany model wczytuje się i daje alarm bez ponownego treningu.

### Ważne ograniczenie

[`prediction.py`](../src/f1_analysis/prediction.py) odrzuca model, jeśli wersja Pythona (co do ostatniej cyfry) albo którejś z bibliotek jest inna niż przy treningu. Modelu z laptopa zwykle nie otworzymy więc w Colabie. Są dwa wyjścia:

1. **Wytrenować model w tym samym środowisku i tej samej sesji, w której będzie demo.**
2. Pokazać zrzuty ekranu.

Nie wyłączamy tej kontroli na potrzeby pokazu. Dla modelu końcowego ponowny trening ma użyć zamrożonej konfiguracji i progu, a predykcje trzeba porównać z zapisanymi w #13.

### Który model pokazać

| Wersja | Czego wymaga | Co wolno powiedzieć |
|---|---|---|
| `synthetic-v1` | tylko kodu z repo | „Działa cały proces”. Liczby nic nie mówią o F1 |
| `pilot-v1` | plików 4 wyścigów w `F1_ROOT`, których nie ma w Git ([lista](development.md#pliki-wejściowe-dla-pilotażu)) | „Model rozwojowy z 4 wyścigów” |
| model końcowy | wyniku #13 | to, co potwierdził test końcowy |

Do prób używamy `synthetic-v1`. Na prezentację docelowo model końcowy, a jeśli go nie będzie, `pilot-v1` z wyraźnym podpisem „rozwojowy”.

### Przed prezentacją

1. Przygotować archiwum kodu i wgrać je do Colaba według [runner.md](runner.md#notebook-w-colabie-lub-lokalnie). Dla `pilot-v1` wgrać też pliki danych i ustawić `data_root`.
2. W `run_pipeline.ipynb` ustawić `config_file` (`config/synthetic.toml` albo `config/pilot.toml`), `stage = "train"`, `batch = ""` i uruchomić wszystko.
3. **W tej samej sesji Colaba** otworzyć `predict.ipynb`. Drugi notebook dostaje zwykle osobną maszynę bez zapisanych plików. Najprościej przenieść komórki `predict.ipynb` na koniec `run_pipeline.ipynb` w kopii na demo albo trzymać `data_root` na Drive. Przy Drive obie sesje muszą mieć te same wersje.
4. Ustawić `version` i uruchomić wszystkie komórki. Zrobić zrzuty (lista niżej).
5. Nie zamykać sesji. Jeśli wygaśnie, powtórzyć kroki 1–4.

Uruchomienie w Colabie nie jest jeszcze potwierdzone ([runner.md](runner.md#testy-w-czystym-środowisku)), więc trzeba je sprawdzić przed próbą 09.01.2027.

### Przebieg pokazu

| Krok | Co widać | Co mówimy |
|---:|---|---|
| 1 | Komórka wczytania: wariant, wersja, kolumny, próg | „Model jest już wytrenowany, teraz go tylko wczytujemy” |
| 2 | Tabela z dwoma przypadkami po 20. okrążeniu: opony MEDIUM w wieku 3 i 20 okrążeń, reszta taka sama | „Zmieniamy tylko wiek opon” |
| 3 | Kolumny `score` i `alarm` | „Alarm włącza się od progu. Wynik nie jest dokładnym prawdopodobieństwem” |
| 4 | Zmiana `TyreLife` lub `Compound` i ponowne uruchomienie | „Tak można sprawdzić własny przypadek” |

W kroku 4 nie zmieniać czasu okrążenia w `pilot-v1`. Model końcowo wybrany w pilotażu używa tylko wieku opon i mieszanki ([ml.md](ml.md)), więc wynik się nie zmieni. Dwa przypadki z notebooka są sztuczne, a nie z prawdziwego wyścigu.

### Plan awaryjny

| Problem | Co robimy |
|---|---|
| Colab nie działa, internet jest | Lokalny Jupyter z modelem wytrenowanym wcześniej **na tym laptopie** |
| Nie ma internetu | To samo lokalnie, bo biblioteki i dane są już zainstalowane. Sprawdzić przy wyłączonym Wi-Fi |
| Błąd „Inne wersje bibliotek lub Pythona” | Nie naprawiać na żywo, przejść do zrzutów |
| Nic nie działa | Ukryty slajd ze zrzutami |

**Zrzuty do ukrytego slajdu i PDF:** (1) wczytany model z wersją i progiem, (2) tabela wejściowa, (3) tabela z wynikiem i alarmem. Każdy z datą, wersją modelu i podpisem „syntetyczny”, „rozwojowy” albo „końcowy”. Prezentację i PDF trzymać też na dysku i pendrivie.

## 3. Podział wystąpienia

**PROPOZYCJA do zatwierdzenia przez zespół.** Dopasowana do właścicieli zadań. Czas na osobę ustalimy, gdy prowadzący poda długość prezentacji.

| Osoba | Slajdy | Dlaczego |
|---|---|---|
| Marek | 1, 2 | dane i audyt (#3, #5), prezentacja (#16). Treść slajdu 1 sprawdza Jakac (#2) |
| Jakac | 3, 8 | EDA (#7) i odpowiedzi na tezy (#14) |
| Konrad | 4 | etykiety i walidacja (#6), preprocessing (#9) |
| Emilka | 5 i źródła | selekcja (#10, #12), literatura (#8) |
| Kazimiruk | 6, 7 i demo | modele (#11), ocena końcowa i demo (#13) |

Podczas demo Marek pilnuje zrzutów i przełącza na plan awaryjny.

- [ ] Zespół zaakceptował podział.
- [ ] Każda osoba ma zastępcę, który zna jej slajd.

## 4. Co zebrać, od kogo i do kiedy

Terminy pochodzą z zadań na GitHubie. 30.12.2026 wszystkie te zadania są otwarte.

**Zaległe lub na dziś, zapytać od razu**

- [ ] Jakac, #2 (22.12): zatwierdzony horyzont i reguły etykiet.
- [ ] Marek, #3 (22.12): potwierdzony dostęp zespołu do danych.
- [ ] Konrad, #6 (25.12, pełny zbiór 27.12): zamrożony podział, lista wyścigów testowych, liczebności klas.
- [ ] Marek, #5 (27.12): liczba wyścigów i okrążeń, pokrycie telemetrii.
- [ ] Emilka, #8 (28.12): 5–10 publikacji.
- [ ] Jakac, #7 (29.12): 1–2 wykresy cech względem klasy, `conclusions.md`.
- [ ] Konrad, #9 (30.12): liczba wierszy przed i po filtrach, lista cech.
- [ ] Kazimiruk, #11 (baseline 30.12): wynik punktu odniesienia i regresji.

**Następne terminy**

- [ ] Emilka, #10, **02.01.2027**: lista metod selekcji.
- [ ] Marek, #16, **03.01.2027**: układ slajdów i dostępne wykresy. Wyników z #11, #12 i #13 jeszcze wtedy nie będzie, więc zostawić podpisane puste miejsca, bez liczb.
- [ ] Kazimiruk, #11, **05.01.2027**: tabela CV z rozrzutem, nieudane próby.
- [ ] Emilka, #12, **05.01.2027**: tabela i wykres jakość a liczba cech, wybrana konfiguracja.
- [ ] Kazimiruk, #13, **07.01.2027 przed południem**: metryki testu, macierz pomyłek, krzywa PR, wyniki per wyścig, model i zrzuty z demo.
- [ ] Jakac, #14, **07.01.2027 wieczorem**: ocena tez i 3–5 wniosków.
- [ ] Konrad, #15, **08.01.2027**: raport do porównania liczb.
- [ ] Marek, #16, **08.01.2027**: gotowe slajdy i PDF.
- [ ] Wszyscy, **09.01.2027**: próba, pokaz bez internetu, czytelność, zgodność liczb z raportem.
- [ ] Wszyscy, **10.01.2027**: repo i dokumentacja gotowe do przekazania.

**Bez terminu w zadaniach:** zapytać prowadzącego o długość prezentacji i format.

**Przy każdej otrzymanej liczbie sprawdzić:** plik źródłowy, czy to CV czy test, ile wyścigów i jaka wersja danych.

## 5. Czego nie mówić

| Nie mówimy | Dlaczego | Zamiast tego |
|---|---|---|
| „Wolniejsze zakręty powodują wymianę opon” | Korelacja to nie przyczyna ([Wnioski.md](../Wnioski%20po%20analizie/Wnioski.md)) | „Te wartości zmieniają się razem” |
| „Model ma AP 0,34” bez dopisku | To wynik rozwojowy z 4 wyścigów. Model i próg wybrano na tych samych prognozach ([ml.md](ml.md)) | „W pilotażu na 4 wyścigach, przed testem końcowym” |
| „Model mówi, kiedy najlepiej zjechać” | Uczy się decyzji zespołów, nie optymalnej strategii ([problem_and_hypotheses.md](problem_and_hypotheses.md)) | „Model przewiduje, co zrobi zespół” |
| „Zespoły tracą 2,9 s na złej strategii” | Stratę liczono w tym samym uproszczonym modelu, bez ruchu na torze i walki o pozycję ([README strategii](../Raport/strategia_pitstop/README.md)) | „Tyle wynosi różnica wewnątrz naszego modelu” |
| „Model strategii bije zespoły” lub „prostą zasadę” | Mediana straty to 3,4 s dla modelu, 2,9 s dla zespołów i 2,7 s dla równych stintów ([README strategii](../Raport/strategia_pitstop/README.md)) | „Przed wyścigiem nie jest lepszy od prostej zasady” |
| „Telemetria pogarsza model” | W pilotażu prędkość w zakrętach mają tylko Katar i Las Vegas. Wariant bez telemetrii dodano po zauważeniu problemu ([ml.md](ml.md)) | „Potrzebujemy więcej torów z telemetrią” |
| „Tezy H1–H3 są potwierdzone” | Pilotaż nie zawiera porównań opisanych w tezach | „Odpowiedź da #14” |
| „Wystarczą dwie cechy” | To wynik jednej metody w pilotażu, a w walidacji wybór może być inny ([ml.md](ml.md)) | „W pilotażu ta metoda zostawiła dwie cechy” |
| „Prawdopodobieństwo wymiany to X%” | Wynik modelu nie jest skalibrowany (`notebooks/predict.ipynb`) | „Wynik przekracza próg alarmu” |
| „302 pit stopy” | To dodatnie wiersze. Wykrytych wymian było 115 ([development.md](development.md)) | „302 okna prognozy z wymianą” |
| „Działa na każdym torze” | Wyniki mocno zależą od toru ([ml.md](ml.md)) | „Pokazujemy wynik osobno dla każdego wyścigu” |
| „Test na zupełnie nowych danych” bez sprawdzenia | Analiza strategii objęła już 20 wyścigów 2025. Wcześniejsze użycie trzeba odnotować ([validation_protocol.md](validation_protocol.md)) | „Te wyścigi nie służyły do uczenia ani strojenia tego modelu”, jeśli potwierdzi to #6 |
