# Uruchamianie etapów analizy F1

[Zadanie #4](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/4) · [notebook](../notebooks/run_pipeline.ipynb) · [konfiguracja przykładu](../config/demo.toml) · [konfiguracja czterech wyścigów](../config/pilot.toml)

Runner wykonuje operacje osobno dla każdego wyścigu. Notebook wywołuje ten sam program co terminal, w nowym procesie Pythona. Zmiany kodu modułów działają bez restartu kernela. Papermill jest opcjonalny i służy do automatycznego uruchomienia notebooka z parametrami.

## Pierwsze uruchomienie

Użyj Pythona 3.11+ oraz `python -m pip install -r requirements.txt` w środowisku wirtualnym. Polecenia wykonuj w katalogu repozytorium.

| Cel | Polecenie |
|---|---|
| Przykład syntetyczny | `python run_pipeline.py` |
| Tylko tabela okrążeń | `python run_pipeline.py --stage laps` |
| Podsumowanie z kontrolą zależności | `python run_pipeline.py --stage summary` |
| Przeliczenie wybranego planu od początku | `python run_pipeline.py --stage summary --force` |
| Jeden rzeczywisty wyścig | `python run_pipeline.py --config config/pilot.toml --batch 2025/qatar` |
| Cztery rzeczywiste wyścigi | `python run_pipeline.py --config config/pilot.toml` |
| Etykiety jednego wyścigu | `python run_pipeline.py --config config/pilot.toml --stage labels --batch 2025/qatar` |
| Zbiór rozwojowy i podziały grupowe | `python run_pipeline.py --config config/pilot.toml --stage dataset` |
| Walidacja i zapis modelu po instalacji `requirements-ml.txt` | `python run_pipeline.py --config config/synthetic.toml --stage train` |

Opcje `--batch` i `--stage` można powtarzać. Domyślnie program wykonuje `laps` i `summary` dla wszystkich partii z konfiguracji. Zależności uruchamiają się przed etapem docelowym, każda najwyżej raz na partię. Zmiana listy wybranych partii nie unieważnia wyników innych wyścigów. Etapy zbiorcze [dataset](development.md) i [train](ml.md) wymagają pełnej konfiguracji co najmniej dwóch wyścigów bez `--batch`.

## Notebook w Colabie lub lokalnie

1. Lokalnie otwórz notebook w repozytorium i wybierz kernel z PyArrow. W czystym środowisku notebook doinstaluje brakujące PyArrow z `requirements.txt`.
2. Aby użyć Colaba z lokalną gałęzią, przygotuj małe archiwum kodu z aktualnego commita.

   ```bash
   git archive --format=zip --output=f1-project.zip HEAD run_pipeline.py requirements.txt requirements-ml.txt config src notebooks/run_pipeline.ipynb notebooks/predict.ipynb
   ```

3. Otwórz `notebooks/run_pipeline.ipynb` w Colabie. W panelu plików prześlij archiwum do `/content` i rozpakuj je w dodatkowej komórce przed uruchomieniem notebooka.

   ```python
   from zipfile import ZipFile
   with ZipFile("/content/f1-project.zip") as archive:
       archive.extractall("/content/f1-project")
   ```

4. Uruchom wszystkie komórki z parametrami domyślnymi. Po pierwszym przebiegu AAA ma dwa wybrane okrążenia i medianę 90,351 s, BBB cztery i medianę 90,2545 s. Ponów komórkę wykonania. Oba etapy powinny zostać pominięte. Pliki w sesji Colaba są tymczasowe.
5. Przy innym położeniu projektu ustaw `project_dir`. Parametry `config_file`, `data_root`, `stage`, `batch` i `force` odpowiadają opcjom terminala. Ścieżka względna do konfiguracji w notebooku jest liczona od katalogu projektu.
6. Do próby ML wybierz `config_file = "config/synthetic.toml"` i `stage = "train"`. Przy brakujących pakietach notebook uruchomi instalację z `requirements-ml.txt`. [Predykcja](../notebooks/predict.ipynb) wymaga dostępu do katalogu wyników i tych samych wersji bibliotek.

## Dane i wyniki

Pierwszeństwo ma `--root`, następnie zmienna środowiskowa `F1_ROOT`, a na końcu `F1-Research` w katalogu projektu. Wskaż katalog nadrzędny dla `cache/` i `artifacts/`. Możesz pracować z dowolnym takim katalogiem lokalnym. Domyślna lokalizacja jest ignorowana przez Git.

- Tryb `synthetic` generuje powtarzalną partię `demo` przy użyciu `seed` z TOML. W danych są wjazd, wyjazd i neutralizacja.
- Tryb `tif1` czyta istniejące pliki `cache/tif1/<rok>_<race>_race.parquet`. Wymagane są tabele sesji Race z czasami w sekundach. Gdy brakuje pliku, program sygnalizuje błąd. Wskaż dostępny wyścig albo uzupełnij cache osobno. Repozytorium nie zawiera rzeczywistych danych.
- Dla pilotażu 2025 oczekiwane liczby okrążeń to Austria 1127, Azerbejdżan 968, Katar 1067 i Las Vegas 886. Pliki źródłowe pozostają bez zmian.

Każdy wynik pojedynczego wyścigu trafia do `artifacts/<version>/<etap>/<rok>/<race>/` razem z własnym `manifest.json`. Wyniki zbiorcze mają osobne katalogi pod `artifacts/<version>/`.

| Etap | Wejście | Wynik |
|---|---|---|
| `laps` | generator lub tabela źródłowa | `laps.parquet` z pełną chronologią, całkowitym LapNumber, RaceId i DriverId. Etap sprawdza sesję, wyścig, kolumny i unikalność kluczy |
| `summary` | wynik `laps` | `summary.json` z liczbą wszystkich okrążeń i dla każdego kierowcy liczbą wybranych okrążeń oraz medianą czasu w sekundach |
| `labels` | wynik `laps` i opcjonalne agregaty telemetrii | `labels.parquet` z pełną historią, zdarzeniami, etykietami i segmentami |
| `dataset` | wyniki `labels` wszystkich wyścigów | `dataset/development.parquet` i `splits/splits.json` z grupami oraz liczebnościami klas |
| `train` | zbiór rozwojowy i podziały | `cv/predictions.parquet`, `metrics/metrics.json` oraz `train/model.joblib` z progiem alarmu |

Podsumowanie uwzględnia dodatnie, skończone czasy po pierwszym okrążeniu, przy statusie dokładnie `1`, bez wjazdu i wyjazdu. Dla mniej niż `min_laps` wybranych okrążeń mediana ma wartość `null`. Filtr służy do kontroli działania. Etap nie ustala etykiet wymiany ani kwalifikacji do zbioru treningowego.

## Sprawdzenie wznowienia

1. Uruchom przykład dwa razy. Przy drugim przebiegu program sprawdza manifest i zawartość pliku wynikowego. Trafienie w cache zachowuje manifest ostatniego sukcesu.
2. Skopiuj `config/demo.toml` do `F1-Research/check.toml` i ustaw tam `min_laps = 3`. Uruchom `python run_pipeline.py --config F1-Research/check.toml`. Tabela powinna zostać użyta ponownie. Podsumowanie przeliczy się i dla AAA zwróci `null`.
3. Ustaw `min_laps = 0` w kopii. Ten sam przebieg powinien zwrócić kod błędu i manifest `failed` dla podsumowania. Przywróć 3 i ponów polecenie. Runner pominie poprawną tabelę i ponowi podsumowanie.

Manifest zawiera opis wejść, wersję danych, konfigurację danego etapu, seed, wersje Pythona i PyArrow, skróty SHA-256 kodu i plików oraz identyfikatory wyników poprzednich etapów. Zmiana zależności przechodzi na dalsze etapy. Zmiana wspólnego runnera lub konfiguracji globalnej unieważnia oba etapy. Inna wartość `version` tworzy osobny katalog.

Operacja zaczyna się od statusu `running`. Program tworzy wynik w katalogu tymczasowym i przenosi go na miejsce przed zapisaniem `success` z liczbą wierszy, czasem wykonania, rozmiarem i sumą kontrolną. Po błędzie wykonanie się zatrzymuje. W poprzedniej lokalizacji może pozostać starszy plik. Korzystaj z etapów przez runner, który weryfikuje pełną ścieżkę zależności. Brak pliku, uszkodzony wynik, niepełny manifest lub status inny niż `success` wymusza ponowienie danego etapu.

Runner jest sekwencyjny. Przy równoczesnej pracy nad tym samym wyścigiem używajcie osobnych katalogów danych lub osobnych wartości `version`. W bieżącej wersji nie ma blokowania zapisów między procesami.

## Jak dodać własny etap

1. Utwórz moduł w `src/f1_analysis/stages/`. Funkcja dostaje `Context` i zwraca liczbę wierszy. Czytaj pliki przez `ctx.inputs`, zapisuj jeden plik do `ctx.output`. Używaj `ctx.options`, `ctx.batch` i `ctx.seed`. W razie błędu zgłoś wyjątek.
2. W `run_pipeline.py` zaimportuj funkcję i dodaj do `STAGES` np. `Stage("quality", check_quality, "quality.json", needs=("laps",))`. Wejście to `ctx.inputs["laps"]`. Jeśli obliczenia wykorzystują dodatkowe moduły lub pliki reguł, podaj ich ścieżki w krotce `helpers`, żeby zmiana unieważniała cache. Dodatkowe pliki danych na wyścig zgłoś przez `extra_inputs`, tak jak w `labels`.
3. Wpisz parametry w sekcji `[stages.quality]` w TOML. Sprawdź wartości w funkcji etapu. Dodaj test z małą partią oraz kontrolę ponownego uruchomienia. Nowy etap można wybrać z terminala i notebooka.

## Testy w czystym środowisku

```bash
python -m pip install -r requirements-notebook.txt
python -m unittest discover -s tests -v
python tests/smoke_notebook.py
```

Test integracyjny uruchamia oba notebooki przez Papermill w sześciu nowych kernelach Jupytera na tymczasowej kopii kodu. Sprawdza pierwszy przebieg, wykorzystanie cache, zmianę parametru wyłącznie w podsumowaniu, budowę syntetycznego zbioru, trening i predykcję bez dostępu do zbioru treningowego. Uruchomienie w usłudze Colab pozostaje do potwierdzenia.
