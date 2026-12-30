# Analiza F1 — kontekst projektu

Projekt studencki (ZSSI): analiza korelacji parametrów F1 2025, później trening modelu.
**Cel:** przewidzieć, czy kierowca zmieni opony w ciągu 3 kolejnych okrążeń, oraz opisać wpływ wieku i wymiany opon na tempo. Przewidujemy rzeczywistą decyzję zespołu, nie optymalną strategię. Wcześniejsza neutralna analiza korelacji jest materiałem do EDA.

## Zasady dla wszystkich agentów
- **Kod po angielsku:** nazwy plików, folderów, funkcji, zmiennych, kluczy konfiguracji i plików wynikowych. Po polsku tylko komentarze, opisy i dokumentacja.
- **Jeden plik na etap** w `src/f1_analysis/steps/` (`features`, `eda`, `preprocessing`, `selection`, `models`). Nowy element to funkcja z dekoratorem `@registry...`, dopisana w pliku etapu albo w nowym pliku według `steps/_template.py`. Nie mnóż drobnych plików bez potrzeby. Obowiązuje `docs/pipeline.md`; `docs/archive/` to tylko materiał źródłowy.
- **Branch na zadanie:** `feat/f1-<numer zadania>-<opis>` od aktualnego `main`. Mały PR z tytułem `[04] Opis` i etykietą etapu. Punkty w zadaniu odhaczamy dopiero po scaleniu.
- **Zależności:** jeden `requirements.txt`.
- **Eksperyment = nowy plik** w `config/experiments/`. Nie wpisuj wariantów na sztywno w kodzie.
- **Uruchamiamy w Google Colab.** Nie twierdź, że coś działa, jeśli nie było uruchomione.
- **Bez wycieku danych:** cecha okrążenia t używa tylko danych do t. Cały wyścig należy do treningu albo do walidacji. Imputację, skalowanie, selekcję i balansowanie dopasowuje się wewnątrz foldów. Wyścigi testowe zostają odłożone do końca.
- **Dane:** wszystkie wyścigi z wymianą opon, tylko sesje Race.
- Istniejących notebooków i folderów innych osób nie zmieniaj ani nie przenoś bez prośby. Commit i push tylko na prośbę.

## Pliki
- `run_pipeline.py` (okrążenia, etykiety, wspólna tabela), `fetch_data.py` (pobieranie), `research.py` (lista modułów, EDA, eksperymenty).
- `notebooks/run_pipeline.ipynb` — uruchamianie całości w Colabie.
- `report/` — sprawozdanie LaTeX, jeden plik na rozdział w `report/chapters/`.
- `notebooks/Analiza korelacji parametrow F1 - pelna.ipynb` — główny notebook (cache, katalog parametrów, macierze, ranking par, odporność, tory, nieliniowe, η² kategorii, telemetria próbkowa, wnioski).
- `notebooks/Analiza korelacji parametrow F1 - Emilia Romagna i Dutch.ipynb` — ta sama metoda dla Emilia Romagna + Dutch GP 2025, dane przez bibliotekę `tif1` (te same tabele cache co RAW). Wyniki osobno: `reports_emilia_dutch/`. Nie mieszać z notebookiem „pelna”.
- `raporty/` — raporty zespołu, jeden folder na osobę (`raporty/<imię>/`: README z wnioskami + wykresy PNG); `raporty/emilia/` — wnioski z Emilii i Dutch.
- `notebooks/Austrian and Azerbaijan Grand Prix parameters corelations.ipynb` — oryginał użytkownika (nie ruszać bez prośby).
- `notebooks/archiwum/` — kopie archiwalne (v1 oryginał, v2 hipoteza opon).
- `Raport/` — lokalna kopia wyników (raport_analizy_F1.html + PNG + CSV; CSV są w .gitignore); `Raport/hipoteza_opony/` — wykresy hipotezy opon. Notebook generuje je w `reports/`.
- `Wnioski po analizie/` — `Wnioski.md` (neutralne wnioski), `Analiza_danych.md` (opis EDA), `Hipotezy_i_model.md` (hipoteza opon/pit stopów + plan modelu).
- `Eksploracyjna analiza danych.pdf` — wykład ZSSI o EDA; notebook pokrywa jego elementy (typy atrybutów, statystyki, jakość danych, IR, tabele krzyżowe, wykresy słupkowe/pudełkowe/skrzypcowe/liniowe/rozrzutu/pairplot/heatmapa, wnioski).

## Uruchamianie
- Docelowo **Google Colab** (także z VS Code przez rozszerzenie `google.colab`). Drive: `MyDrive/F1-Research/{cache,reports}`.
- Bez Drive → `/content/F1-Research` (cache nietrwały); lokalnie → `./F1-Research` lub `F1_ROOT`.
- Zakres notebooka „pelna”: Austrian GP + Azerbaijan GP 2025. Pipeline: sezony 2019–2025. Zawsze **tylko Race**.

## Dane (TracingInsights-Archive/2025, surowe JSON)
- `{Event}/Race/{DRV}/laptimes.json` (klucze skrócone: time,s1..s3,compound,stint,life,pos,status,pin,pout,vi1,vi2,vfl,vst,wAT,wTT,…; 'None' jako string), `{lap}_tel.json` → `tel`: time,rpm,speed,gear,throttle,brake,drs(0/1!),distance,DriverAhead,DistanceToDriverAhead,acc_x/y/z,x,y,z.
- `corners.json` (CornerNumber, Distance), `weather.json`, `rcm.json`, `drivers.json`.
- TrackStatus: 1 zielona, 2 żółta, 4 SC, 5 czerwona, 6/7 VSC.
- RAW pobierany raz (sparse clone do temp) → parquet w `cache/2025/`; `PARSER_VERSION` podbić przy zmianie liczenia cech.

## Konwencje
- Komentarze i markdown po polsku; wykresy matplotlib/seaborn; kolory torów: Austria `#2a78d6`, Baku `#eb6834`.
- Główne korelacje liczone na czystych okrążeniach (`Clean`); pary „definicyjne” oznaczane osobno.
