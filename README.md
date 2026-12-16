# Model dziedziny grupy logistyczno-transportowej

Kod do punktu 4.5 sprawozdania z Inżynierii Oprogramowania implementuje model klas w pamięci jednego procesu. Obejmuje strukturę organizacyjną, ewidencję magazynową, planowanie transportu, flotę, pozycje pojazdów i kontrolę dostępu na podstawie roli oraz jednostki. Model korzysta z biblioteki standardowej Pythona.

## Uruchomienie

Wymagany jest Python 3.11 lub nowszy. Uruchom polecenia w katalogu repozytorium. Testy jednostkowe i kompilację można wykonać bez instalowania pakietów. Plik `requirements-dev.txt` zawiera zależności analizy statycznej.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m compileall -q model tests
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy
```

W systemach Linux i macOS użyj `.venv/bin/python` w poleceniach od drugiego wiersza.

## Powiązanie z punktem 4.2

| Diagram | Moduł | Klasy i wyliczenia |
| --- | --- | --- |
| UML 3a | [organizacja](model/organizacja.py) | `Spolka`, `Oddzial`, `Magazyn`, `Lokalizacja` |
| UML 3b | [magazyn](model/magazyn.py) | `Towar`, `StanMagazynowy`, `OperacjaMagazynowa`, `TypOperacji` |
| UML 3c | [transport](model/transport.py) | `Trasa`, `PunktTrasy`, `ZadanieTransportowe`, `StatusZadania` |
| UML 3d | [transport](model/transport.py) | `Pojazd`, `Kierowca`, `UrzadzenieLokalizacyjne`, `PozycjaPojazdu` |
| UML 3e | [dostep](model/dostep.py) | `Uzytkownik`, `ZakresDostepu`, `Rola` |

Wszystkie klasy i wyliczenia są dostępne przez `from model import ...`. `Jednostka` z diagramu oznacza unię typów `Spolka | Oddzial | Magazyn`. Każdy zakres przyjmuje jedną jednostkę przez pole `jednostka`. Współrzędne i ilości są typu `Decimal`. Daty wymagają strefy i są normalizowane do UTC przed zapisem i porównaniem.

## Przyjęte reguły

- Stan magazynowy zaczyna się od zera. Zarejestrowane operacje wyznaczają jego bieżącą ilość. Idempotencja w `zarejestruj` działa w obrębie jednego `StanMagazynowy`, zgodnie z fragmentem klasy na rysunku 2. `autor_id` reprezentuje asocjację z autorem zgodnie z atrybutem UML 3b.
- Fragment na rysunku 2 w punkcie 4.5 porównuje typ operacji z napisem `"WYDANIE"`. UML 3b określa typ pola jako `TypOperacji`, więc implementacja waliduje i porównuje elementy tego wyliczenia.
- Trasa przechowuje punkty w porządku `kolejnosc`. Zadanie może początkowo nie mieć pojazdu. Po przydziale zadanie i pojazd wskazują siebie nawzajem. Terminy wykorzystują przedziały `[od, do)`.
- Pojazd i trasa należą do oddziałów, zgodnie z założeniem punktu 4.2. Ten sam kierowca może być aktualnie przypisany do kilku pojazdów. Urządzenie jest opcjonalne i może być przypisane najwyżej do jednego pojazdu.
- Ostatnia pozycja jest wybierana po czasie pomiaru. Przy jednakowym czasie pomiaru pozostaje pierwsza z zapisanych pozycji o tej godzinie. Brak pomiaru jest reprezentowany przez `None`.
- Zakres sprawdza tożsamość obiektów w ramach jednego grafu jednostek. Do sprawdzeń przekazuj zatem referencje do jednostek używanych w modelu. Jeśli wywołanie `moze` nie wskazuje jednostki, dostęp wymaga flagi `cala_grupa` oraz odpowiedniej roli. Poniższe napisy odwzorowują funkcje opisane w rozdziale 3.

| Rola | Akcje przekazywane do `moze` |
| --- | --- |
| `MAGAZYNIER` | `odczyt_magazynu`, `przyjecie`, `wydanie` |
| `DYSPOZYTOR` | `odczyt_magazynu`, `planowanie_tras`, `monitorowanie`, `mapa` |
| `ZARZADCA_FLOTY` | `odczyt_floty`, `ustaw_dopuszczenie`, `przydziel_pojazd`, `przypisz_kierowce` |
| `ADMINISTRATOR` | `zarzadzaj_kontami`, `zarzadzaj_uprawnieniami` |

## Wyniki do tabeli 15

Weryfikacja tej wersji została wykonana na Windowsie z Pythonem 3.11.5.

| Kryterium jakości | Wynik | Zakres i uwagi |
| --- | --- | --- |
| Zgodność z diagramem klas | Tak w zakresie modelu dziedziny | Ręczne porównanie UML 3a–3e z kodem. Odwzorowano 16 klas, 3 wyliczenia, publiczne operacje i krotności. Globalna unikalność identyfikatorów i par towar–lokalizacja należy do warstwy repozytorium. |
| Poprawność kompilacji i interpretacji | Tak | `compileall` zakończył się bez błędów. `unittest` zaimportował model i wykonał 36 testów jednostkowych. Wszystkie przeszły. |
| Hermetyzacja i widoczność składowych | Częściowo | Kolekcje są udostępniane jako krotki. Wartości tylko do odczytu chronią zamrożone klasy danych i właściwości. Pola z podkreśleniem korzystają z konwencji prywatności Pythona, a część identyfikatorów jest oznaczona adnotacją `Final`. |
| Konwencje nazewnicze i czytelność kodu | Tak | Zachowano nazwy z UML oraz adnotacje typów. Ruff potwierdził zgodność formatowania siedmiu plików Pythona. |
| Obsługa błędów i walidacja danych | Tak w sprawdzonych przypadkach | Testy obejmują wydanie 5 z 20, stan zerowy, odrzucone operacje, konflikt ID, równoległe ponowienia, trasy, kolizje i styk terminów, dwustronny przydział pojazdu, kierowcę, urządzenie, spóźniony pomiar, granice współrzędnych, dezaktywację i nieudaną zmianę dostępu. |
| Wyniki analizy statycznej | Tak | Ruff 0.15.7 nie zgłosił naruszeń w skonfigurowanym zestawie reguł. mypy 1.19.1 w trybie `strict` nie zgłosił problemów w siedmiu plikach modelu i testów. |

Wyniki odnoszą się do reguł modelu w jednym procesie. Trwałość danych, globalna unikalność, uwierzytelnianie, wywoływanie kontroli dostępu przy każdym żądaniu oraz integracja z mapą i fizycznymi urządzeniami stanowią zakres warstwy aplikacyjnej i nie były przedmiotem tych sprawdzeń.
