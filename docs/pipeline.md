# Pipeline: jak działa i jak go uzupełniać

**Pytanie projektu:** czy kierowca zmieni opony w ciągu 3 kolejnych okrążeń? Przewidujemy rzeczywistą decyzję zespołu, a nie najlepszy moment zjazdu.

```
pobieranie -> okrążenia -> etykiety -> tabela cech -> EDA
                                                   -> eksperymenty (preprocessing, selekcja, model)
```

Wszystko uruchamia jeden notebook w Colabie: [run_pipeline.ipynb](../notebooks/run_pipeline.ipynb).

## Dane i modele

Sześć osób pracuje na jednym folderze `F1-DATABASE` na Drive. Linku do niego nie wpisujemy do repozytorium.

- **Bez liczenia od nowa:** każdy wynik ma odcisk danych, ustawień i kodu. Gdy odcisk się zgadza, notebook pomija liczenie, niezależnie od tego, kto policzył wynik.
- **Inne parametry modelu** wpisz w nowym pliku eksperymentu z własnym `name`, np. sekcja `[grids.forest]` i linia `max_depth = [4, 8]`. Poprzednie wyniki zostaną obok.
- **Nowa metoda** to nowy wariant w eksperymencie, więc liczy się tylko ona.
- **Nowa cecha lub etykieta** zmienia tabelę, więc eksperymenty na niej trzeba policzyć ponownie. Pracuj wtedy na własnej `VERSION`, a do `full-v1` wejdzie po scaleniu do `main`. Pobrane wyścigi są wspólne dla wszystkich wersji.
- **Inne wersje bibliotek** w Colabie też oznaczają ponowne liczenie.
- **Jeden eksperyment liczy naraz jedna osoba**, bo dwie zapisywałyby te same pliki.

Po scaleniu do `main` wszyscy otwierają ten sam notebook: [otwórz w Colabie](https://colab.research.google.com/github/MarekTurkowicz/F1-Analysis-2025-2022/blob/main/notebooks/run_pipeline.ipynb). Każdy ma własną sesję, więc można liczyć różne etapy jednocześnie.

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
