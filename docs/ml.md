# Czy w ciągu trzech okrążeń nastąpi wymiana opon?

Po zakończeniu okrążenia model ocenia, czy kierowca zjedzie na wymianę opon w ciągu trzech kolejnych okrążeń. Jeden zjazd może dać kilka dodatnich okien prognozy. Model opisuje decyzje zespołów. Nie rozstrzyga, kiedy zjazd byłby optymalny.

## Pierwsze uruchomienie

W katalogu repozytorium, w środowisku z Pythonem 3.11+, wykonaj dwa polecenia.

```bash
python -m pip install -r requirements-ml.txt
python run_pipeline.py --config config/synthetic.toml --stage train
```

Przykład syntetyczny sprawdza cały proces na dziewięciu obserwacjach. Do obliczeń na rzeczywistych danych potrzebujesz [lokalnych plików czterech wyścigów](development.md#pliki-wejściowe-dla-pilotażu). Wykonaj wtedy `python run_pipeline.py --config config/pilot.toml --stage train`. Ponowne uruchomienie wykorzysta poprawne wyniki. Opcja `--force` przeliczy cały przebieg.

W [notebooku uruchomieniowym](../notebooks/run_pipeline.ipynb) ustaw `config_file` na wybraną ścieżkę, `stage = "train"` i `batch = ""`. W [notebooku predykcji](../notebooks/predict.ipynb) wskaż ten sam katalog danych i ustaw `version` na `synthetic-v1` albo `pilot-v1`. Zmień dwa przykłady w tabeli `observations`, aby sprawdzić wynik i alarm bez ponownego treningu.

## Jak czytać wyniki pilotażu

W każdym z czterech podziałów trenujemy na trzech GP i sprawdzamy model na czwartym. Na tych samych 3257 oknach prognozy mamy 302 dodatnie etykiety. **Wybieramy najwyższą średnią AP** z czterech wyścigów, z taką samą wagą każdego GP. Dla każdego wariantu dobieramy jeden próg maksymalizujący F1 na połączonych prognozach walidacyjnych. Przy remisie wybieramy wyższy próg. Liczymy alarm, gdy wynik jest równy progowi lub go przekracza.

| Wariant | Średnia AP ± odch. std. | Próg | F1 | Precyzja | Czułość |
|---|---:|---:|---:|---:|---:|
| Częstość klasy w treningu | 0,0905 ± 0,0283 | 0,0777 | 0,1697 | 0,0927 | 1,0000 |
| Regresja logistyczna | 0,3064 ± 0,0511 | 0,3188 | 0,1994 | 0,1220 | 0,5464 |
| **Regresja z SelectKBest** | **0,3364 ± 0,0566** | 0,1935 | 0,2567 | 0,1646 | 0,5828 |
| Dodatkowa diagnostyka bez telemetrii | 0,3657 ± 0,0991 | 0,1521 | 0,3453 | 0,2312 | 0,6821 |

Wśród trzech pierwotnych wariantów wygrała regresja z selekcją. Z 1069 alarmów aż 893 były fałszywe. Wynik mocno zależy od toru.

| GP 2025 | AP | Alarmy / obserwacje | Trafienia / dodatnie okna |
|---|---:|---:|---:|
| Austria | 0,3159 | 153 / 947 | 40 / 91 |
| Azerbejdżan | 0,3434 | 138 / 739 | 35 / 47 |
| Las Vegas | 0,2649 | 708 / 708 | 48 / 48 |
| Katar | 0,4216 | 70 / 863 | 53 / 116 |

**W Las Vegas obie regresje z dostępem do telemetrii alarmowały za każdym razem.** W tym podziale tylko Katar dostarczał pomiary prędkości do treningu. Selektor wybrał m.in. średnią prędkość minimalną w zakrętach. Po zauważeniu problemu dodaliśmy kontrolę poza rankingiem. Regresja bez obu cech prędkości, z własnym progiem, zgłosiła w Las Vegas 100 alarmów i wykryła 30 z 48 dodatnich okien. W kolejnym eksperymencie warto zaplanować porównanie z telemetrią i bez niej na większej liczbie torów z pełnym pokryciem.

To wyniki rozwojowe. Do wyboru modelu i progu użyliśmy tych samych prognoz, na których raportujemy F1. Niezależny zbiór testowy pozostaje do wyznaczenia.

## Co wykorzystać we własnym eksperymencie

W katalogu `F1_ROOT/artifacts/<version>/` znajdziesz trzy wyniki. Domyślna wartość `F1_ROOT` to `F1-Research` w repozytorium.

| Plik | Zawartość |
|---|---|
| `cv/predictions.parquet` | Jeden wiersz na `RaceId`, `DriverId`, `LapNumber`, z etykietą, numerem podziału i wynikiem każdego wariantu dla klasy 1 |
| `metrics/metrics.json` | Wersje, skróty danych i podziałów, ranking, pełne progi, macierze pomyłek w układzie `[[TN, FP], [FN, TP]]`, wyniki według GP, wybrane kolumny i czasy |
| `train/model.joblib` | Wybrany pipeline dopasowany ponownie do całego zbioru rozwojowego, schemat wejścia, próg i wersje |

W [ml.py](../src/f1_analysis/ml.py) funkcja `build_model` składa pipeline. W każdym podziale wyłącznie dane treningowe wyznaczają mediany, skalowanie, najczęstszą mieszankę, kodowanie kategorii i selekcję. Wariant `logistic_kbest` odrzuca stałe kolumny i wybiera trzy według testu F. Po treningu na wszystkich czterech GP zostały `TyreLife`, `Compound_HARD` i `Compound_MEDIUM`, czyli dwie cechy źródłowe. Podczas walidacji wybór może być inny.

Aby zmienić liczbę kolumn po kodowaniu, dopisz do kopii konfiguracji poniższą sekcję. Nadaj też nową wartość `version` na początku pliku, żeby zachować poprzednie wyniki.

```toml
[stages.cv]
k = 3
```

Do predykcji przekaż siedem [cech kwalifikującego się okrążenia](development.md#jak-czytać-etykiety-i-historię) bez etykiety i identyfikatorów kierowcy oraz GP. Brak trendu lub telemetrii oznacz przez `None`. **Wczytuj wyłącznie zaufane modele** w tym samym środowisku. Plik joblib może wykonać kod. [Funkcja odczytu](../src/f1_analysis/prediction.py) sprawdza spójność pliku z manifestem i wersje bibliotek.
