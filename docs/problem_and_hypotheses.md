# Czy kierowca zmieni opony w ciągu trzech okrążeń?

**Propozycja v0.1 do przeglądu zespołu · 22.12.2026 · [F1-01](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/issues/2)**

Po ukończeniu okrążenia `t` szacujemy prawdopodobieństwo, że na okrążeniu `t+1`, `t+2` albo `t+3` kierowca zjedzie do boksu na wymianę kompletu opon. Zdarzenie przypisujemy do okrążenia wjazdu. Wyjazd może wypaść już poza oknem.

Model ma odtwarzać obserwowane decyzje zespołów. Trafna prognoza nie rozstrzyga, czy zjazd poprawił czas lub pozycję. Symulacja optymalnej strategii z [PR #17](https://github.com/MarekTurkowicz/F1-Analysis-2025-2022/pull/17) odpowiada na osobne pytanie.

**Uzgodnione metryki** — Average Precision (AP) do wyboru modelu i F1 dla klasy wymiany do oceny progu alarmu. **Do zatwierdzenia w zespole** pozostają horyzont trzech okrążeń, przypisanie zdarzenia do wjazdu i poniższe reguły dla niepełnych danych. Przed eksperymentami zapisujemy zaakceptowaną wersję.

## Przykład ręczny · Katar 2025, VER

Na okrążeniu 7 kierowca wjeżdża na oponach MEDIUM w wieku 7 okrążeń. Na 8 wyjeżdża na MEDIUM o wieku 1, a numer stintu rośnie z 1 do 2. Stint to odcinek jazdy na jednym komplecie. Sama nazwa mieszanki ukryłaby tę wymianę.

| Koniec okrążenia | Co widać w chwili prognozy | Trzy kolejne okrążenia | Etykieta i użycie |
|---:|---|---|---|
| 3 | MEDIUM, wiek 3, zielona flaga | 4–6 | 0, brak wymiany |
| 4 | MEDIUM, wiek 4, zielona flaga | 5–7 | 1, wjazd na 7 potwierdzony na 8 |
| 5 | MEDIUM, wiek 5, zielona flaga | 6–8 | 1, ten sam zjazd |
| 6 | MEDIUM, wiek 6, zielona flaga | 7–9 | 1, ten sam zjazd |
| 7–10 | wjazd, wyjazd i neutralizacja | — | bez prognozy, zachowujemy historię zdarzeń |
| 11 | MEDIUM, wiek 4, zielona flaga | 12–14 | 0, początek nowego segmentu historii |
| 28 | MEDIUM, wiek 21 | 29–31 | 0, kolejny zjazd jeszcze poza oknem |
| 29–31 | MEDIUM, wiek 22–24 | odpowiednio 30–32, 31–33, 32–34 | 1, na 32 wjazd, na 33 HARD |

W przykładzie jeden zjazd daje trzy dodatnie obserwacje. Okrążenia 4–6 pozostają w tej samej grupie walidacyjnej. Informacja o neutralizacji na 7 nie jest dostępna na 4–6.

## Kiedy uznajemy wymianę

Najpierw porządkujemy pełną tabelę po wyścigu, kierowcy i okrążeniu. Dla okrążenia `j` szukamy wjazdu na `j` oraz późniejszego wyjazdu na `j+1` tego samego kierowcy. Sprawdzamy reguły w kolejności z tabeli. Dane nie zawierają identyfikatora fizycznego kompletu, więc reguły są operacyjną definicją wymagającą kontroli.

| Obserwacja | Decyzja dla zdarzenia na j |
|---|---|
| Para wjazd–wyjazd, obie mieszanki znane i różne | Wymiana, także przy używanym komplecie bez spadku wieku |
| Para, ta sama znana mieszanka, numer stintu rośnie i wiek spada | Wymiana tej samej mieszanki |
| Para, ten sam stint i mieszanka, wiek rośnie o 1, wszystkie trzy pola znane | Przejazd bez wykrytej wymiany, zachować do kontroli |
| Para z innym układem sygnałów, np. sam wzrost stintu, lub sprzeczne czasy | Nieznane, wymaga weryfikacji |
| Wjazd bez potwierdzającego wyjazdu, samotny wyjazd na j+1 lub sygnał zmiany kompletu bez pary | Nieznane, także przy czerwonej fladze |
| Zwykłe okrążenie bez sygnału zmiany, przy kompletnej obserwacji | Brak zdarzenia |

Sam wyjazd na początku sesji nie dowodzi wcześniejszej wymiany. Przy brakach danych o oponach uniemożliwiających ocenę sygnałów wpisujemy stan nieznany. Przejazd przez boksy bez wymiany przerywa historię tempa.

## Jak powstaje etykieta

1. Sprawdź obecność kolejnych numerów od `t+1` do `t+3` tego samego kierowcy. Przy luce, wycofaniu lub końcu wyścigu przed końcem okna wpisz `NA`. W wersji v0.1 pomijamy wszystkie ucięte okna, także z wcześniej wykrytym zdarzeniem.
2. Przy pełnym oknie wystarczy jedna potwierdzona wymiana do `1`. Zjazd pod SC lub VSC też się liczy. Wjazd na `t+3` może wymagać odczytu `t+4` wyłącznie do potwierdzenia etykiety. Jeśli takiego wyjazdu brakuje, sam wjazd pozostaje nieznany.
3. Jeżeli nie ma potwierdzonej wymiany, a choć jedno zdarzenie jest nieznane, wpisz `NA`. W pozostałych przypadkach wpisz `0`. Zbiór treningowy i metryki pomijają `NA`, raport pokazuje ich liczebność i przyczyny.
4. Dopiero teraz wybierz wiersze kwalifikujące się do prognozy według [kontraktu danych](data_contract.md). Nie usuwaj wcześniejszego wiersza tylko dlatego, że później wystąpiło SC, zmieniła się pogoda lub nastąpił zjazd.

## Trzy tezy do sprawdzenia

| Teza | Porównanie na identycznych wyścigach i wierszach |
|---|---|
| H1. Wiek i mieszanka opon poprawiają rozpoznanie zbliżającej się wymiany | Numer okrążenia i postęp wyścigu kontra ten sam zestaw z wiekiem i mieszanką |
| H2. Zmiana tempa daje dodatkową informację | Do drugiego wariantu H1 dodajemy trend czasu z maksymalnie trzech ostatnich czystych okrążeń tego segmentu |
| H3. Prędkość w zakrętach pomaga po uwzględnieniu tempa | Do wariantu H2 dodajemy średnią minimalną prędkość w zakrętach i jej zmianę. Oba warianty oceniamy na tym samym podzbiorze z telemetrią |

Porównujemy różnice AP dla tych samych podziałów i pokazujemy ich rozrzut. Przy zbyt małym pokryciu lub niestabilnym kierunku zmiany raportujemy wynik nierozstrzygnięty. [Protokół walidacji](validation_protocol.md) określa dobór progu i ochronę testu.
