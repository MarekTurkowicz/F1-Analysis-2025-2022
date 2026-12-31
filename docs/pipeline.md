# Pipeline: jak działa i jak go uzupełniać

**Pytanie projektu:** czy kierowca zmieni opony w ciągu 3 kolejnych okrążeń? Przewidujemy rzeczywistą decyzję zespołu, a nie najlepszy moment zjazdu.

```
pobieranie -> okrążenia -> etykiety -> tabela cech -> EDA
                                                   -> eksperymenty (preprocessing, selekcja, model)
```

Wszystko uruchamia jeden notebook w Colabie: [run_pipeline.ipynb](../notebooks/run_pipeline.ipynb).

## Jak pracujemy w sześć osób

**Raz:** poproś o dostęp do folderu `F1-DATABASE` (edycja) i kliknij na nim **Dodaj skrót do Dysku → Mój dysk**. Linku do folderu nie wpisujemy do repozytorium.

**Za każdym razem:**
1. Otwórz [notebook w Colabie](https://colab.research.google.com/github/MarekTurkowicz/F1-Analysis-2025-2022/blob/main/notebooks/run_pipeline.ipynb).
2. Wpisz `USER = 'imię'` i swój etap, np. `STAGES = ['04_feature_selection']`.
3. Kliknij **Run All**. Wcześniejsze etapy wczytają się gotowe.

Zapisany wynik etapu jest wejściem następnego:

| Etap | Bierze | Zapisuje dla wszystkich |
|---|---|---|
| 01 Pobranie | internet | zamrożony zbiór wyścigów |
| 03 Przygotowanie | zbiór wyścigów | tabela cech: jeden wiersz to okrążenie |
| 02 EDA | tabela cech | wykresy i wnioski osoby |
| 04 Selekcja, 05 Modele | tabela cech | wynik każdego wariantu |
| 06 Podsumowanie | wyniki całego zespołu | `summary.md` |
| 07 Predykcja | najlepszy wariant | model |

Każdy liczy na własnej kopii w Colabie, a do `F1-DATABASE` wysyła gotowe pliki:

```
F1-DATABASE/
  cache/       pobrane wyścigi
  datasets/    zamrożone zbiory, np. full-v1.zip
  store/       policzone tabele i warianty, wspólne dla wszystkich
  results/     wykresy, rankingi i modele: osobny folder na osobę
```

Pliku w `store/` nie nadpisze nikt. Jego nazwa to odcisk danych, kodu i ustawień, więc inny wynik ma inną nazwę.

| Chcę | Robię | Co się policzy |
|---|---|---|
| Sprawdzić inne parametry | nowy plik w `config/experiments/` z własnym `name` i np. `[grids.forest]`, `max_depth = [4, 8]` | tylko te warianty |
| Dodać model lub metodę selekcji | funkcja w `steps/` i nazwa w pliku eksperymentu | tylko nowe warianty |
| Dodać cechę | funkcja w `steps/features.py` na swoim branchu | nowa tabela i eksperymenty na niej, stare zostają |
| Dodać wyścigi, lata lub telemetrię | nowa `VERSION`, np. `full-v2` | pobranie brakujących wyścigów, potem jw. |

Dwie osoby mogą liczyć ten sam eksperyment: każda bierze warianty, których nikt nie zajął. Drive synchronizuje się z opóźnieniem, więc czasem coś policzy się podwójnie, ale wynik będzie ten sam. Do porównań bierzcie tę samą `VERSION`.

Modele z `results/` wczytuj tylko od osób z zespołu, bo plik `joblib` może uruchomić kod.

## Gdzie co jest

| Etap | Plik | Uruchomienie |
|---|---|---|
| Pobieranie | `src/f1_analysis/data/fetch.py` | `fetch_data.py` |
| Okrążenia i etykiety | `src/f1_analysis/stages/` | `run_pipeline.py` |
| Tabela cech | `src/f1_analysis/data/table.py` | `run_pipeline.py --stage table` |
| Cechy | `src/f1_analysis/steps/features.py` | jw. |
| EDA | `src/f1_analysis/steps/eda.py` | `research.py eda` |
| Preprocessing i balansowanie | `src/f1_analysis/steps/preprocessing.py` | `research.py experiment` |
| Selekcja cech | `src/f1_analysis/steps/selection.py` | jw. |
| Modele | `src/f1_analysis/steps/models.py` | jw. |
| Eksperymenty | `config/experiments/*.toml` | jw. |
| Podsumowanie i wykres selekcji | `src/f1_analysis/report.py` | `research.py summary` |
| Zapis modelu i predykcja | `src/f1_analysis/final.py` | `research.py model` |

## Jak dodać coś swojego

1. Dopisz funkcję w pliku swojego etapu albo skopiuj [_template.py](../src/f1_analysis/steps/_template.py) pod nową nazwą. Jeden plik może mieć wiele elementów.
2. Nad funkcją musi być dekorator, np. `@registry.model("knn", "K najbliższych sąsiadów")`. Nic więcej nie trzeba rejestrować.
3. Wpisz nazwę w pliku eksperymentu, np. `models = ["logistic", "knn"]`.
4. Wypchnij swój branch, ustaw jego nazwę w notebooku i kliknij Run All. Testy sprawdzą też Twój element, w tym czy cecha nie zagląda w przyszłość.

Listę elementów pokaże `python research.py list`. Po dodaniu cechy trzeba przeliczyć etap `table`. Robi to notebook.

Kod i nazwy plików po angielsku, komentarze i dokumentacja po polsku.

## Zadania, branche i PR-y

- Etykieta etapu w zadaniu i PR to nazwa etapu z notebooka, np. `04-feature-selection`. `mvp` musi powstać, `extra` to rozszerzenie.
- Jedna metoda lub mała grupa metod to jeden PR z tytułem `[04] Dodaj RFECV`.
- Branch zawsze od aktualnego `main`: `feat/f1-<numer zadania>-<opis>`, np. `feat/f1-10-rfecv`. Dla samych dokumentów `docs/...`.
- Punkt w zadaniu odhaczamy po scaleniu PR-a do `main`.

## Hipotezy (propozycja do zatwierdzenia w #2)

| Teza | Gdzie sprawdzamy |
|---|---|
| H1. Tempo spada z wiekiem opon po uwzględnieniu przebiegu wyścigu | analiza `tyre_age` |
| H2. Spadek prędkości w zakrętach pomaga przewidzieć wymianę | `hypotheses.toml`: `h2_corners` i `base` |
| H3. Pogoda poprawia predykcję | `hypotheses.toml`: `h3_weather` i `base` |
| H4. Historia tempa jest lepsza niż pojedynczy pomiar | `hypotheses.toml`: `h4_history` i `h4_single` |
| H5. Po wymianie tempo rośnie | analiza `tyre_change` |
| H6. Mały zestaw cech wystarcza | `selection.toml` |
| H7. Modele nieliniowe są lepsze od liniowych | `models.toml` |

Horyzont 1, 3 lub 5 okrążeń ustawia `horizon` w pliku eksperymentu. Domyślnie 3.

## Zasady

- Jeden wyścig jest zawsze w całości w treningu albo w walidacji. GridSearchCV też dzieli całymi wyścigami.
- Wariant wybieramy według średniego AP z wyścigów. Accuracy przy rzadkiej klasie 1 jest myląca.
- Tezy H2–H4 porównuje `research.py summary`: różnica AP w tych samych wyścigach z przedziałem 95%. Wyścigi dzielą dane treningowe, więc przedział jest przybliżony.
- F1 i próg liczymy na tych samych prognozach z walidacji, więc są optymistyczne. Ostateczny wynik da osobny test ([#13](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/13)).
- Eksperymenty zapisują się osobno w `artifacts/<wersja>/experiments/<nazwa>/`. Przerwany rusza od brakującego wariantu.
- `RaceProgress` używa największej liczby okrążeń z danego toru ze wszystkich pobranych sezonów, bo źródło nie podaje planowanego dystansu. Gdy tor ma jeden sezon, a wyścig skrócono, wartość jest zaniżona.
- Model z `research.py model` uczy się na wszystkich wyścigach rozwojowych. Nie czyta wyścigów testowych.
- `research.py` to nowa ścieżka. Etapy `dataset` i `train` z [ml.md](ml.md) działają obok i służą jako punkt porównania.
