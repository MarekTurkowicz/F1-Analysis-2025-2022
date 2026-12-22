# Jak porównujemy modele

**Wersja robocza v0.1 · 22.12.2026**

Wybieramy model według **Average Precision (AP)**. Dla wybranego modelu ustalamy próg alarmu według **F1 dla klasy wymiany**. Obserwacja odpowiada jednemu kierowcy po jednym okrążeniu. [Definicja etykiety](problem_and_hypotheses.md) i [kontrakt danych](data_contract.md) obowiązują wszystkie warianty.

## 1. Rozdziel próby techniczne od oceny

- Przykładowe sekwencje i [cztery wyścigi pilotażowe](data_inventory.md) służą do kontroli działania. Ich wyniki nie są oceną generalizacji. Wyścigi użyte do projektowania reguł i wcześniejszych analiz zachowaj po stronie rozwojowej.
- Przed EDA względem etykiet w #6 zapisz w `splits.json` wersje zbioru i etykiet, seed, listy `RaceId` dla treningu i testu oraz listy treningowe i walidacyjne każdego foldu. Grupa obejmuje cały wyścig ze wszystkimi kierowcami i stintami. Same nazwy torów się powtarzają, więc klucz zawiera rok.
- Sprawdź, czy podziały są rozłączne, obejmują zaplanowane wyścigi oraz zawierają obie klasy. Każdy wiersz rozwojowy musi trafić do walidacji dokładnie raz w ramach jednego przebiegu CV. Raportuj liczbę wyścigów, obserwacji, wymian, etykiet dodatnich i nieznanych osobno.
- Poprzednie prace obejmują analizę strategii 2024–2025. Sam audyt techniczny nie dyskwalifikuje wyścigu, ale trzeba odnotować wcześniejsze użycie jego wyników. Jeżeli brakuje nowych grup do niezależnego testu, uzupełnij dane albo jawnie opisz ograniczenie. Podział nie został jeszcze zamrożony.

## 2. Porównaj konfiguracje na jednakowych warunkach

1. Na zbiorze rozwojowym przygotuj grupowe podziały według `RaceId`. Preferuj `StratifiedGroupKFold`, jeżeli pozwala zachować sensowny udział obu klas. Alternatywą jest `GroupKFold`. Przy zbyt małym pokryciu zmniejsz liczbę foldów lub rozszerz zbiór przed zamrożeniem. Nie rozdzielaj pojedynczego wyścigu.
2. Uruchom `DummyClassifier(strategy="prior")` i regresję logistyczną z pełnym zestawem dostępnych cech. Następnie dodaj drzewo, las losowy i selektory. Dla każdego porównania zachowaj ten sam zestaw wierszy. Pokrycie telemetrii opisuj osobno.
3. Imputację, kodowanie, skalowanie, selekcję i ewentualne próbkowanie dopasowuj tylko na części treningowej foldu. Całość zamknij we wspólnym pipeline. Nie zapisuj globalnie dopasowanych transformacji przed CV.
4. Użyj ciągłych wyników dla klasy 1. W `GridSearchCV` przekaż zapisane podziały i ustaw `scoring={"ap": "average_precision", "roc": "roc_auc"}` oraz `refit="ap"`. Porównuj średnią arytmetyczną AP po foldach, pokazuj wynik każdego foldu, rozrzut i udział klasy 1. Wartość AP obliczaj przez `average_precision_score`, bez trapezowej interpolacji krzywej.
5. Przed obejrzeniem rankingu w #12 zapisz dopuszczalny spadek AP dla prostszego wariantu. Porównuj liczbę cech źródłowych osobno od liczby kolumn po kodowaniu. Wybór dotyczy tylko zbadanych wariantów. Wyniki użyte do strojenia są rozwojowe.

## 3. Zamroź próg alarmu

Dla wybranej konfiguracji odtwórz predykcje walidacyjne ze wszystkich foldów. Każdy wynik musi pochodzić z modelu, który nie trenował na tym wyścigu. Zachowaj klucz wiersza, fold, prawdziwą etykietę i wynik dla klasy 1.

Dla każdego unikalnego poziomu wyniku sprawdź regułę `alarm = wynik >= próg`. Wybierz próg maksymalizujący F1 klasy 1 na połączonych predykcjach walidacyjnych. Przy remisie proponujemy wyższy próg, żeby ograniczyć liczbę alarmów. Zapisz próg razem z konfiguracją. F1 dotyczy okien prognozy. Kilka kolejnych trafień może odpowiadać jednej wymianie.

## 4. Wykonaj jedną ocenę końcową

Po ustaleniu konfiguracji i progu dopasuj pipeline na wszystkich danych rozwojowych. Otwórz odłożone wyścigi dopiero w #13. Raportuj AP, F1, precision, recall, balanced accuracy, accuracy, ROC-AUC, macierz pomyłek i krzywą precision–recall. Pokaż wyniki łączne, per wyścig i dla punktu odniesienia. Przy braku jednej klasy zaznacz brak możliwości sensownego porównania metryk rankingowych w tej grupie.

Zapisz wersje danych i bibliotek, podziały, parametry, czasy, próg, wyniki, predykcje z kluczami i pełny pipeline. Sprawdź zgodność predykcji przed i po wczytaniu. Po obejrzeniu testu nie zmieniaj reguł, cech ani progu na podstawie jego wyniku.
