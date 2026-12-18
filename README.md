# MoodFinder 1.0

Lokalna aplikacja desktopowa do wyszukiwania adresów URL na podstawie profilu nastroju. W całości napisana w Pythonie, z GUI PySide6 (Qt) i relacyjną bazą SQLite.

## Uruchomienie na Windowsie

1. Rozpakuj cały folder `MoodFinder` z archiwum, np. do Dokumentów. Nie uruchamiaj go bezpośrednio z ZIP-a.
2. Zainstaluj Python 3.10 lub nowszy, jeśli go nie masz. Zalecany jest Python 3.12. Podczas instalacji zaznacz opcję dodania Pythona do PATH.
3. Kliknij dwukrotnie `uruchom.bat`. Przy pierwszym uruchomieniu skrypt tworzy środowisko `.venv` i instaluje PySide6-Essentials. Do tej jednorazowej instalacji potrzebny jest internet. Kolejne uruchomienia nie wymagają internetu (poza otwieraniem URL-i).

Alternatywnie otwórz terminal w katalogu MoodFinder i wykonaj:

```powershell
py -3 -m pip install -r requirements.txt
py -3 main.py
```

Na Linuxie/macOS użyj (z aktywnym środowiskiem wirtualnym, jeśli jest wymagane):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Aplikacja nie wymaga klucza API, konta ani serwera SQL.

## Jak korzystać

### Baza danych

- Kliknij **+ Dodaj rekord**, wpisz nazwę i pełny adres URL z `https://` lub `http://`.
- Określ profil rekordu za pomocą suwaków lub pól liczbowych (0.00–1.00). Nastroje są niezależne — nie muszą sumować się do 1.0.
- Zatwierdź przyciskiem **Zapisz rekord**. Dane zostaną od razu zapisane w pliku SQLite.
- Zaznacz rekord i kliknij **Edytuj** albo kliknij dwukrotnie w nazwę rekordu. Przy edycji nastroje są początkowo posortowane malejąco; po zmianach możesz nacisnąć **Sortuj wg siły**.
- Zaznacz rekord i kliknij **Usuń**, a następnie potwierdź operację.
- Użyj wyszukiwarki nad tabelą, aby filtrować nazwę, URL lub przypisany nastrój. Filtry liczbowe, np. `Pokój >= 0.7`, `Miłość < 0.5` lub `Radość = 0.5`, odnoszą się do wartości znormalizowanych.
- Wybierz pole i kierunek sortowania (np. Pokój, malejąco).
- W tabeli każdy rekord prezentuje TOP 3 nastrojów, a nie wszystkie 17. TOP 3 pokazuje wartości znormalizowane; remisy rozstrzygane są kolejnością mapy, a nastroje nieprzypisane w surowym profilu są pomijane.
- Kliknięcie URL otwiera domyślną przeglądarkę.

### Wyszukiwarka

- Ustaw względne wagi preferencji, np. Pokój 0.90, Radość 0.60, Miłość 0.30. Wartości można wpisać bezpośrednio w pola liczbowe albo ustawić suwakami. Liczą się ich proporcje, nie bezwzględna wysokość.
- Kliknij **OK — wyszukaj**. Program oblicza dopasowanie ocenionych rekordów i sortuje je od najwyższego wyniku. Nie stosuje minimalnego progu, dlatego pokazuje także słabo dopasowane rekordy. Rekordy z samymi zerami w surowym profilu są pomijane, dopóki nie uzupełnisz ich ocen.
- Każdy wynik pokazuje nazwę, klikalny URL, TOP 3 nastrojów, liczbę od 0.0 do 1.0 i pomocniczo procent dopasowania.
- Kliknij **Reset**, aby wyzerować wagi preferencji i wyczyścić wyniki.

## Algorytm

### Normalizacja profili rekordów

Przy wyszukiwaniu, sortowaniu według nastroju, filtrach liczbowych i wyświetlaniu TOP 3 używamy znormalizowanych sił. Ich suma to `0.5 * liczba_nastrojow`, czyli 8.5 dla 17 nastrojów. Surowe wartości z formularza nadal są zapisywane bez zmian i wyświetlane podczas edycji. Oczekiwany profil w wyszukiwarce nie podlega tej normalizacji.

Dla `n` nastrojów i sumy ich pierwotnych sił `S` przyjmujemy `T = 0.5 * n`. Gdy `S > T`, mnożymy każdą wartość przez `T/S`. Gdy `S < T`, stosujemy `1 - (1 - R[i]) * (n - T)/(n - S)`. Przy `S = T` profil pozostaje identyczny. Dzięki temu wartości pozostają w `[0.0, 1.0]`, suma wynosi `T` (z dokładnością arytmetyki zmiennoprzecinkowej), a kolejność nastrojów jest zachowana. Profile jednolite odpowiadają neutralnej średniej 0.5. Profil całkowicie zerowy również normalizuje się do 0.5, jednak w rankingu preferencji traktujemy go jako brak ocen i pomijamy. Nie zmieniamy sposobu filtrowania i sortowania tabeli bazy danych. Tekstowe wyszukiwanie nazwy nastroju i TOP 3 nadal pomijają nastroje o surowej wartości 0.0.

### Dopasowanie

Punktacja to średnia ważona znormalizowanych sił rekordu `R[i]`, w której `O[i]` jest względną wagą preferencji użytkownika. Nie porównujemy już wartości suwaka z siłą rekordu jako docelową intensywnością:

```
D = sum(O[i] * R[i]) / sum(O[i])
```

- `D` jest wartością zmiennoprzecinkową z zakresu 0.0–1.0.
- Przy jednym wybranym nastroju wynik to dokładnie jego znormalizowana siła, niezależnie od dodatniej wagi (np. 0.10 i 0.90 dają identyczne wyniki).
- Przy wielu nastrojach równoważne proporcje, np. (0.20, 0.10) i (0.80, 0.40), dają identyczne wagi i ranking. Proporcje dziesiętne są redukowane dokładnie przed konwersją do liczb zmiennoprzecinkowych.
- Jednakowe dodatnie wagi wszystkich 17 nastrojów dają każdemu ocenionemu rekordowi wynik 0.5; remisy sortujemy po nazwie (bez rozróżniania wielkości liter), a następnie ID.
- Obliczenia i sortowanie wykorzystują niezaokrąglony wynik. GUI pokazuje wynik do czterech miejsc po kropce oraz niezależnie jego reprezentację procentową.
- Waga `0.0` oznacza **brak preferencji**, a nie wykluczenie nastroju: nie zwiększa ani nie obniża wyniku. Wyszukiwanie przy wszystkich wagach równych zeru jest niedozwolone.
- Punktacja używa wszystkich 17 atrybutów, nie tylko TOP 3. Poziomy Hawkinsa służą wyłącznie jako umowna taksonomia i kolejność przy remisie, a nie jako dodatkowe wagi. Mapa Hawkinsa nie jest naukowo zwalidowaną metodą pomiaru emocji.
- Pole tekstowe interpretujące swobodne opisy nastroju ani mechanizm wykluczeń nastrojów nie są częścią tej wersji.

Uzasadnienie, dowody własności i porównanie starej funkcji z nową: [analiza badawczo-techniczna (PDF)](docs/research/Analiza_algorytmu_MoodFinder.pdf).

## Zapis i kopie bazy

Domyślny plik `database.db` znajduje się obok `main.py`. Tworzy się automatycznie przy pierwszym uruchomieniu i jest wczytywany przy następnym. Niczego nie trzeba ręcznie eksportować po edycji. Zapis korzysta z transakcji SQLite, kluczy obcych i walidacji zakresu również w SQL.

Tabele:
- `records`: nazwa, URL, znaczniki daty utworzenia i edycji;
- `moods`: słownik 17 atrybutów;
- `record_moods`: wartości atrybutów poszczególnych rekordów (`REAL`, zakres 0.0–1.0).

`database.db` nie jest ignorowany przez Git; można go dodać do repozytorium poleceniem `git add database.db` po zamknięciu aplikacji. Inne pliki `.db`, kopie zapasowe i dzienniki SQLite pozostają ignorowane. Ponieważ repozytorium jest publiczne, commituj tylko bazę, której zawartość chcesz publicznie udostępnić. Git nie synchronizuje jej automatycznie po każdym zapisie. Gdy pracujesz na różnych komputerach, aktualizuj i commituj bazę osobno; plik binarny SQLite nie jest wygodny do scalania konfliktów.

Przycisk **Kopia bazy** tworzy spójną kopię pliku SQLite. Aby odzyskać dane, zamknij aplikację i zastąp `database.db` kopią (najpierw zachowaj bieżący plik) lub uruchom kopię jako osobną bazę:

```bash
python main.py --db "sciezka/do/kopii.db"
```

## Zawartość projektu

- `main.py` — kompletne GUI i uruchamianie programu.
- `core.py` — model, algorytm, walidacja i warstwa SQLite.
- `requirements.txt` — zależności GUI.
- `uruchom.bat` — uruchamianie na Windowsie.
- `test_core.py` — testy punktacji, walidacji, SQLite, trwałości i kopii.
- `test_gui.py` — testy obsługi interfejsu w trybie offscreen.

### Testowanie

```bash
python -m unittest -v test_core
python -m unittest -v test_gui
```

Testy regresji sprawdzają m.in. niezmienność wyników dla wszystkich 100 dodatnich poziomów jednego suwaka, proporcjonalne wagi wielu nastrojów, remisy oraz pomijanie nieocenionych utworów. Testy GUI działają w trybie offscreen. Test otwierania URL weryfikuje przekazanie poprawnego URL do funkcji otwierającej, bez rzeczywistego uruchamiania przeglądarki.
