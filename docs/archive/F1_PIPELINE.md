> **Materiał źródłowy, nie instrukcja.** Obowiązuje [opis pipeline'u](../pipeline.md). Stąd bierzemy pomysły na kolejne elementy.

# F1 Tyre Analysis — kompletny pipeline badawczy

## Cel i zakres
Analiza eksploatacji opon, związku wymiany z tempem oraz predykcja rzeczywistej wymiany w ciągu kolejnych trzech okrążeń (H3). Jeden problem główny: klasyfikacja binarna. H1/H5 są opcjonalnymi eksperymentami, nie osobnymi projektami. Predykcja decyzji zespołu nie jest dowodem optymalności strategii. Analiza przed/po wymianie ma charakter obserwacyjny, nie przyczynowy.

Założenia: Python, Google Colab, notebooki ipynb, GitHub, cache na Drive, przetwarzanie per wyścig, pięć głównych etapów, automatyzacja i wnioski po każdym etapie. Bez bootstrapu, zbiorów rozmytych i przybliżonych. Najpierw działająca nitka MVP, potem rozszerzenia. Nie zmieniać ani nie usuwać istniejących notebooków bez audytu.

## Schemat
```mermaid
flowchart TD
 A[00 Environment] --> B[01 Data Acquisition]
 B --> C[02 EDA]
 C --> D[03 Preprocessing]
 D --> E[04 Feature Selection]
 E --> F[05 Training and Evaluation]
 F --> G[06 Conclusions]
 F --> H[07 Inference]
```
Etapy 00, 06 i 07 są pomocnicze. Podział na etapy jest logiczny: transformacje uczone z danych oraz selekcja muszą być ponownie dopasowywane wewnątrz foldów treningowych.

## 00 — Środowisko i audyt
Cel: powtarzalność i wykorzystanie dotychczasowej pracy.
- [ ] 01_setup.ipynb — instalacja wersjonowanych zależności (fastf1, pandas, pyarrow, scipy, scikit-learn, imbalanced-learn, matplotlib, papermill).
- [ ] 02_configuration.ipynb — sezony, sesje Race, ścieżki, seed, H3, budżet RAM, liczba foldów, konfiguracje eksperymentów.
- [ ] 03_inventory.ipynb — inwentaryzacja istniejących notebooków, cache, wyników, funkcji i schematów tabel; sprawdzenie faktycznej dostępności plików.
- [ ] 04_execution.ipynb — pilotaż uruchamiania notebooków przez Papermill w Colabie; logi, błędy, wznowienie.
- [ ] 99_summary.ipynb — raport gotowości i braków.

Wyjście: requirements.txt, config/*.yaml, inventory.json, raport środowiska. Kryterium: powtarzalne uruchomienie na małym zbiorze bez ręcznego przepisywania ścieżek.

## 01 — Pobieranie i cechowanie danych
Cel: wspólny, zweryfikowany zbiór źródłowy, bez wielokrotnego pobierania.
- [ ] 01_sources.ipynb — katalog źródeł i dostępnych sezonów, warunki udostępniania danych.
- [ ] 02_download.ipynb — pobieranie per sezon/wyścig, cache FastF1, ponawianie błędów, kontrola kompletności.
- [ ] 03_laps_tyres.ipynb — LapNumber, LapTime, Compound, TyreLife, FreshTyre, Stint, PitInTime, PitOutTime, TrackStatus, kierowca, zespół.
- [ ] 04_weather.ipynb — AirTemp, TrackTemp, Humidity, Rainfall, Pressure, WindSpeed; dopasowanie czasowe bez użycia przyszłych pomiarów w predykcji.
- [ ] 05_telemetry.ipynb — prędkość, hamowanie, przepustnica, biegi, cechy zakrętów i obciążeń; agregacja per okrążenie, zwalnianie pamięci po partii.
- [ ] 06_circuit.ipynb — długość toru, zakręty, charakterystyka, identyfikatory; tylko wiarygodne źródła.
- [ ] 07_integration.ipynb — klucze RaceId, DriverId, LapNumber, StintId; kontrola kardynalności joinów.
- [ ] 08_characterization.ipynb — słownik cech: typ, skala, jednostka, źródło, zakres, dostępność w momencie predykcji.
- [ ] 09_validation.ipynb — braki, duplikaty, zakresy, chronologia, spójność stintów, kompletność telemetrii.
- [ ] 10_events_labels.ipynb — identyfikacja potwierdzonych wymian (nie każdy pit stop); etykiety H3 na oryginalnej osi okrążeń przed filtrowaniem.
- [ ] 11_split_manifest.ipynb — zamrożenie grup treningowych i niezależnych wyścigów testowych przed EDA wpływającym na model.
- [ ] 99_summary.ipynb — pokrycie danych, ograniczenia, liczba wyścigów, stintów, wymian i obserwacji.

### Definicja targetu
Moment predykcji: koniec poprawnego okrążenia t, przed decyzją dotyczącą kolejnych okrążeń. y=1, jeśli potwierdzona wymiana nastąpi na t+1, t+2 lub t+3; y=0, jeśli pełny horyzont jest obserwowalny i nie ma wymiany. Niepewne zdarzenia, przerwane obserwacje i niepełny horyzont bez potwierdzonego zdarzenia oznaczać jako nieznane, nie automatycznie jako 0. Ustalić jednolitą konwencję przypisania wymiany do okrążenia pit-in. Nie wykorzystywać przyszłych informacji jako cech. Wymiany podczas neutralizacji oznaczyć; dla głównego wariantu normalnego tempa wykluczyć horyzonty zakłócone neutralizacją i jawnie opisać tę populację.

Wyjście: partycjonowane Parquet, events.parquet, labels.parquet, data_dictionary.csv, quality_report.csv, splits.json, manifest.json. Dane surowe pozostają nienaruszone.

## 02 — EDA
Cel: poznanie danych, uzasadnienie preprocessingu i wyboru cech. Analizy wpływające na decyzje modelowe tylko na danych rozwojowych; test pozostaje odłożony.

| Notebook / krok | Metody | Rezultat |
|---|---|---|
| 01_overview | shape, typy, liczebności per tor, kierowca, stint, mieszanka | profil zbioru |
| 02_descriptive | średnia, mediana, wariancja, IQR, percentyle, skośność, kurtoza | statystyki |
| 03_distributions | histogram, KDE, ECDF, boxplot, violin, QQ | rozkłady |
| 04_missing | odsetki braków, wzorce współwystępowania, braki per wyścig | mapa braków |
| 05_duplicates | duplikaty pełne i kluczy, konflikty rekordów | raport |
| 06_outliers | IQR, MAD, z-score, kontekst wyścigowy | kandydaci do weryfikacji |
| 07_class_analysis | proporcje H3, rozkłady cech per klasa, tabele krzyżowe | ocena niezbalansowania |
| 08_linear | Pearson, scatter, heatmap | zależności liniowe |
| 09_monotonic | Spearman, Kendall | zależności monotoniczne |
| 10_nonlinear | Mutual Information, Distance Correlation, LOWESS | zależności nieliniowe |
| 11_categorical | Cramér V, eta squared, porównania grup | związki kategorii |
| 12_partial | korelacje częściowe z kontrolą LapNumber i innych uzasadnionych zmiennych | zależności warunkowe |
| 13_multicollinearity | VIF, grupy skorelowanych cech | redundancja |
| 14_temporal | ACF/PACF, lag plots, rolling trends w ciągłych segmentach | uzasadnienie cech historycznych |
| 15_tyre_degradation | tempo względem wieku opon, mieszanki i warunków; regresja, opcjonalnie efekty mieszane | profile degradacji |
| 16_before_after | porównanie czystych okrążeń przed/po wymianie, np. 3 lub 5; wykluczenie pit-in/out i neutralizacji | obserwowana poprawa tempa |
| 17_cross_race | porównanie siły i znaku zależności między wyścigami, dry/wet | stabilność |
| 18_statistical_tests | testy dobrane do skali, zależności i założeń; wielkości efektu, korekta wielokrotnych testów | weryfikacja hipotez |
| 19_pca_optional | PCA na skalowanych danych rozwojowych | wizualizacja struktury |
| 99_summary | synteza wyników i decyzji | conclusions.md |

Nie traktować kolejnych okrążeń jako niezależnych próbek w testach statystycznych. Nie uśredniać bezrefleksyjnie korelacji per wyścig jako korelacji globalnej. Dry/Wet to przekroje analizy, nie obowiązkowo osobne modele. Brak danych mokrych raportować zamiast sztucznie tworzyć próbki.

Wyjście: statistics.parquet, correlations.parquet, rankings.csv, figures/, decisions.yaml, conclusions.md. Każdy wniosek zawiera dowód, ograniczenie i decyzję dla następnego etapu.

## 03 — Preprocessing i inżynieria cech
Cel: przygotowanie danych do uczciwego trenowania.
- [ ] 01_cleaning — usunięcie rzeczywistych duplikatów, błędnych pomiarów, ujednolicenie jednostek.
- [ ] 02_race_filtering — wykluczenie SC/VSC, czerwonych flag, pit-in/out, niepoprawnych okrążeń; rygorystyczny wariant green flag, opcjonalna analiza restartów.
- [ ] 03_segments — identyfikacja ciągłych segmentów per kierowca, wyścig i stint; żadnego shift/rolling przez luki, zmianę opon czy SC. TyreLife zachowuje rzeczywisty wiek.
- [ ] 04_missing — porównanie usuwania, mediany/dominanty, KNN/IterativeImputer (opcjonalnie); brak targetu nie podlega imputacji.
- [ ] 05_outliers — odróżnienie błędów od prawidłowych ekstremów; opcjonalne IQR/MAD/Isolation Forest, dopasowanie na treningu.
- [ ] 06_features — PaceDelta, PaceLoss, RollingLapTime3/5, PaceTrend, PaceVolatility, CornerSpeedLoss, SectorTimeLoss, RaceProgress, interakcje wieku i temperatury, skumulowane obciążenia z dostępnych pomiarów. Tylko dane dostępne do chwili t.
- [ ] 07_encoding — OneHotEncoder(handle_unknown='ignore'), OrdinalEncoder tylko dla uzasadnionego porządku.
- [ ] 08_scaling — passthrough, StandardScaler, RobustScaler, MinMaxScaler; opcjonalne transformacje rozkładów.
- [ ] 09_imbalance — baseline bez balansowania, class_weight, RandomOverSampler/UnderSampler, opcjonalnie SMOTENC dla mieszanych danych; nie tworzyć nierealistycznych kombinacji kategorii. Resampling wyłącznie w treningowych foldach imblearn Pipeline.
- [ ] 10_cv — GroupKFold lub StratifiedGroupKFold per RaceId; w razie małej liczby wyścigów zmniejszyć k, ewentualnie LeaveOneGroupOut. Dla predykcji przyszłych sezonów rozważyć chronologiczny podział grup.
- [ ] 11_export — kompaktowy zbiór modelowy Parquet, słownik cech, identyfikatory grup i konfiguracje transformacji.
- [ ] 99_summary — liczebności przed/po, decyzje i ryzyko leakage.

Nie dopasowywać imputacji, skalowania, PCA, selekcji ani resamplingu globalnie przed CV. Nie używać końcowej długości stintu, przyszłej mieszanki, przyszłego czasu pit stopu, przyszłego tempa ani informacji o faktycznym końcu wyścigu jako cech. Zbiór modelowy może zawierać metadane do audytu, ale nie przekazywać ich automatycznie do X.

## 04 — Feature Selection
Cel: najmniejszy użyteczny zestaw cech spośród sprawdzonych wariantów, nie gwarantowane globalne minimum.
- [ ] 01_baseline_features — pełny dozwolony zestaw i prosty zestaw TyreLife/Compound/RaceProgress.
- [ ] 02_variance — VarianceThreshold, stałe cechy.
- [ ] 03_redundancy — korelacje, VIF, wybór reprezentantów grup.
- [ ] 04_filter — Mutual Information, ANOVA F-test, chi-square tylko dla nieujemnych cech, SelectKBest/SelectPercentile.
- [ ] 05_wrapper — RFE, RFECV, Sequential Forward/Backward Selection; walidacja grupowa również w wewnętrznych podziałach.
- [ ] 06_embedded — Logistic Regression L1/ElasticNet, SelectFromModel, drzewa; uwzględnić obciążenie impurity importance.
- [ ] 07_pca_optional — porównanie redukcji wymiarowości, nie mylić składowych z oryginalnymi cechami.
- [ ] 08_feature_sets — top 3/5/10/15/all oraz zestawy tematyczne: opony, pogoda, tempo, telemetria, kombinacje; liczyć oryginalne atrybuty osobno od kolumn po one-hot.
- [ ] 09_comparison — porównanie jakości CV, czasu i stabilności wyboru cech między foldami.
- [ ] 10_minimal_set — najmniejszy zestaw w ustalonej przed eksperymentem tolerancji, np. 0.01 PR-AUC od najlepszego wyniku walidacyjnego (propozycja do zatwierdzenia).
- [ ] 99_summary — ranking, uzasadnienie, ograniczenia.

Wyjście: feature_sets.json, selection_results.csv, feature_stability.csv, figures/, conclusions.md. Selekcja zależna od danych dopasowywana wewnątrz CV; końcowy zestaw dopasowany na całym treningu dopiero po wyborze konfiguracji.

## 05 — Trenowanie i ewaluacja modeli
Cel: automatyczne eksperymenty, udokumentowane próby poprawy i niezależna ocena.
- [ ] 01_baseline — DummyClassifier i prosta reguła wieku opon; próg reguły dobierany tylko na treningu.
- [ ] 02_logistic — LogisticRegression, model interpretowalny.
- [ ] 03_tree — DecisionTreeClassifier.
- [ ] 04_forest — RandomForestClassifier.
- [ ] 05_boosting — HistGradientBoosting lub XGBoost.
- [ ] 06_knn — KNeighborsClassifier.
- [ ] 07_svm — SVC, skalowanie, kontrola kosztu.
- [ ] 08_mlp_optional — MLPClassifier lub SciKeras, jeśli uzasadnione.
- [ ] 09_grid_search — GridSearchCV z grupami, wieloma metrykami, ograniczonym n_jobs i pre_dispatch; najpierw mała siatka.
- [ ] 10_improvement — porównanie baseline, zmian preprocessingu, balansowania, nowych cech, selekcji i tuningu przy identycznych splitach.
- [ ] 11_threshold — dobór progu klasyfikacji na predykcjach walidacyjnych, nigdy na teście.
- [ ] 12_evaluation — końcowa ocena zamrożonych konfiguracji na odłożonych wyścigach.
- [ ] 13_error_analysis — FP/FN, wyniki per tor, mieszanka, dry/wet, wiek opon, wykrycie wymiany na poziomie zdarzenia i wyprzedzenie alarmu.
- [ ] 14_interpretation — współczynniki, permutation importance na danych walidacyjnych, opcjonalnie SHAP i PDP; interpretacja nie oznacza przyczynowości.
- [ ] 15_comparison — zestawienie modeli, jakości, czasu, pamięci i liczby cech; learning curves z grupami.
- [ ] 16_export — zapis wytrenowanego pipeline'u, schematu wejścia, progu, wersji bibliotek, konfiguracji i metryk.
- [ ] 99_summary — wnioski, nieudane próby, ograniczenia.

### Metryki
Główna proponowana: Average Precision (AP, podsumowanie krzywej precision-recall; nie utożsamiać z każdą definicją PR-AUC). Dodatkowo ROC-AUC, F1, precision, recall, specificity, balanced accuracy, accuracy, MCC, confusion matrix, Brier score i wykres kalibracji, jeśli dostępne prawdopodobieństwa. Raportować średnią i odchylenie wyników CV oraz wyniki testowe. Przy braku jednej klasy w foldzie odpowiednie metryki mogą być niezdefiniowane; nie ukrywać tego.

### Przykładowe siatki hiperparametrów
| Model | Parametry |
|---|---|
| LogisticRegression | C: 0.1, 1, 10; class_weight: None, balanced |
| DecisionTree | max_depth: 3, 5, 10; min_samples_leaf: 5, 20 |
| RandomForest | n_estimators: 50, 100, 200; max_depth: 5, 10, None; min_samples_leaf: 2, 5 |
| KNN | n_neighbors: 5, 15, 30; weights: uniform, distance |
| SVC | C: 0.1, 1, 10; kernel: linear, rbf |
| Boosting | learning_rate: 0.03, 0.1; max_depth: 3, 5 (dostosować do biblioteki) |

Nie wykonywać bez ograniczeń iloczynu wszystkich wariantów. Najpierw baseline i małe siatki, potem rozszerzenia na podstawie wyników. GridSearchCV wybiera konfigurację na CV, a niezależny test służy do końcowej oceny, nie do dalszego strojenia.

Wyjście: cv_results.csv, experiments.parquet, predictions.parquet, metrics.json, model_comparison.csv, best_pipeline.joblib, input_schema.json, figures/, conclusions.md.

## 06 — Podsumowanie i prezentacja
- [ ] Zebrać wnioski z etapów, wykresy, tabele, hipotezy potwierdzone/odrzucone/nierozstrzygnięte.
- [ ] Porównać wpływ poszczególnych zmian przy stałym podziale danych.
- [ ] Pokazać minimalny użyteczny zestaw cech i jego kompromis jakości/kosztu.
- [ ] Opisać ograniczenia: paliwo, ruch, strategia, różnice torów, brak bezpośredniego pomiaru zużycia opon, selekcja czystych okrążeń.
- [ ] Przygotować raport i prezentację na podstawie zapisanych wyników, bez ponownego trenowania.

## 07 — Inference
- [ ] predict.ipynb — wczytanie zaufanego zapisanego pipeline'u, walidacja schematu, przygotowanie cech dostępnych w chwili predykcji, zwrócenie klasy i prawdopodobieństwa (jeśli model je obsługuje).
- [ ] demo.ipynb — przykład na odłożonym wyścigu, wykres prawdopodobieństwa wymiany w czasie i rzeczywistych zdarzeń.
- [ ] Wyjaśnić różnicę między prawdopodobieństwem pojedynczej predykcji a metryką jakości całego modelu.

## Automatyzacja, struktura i cache
```text
run_pipeline.ipynb
00_environment/
01_data_acquisition/
02_eda/
03_preprocessing/
04_feature_selection/
05_training_evaluation/
06_summary/
07_inference/
config/
shared/
tests/
archive/
requirements.txt
README.md
```
Każdy etap ma notebooki, output/ (lub odpowiadający katalog na Drive), manifest.json i conclusions.md. Wspólne funkcje w shared/; notebooki są wykonywalnymi jednostkami dokumentującymi metody. Runner odczytuje jawny graf zależności z config/pipeline.yaml; dodanie notebooka wymaga deklaracji wejść, wyjść i zależności, nie tylko wrzucenia pliku. Papermill wykonuje notebooki, sklearn/imblearn Pipeline odpowiada za transformacje ML, GridSearchCV za eksperymenty.

Manifest: stage, operation, race_id, input_hash, code_hash, config_hash, dependency_versions, status, outputs, row_count, runtime. Cache ważny tylko przy zgodności wszystkich istotnych wejść i istnieniu poprawnych wyjść. Zapis atomowy; błędny etap blokuje zależne kroki. Nowy wyścig przelicza lokalne partycje i zależne agregaty/model; nowa wizualizacja nie wymaga treningu. Globalne statystyki aktualizować poprawnie z danych lub wystarczających statystyk, nie przez prostą średnią lokalnych wyników.

Dane: surowa telemetria i cache na Drive; oczyszczone partycje Parquet na Drive; małe zbiory modelowe i wyniki na GitHubie tylko jeśli pozwalają na to warunki redystrybucji i rozmiar. Trening pobiera gotowy wersjonowany zbiór, nie pełną telemetrię. Wczytywać tylko potrzebne kolumny/partycje. Nie zakładać, że wszystkie algorytmy wspierają uczenie partiami; dla GridSearchCV ograniczać zbiór, liczbę procesów i siatkę.

## Standard notebooka
1. Cel i pytanie badawcze.
2. Metoda i uzasadnienie.
3. Wejścia, wersje i konfiguracja.
4. Implementacja i kontrola jakości.
5. Wyniki i wizualizacje.
6. Interpretacja, ograniczenia, decyzje.
7. Eksport i manifest.

## Testy i kryteria odbioru
- [ ] Ponowne uruchomienie bez zmian nie pobiera ani nie przelicza zbędnych danych.
- [ ] Zmiana konfiguracji unieważnia odpowiednie zależności.
- [ ] Brak duplikatów kluczy i niekontrolowanych joinów.
- [ ] Pit stop bez wymiany nie generuje pozytywnej etykiety.
- [ ] Wymiana tej samej mieszanki może być wykryta; niepewne przypadki oznaczone.
- [ ] H3 poprawnie obsługuje koniec wyścigu, DNF i luki.
- [ ] Brak cech z przyszłości i przechodzenia rolling przez SC/stint.
- [ ] Brak wspólnych RaceId między treningiem i testem; resampling i selekcja wewnątrz CV.
- [ ] Zapisany model po ponownym wczytaniu zwraca zgodne predykcje.
- [ ] Każdy eksperyment ma identyfikator, konfigurację, wersję danych, metryki i wniosek.

## Kolejność implementacji
MVP: audyt → jeden mały zestaw wyścigów → etykiety i podział → podstawowe EDA → filtrowanie i kilka cech → SelectKBest → Dummy/Logistic/RandomForest → mały GridSearchCV → ewaluacja → zapis i demo. Jeśli liczba wyścigów nie wystarcza do niezależnego testu i CV, rozszerzyć dane przed oceną jakości.

Rozszerzenie 1: więcej wyścigów, zaawansowane EDA, analiza przed/po, cechy czasowe, balansowanie.
Rozszerzenie 2: dodatkowe selektory, modele, tuning, interpretacja i porównania warunków.
Rozszerzenie 3: raport, prezentacja i optymalizacja czasu/pamięci.

## Materiały prowadzącego
- https://www.kaggle.com/code/pmarcelino/comprehensive-data-exploration-with-python
- https://www.kaggle.com/code/gpreda/santander-eda-and-prediction
- https://www.kaggle.com/code/ash316/eda-to-prediction-dietanic
- https://www.kaggle.com/code/startupsci/titanic-data-science-solutions
- https://scikit-learn.org/stable/modules/preprocessing.html
- https://scikit-learn.org/stable/modules/outlier_detection.html
- https://scikit-learn.org/stable/modules/feature_selection.html
- https://scikit-learn.org/stable/modules/cross_validation.html
- https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GridSearchCV.html
- https://imbalanced-learn.org/stable/

## Instrukcja dla Codexa
Najpierw przeanalizuj repozytorium i dopasuj powyższą specyfikację do istniejących implementacji. Nie zakładaj dostępności cache ani wyników bez sprawdzenia. Zachowaj oryginalne notebooki. Implementuj etapami, testuj MVP, zapisuj decyzje i rozszerzaj metody dopiero po działającym przebiegu. Nie pushuj zmian bez zgody użytkownika.

Status dokumentu: plan implementacyjny, nie raport wykonanych obliczeń. Nazwy notebooków, siatki, główna metryka i tolerancja selekcji są propozycjami. Aktualny stan repozytorium i materiały pod linkami nie były ponownie weryfikowane podczas tworzenia tego pliku.
