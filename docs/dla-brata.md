# StudioFlow Hub – instrukcja dla brata

> Dokument roboczy, uzupełniany przy każdej zmianie w Hubie. Gotowa wersja zostanie przekazana na końcu.
> Ostatnia aktualizacja: 2026-12-06 (Radar: AI wybiera momenty, autopilot, darmowe AI).

## 1. Jednorazowe przygotowanie

1. **Uruchomienie Huba:** dwuklik w `StudioFlow.bat` w głównym folderze programu.
   - Pierwszy start trwa kilka minut. Hub sam pobiera FFmpeg, yt-dlp, swoje środowiska i model rozpoznawania mowy (ok. 1,5 GB).
   - Potem sam otwiera przeglądarkę. **Nie zamykaj czarnego okna**, bo to ono jest Hubem. Zamknięcie okna wyłącza Hub.
   - Ponowny dwuklik, gdy Hub już działa, tylko otwiera nowe okno przeglądarki.
2. **DaVinci Resolve:** Preferences → System → General → **„External scripting using” = Local**. Potem zrestartuj Resolve. Bez tego przycisk „Wyślij do Resolve” nie zadziała.
3. **Nowy dysk 1 TB:** po podłączeniu w Hubie wejdź w **Ustawienia → Folder z gotowymi rolkami** i wskaż folder na nowym dysku, np. `D:\StudioFlow`. Tam będą trafiać gotowe rolki.
4. **Miejsce na dysku:** Hub trzyma pliki pośrednie (pobrane fragmenty, nakładki napisów, klipy grafik) w cache i sam usuwa najdawniej używane.
   - Limit ustawiasz w **Ustawienia → Limit cache (GB)**. Domyślnie 15 GB.
   - Przy małej ilości wolnego miejsca Hub sprząta mocniej.
   - W sekcji „Miejsce zajmowane przez Hub” widać, co ile zajmuje. Są tam też przyciski „Posprzątaj teraz” i „Wyczyść cały cache”.
   - Oryginałów, biblioteki grafik, gotowych rolek ani plików potrzebnych otwartym rolkom Hub nigdy nie usuwa. Po wyczyszczeniu cache render trwa tylko trochę dłużej, bo Hub policzy pliki od nowa.
5. **AI do wyboru momentów** (Ustawienia → „AI do wyboru momentów”). Domyślnie ustawiony jest darmowy Gemini; potrzebny jest tylko klucz. Dostawcy:
   - **Gemini – na start, za darmo.** Wejdź na stronę Google AI Studio (aistudio.google.com), zaloguj się kontem Google i kliknij „Get API key” → „Create API key”. Skopiuj klucz, wklej go w Hubie w pole klucza i naciśnij Enter. Potem kliknij **„Testuj połączenie”**: ma się pojawić „Działa”.
     - Uwaga: w darmowym planie Google może wykorzystywać wysłane treści (transkrypt nagrania) do ulepszania swoich usług. Nie używaj go do materiałów, które klient chce trzymać w tajemnicy.
     - Darmowy plan ma dzienny limit zapytań. Gdy się skończy, Hub napisze to wprost; wtedy spróbuj następnego dnia albo przełącz dostawcę.
   - **Claude – płatny, najlepsza jakość.** Klucz z console.anthropic.com (wymaga doładowania konta). Przed każdą płatną oceną Hub pokazuje koszt (zwykle kilkadziesiąt groszy do ok. 2 zł za 2-godzinny stream) i pilnuje miesięcznego budżetu (domyślnie 100 zł).
   - **Ollama – darmowy, na tym komputerze, bez internetu** (opcjonalnie). Zainstaluj Ollamę z ollama.com, a potem w terminalu wpisz:
     `ollama pull SpeakLeash/bielik-11b-v3.1-instruct:Q4_K_M`
     Przy otwartym Resolve liczy na procesorze, więc jest wolna (kilka minut na radar). Najlepsza na noc albo przy zamkniętym Resolve.
   - **Bez AI** – za darmo, momenty tylko po reakcji czatu, głośności i mocnych słowach. Bez tytułów i hooków.
   - Klucze trafiają do Menedżera poświadczeń Windows. Hub ich nigdzie nie pokazuje ani nie zapisuje w plikach.
6. **Czcionki klientów:** napisy korzystają z czcionek zainstalowanych w Windows. Jeśli klient ma własną czcionkę, zainstaluj ją (prawy klik → „Zainstaluj dla wszystkich użytkowników”). Potem wpisz jej nazwę w polu „Czcionka”.

## 2. Codzienna praca: rolka z VOD

1. **Rolki → Nowa rolka:** wklej link z YouTube i wpisz początek i koniec fragmentu (np. `1:02:30` – `1:03:15`).
   - Przy filmach dłuższych niż 20 min zakres jest wymagany. Hub pobiera tylko ten fragment.
   - Zamiast linku możesz wybrać „Plik z dysku”.
2. Wybierz **format klienta**, jeśli jest już zapisany. Wtedy kadry i styl napisów ustawią się same.
3. Poczekaj, aż status zmieni się na „Gotowa”. Postęp widać na dole, w pasku „Zadania”.
4. **Kadry:** na podglądzie źródła przeciągnij prostokąty „Twarz” i „Wykres”. Róg prostokąta zmienia rozmiar. Prawy podgląd 9:16 pokazuje efekt na żywo.
5. **Napisy:**
   - Tekst **fioletowy** pochodzi z automatycznej transkrypcji i nie jest sprawdzony. Przejrzyj go i popraw. Poprawiony napis robi się biały.
   - Przycisk „✓ liczba” zatwierdza wszystkie napisy naraz.
   - Kliknięcie czasu przy napisie przewija film do tego miejsca.
   - Po zmianie liczby słów lub znaków w linii kliknij „Przelicz podział napisów”.
6. **Pierwsza rolka nowego klienta:** ustaw kadry i styl, wpisz nazwę klienta i formatu i kliknij **„Zapisz format klienta”**. Każdą następną rolkę tego klienta robisz wtedy prawie bez ustawiania.
7. **Wynik:**
   - **„Renderuj MP4”:** gotowy plik trafia do `<folder z gotowymi rolkami>\<klient>\<data> <tytuł>.mp4`. Przyciski „Otwórz” i „Pokaż w folderze” są pod podglądem.
   - **„Wyślij do Resolve”:** Resolve musi być uruchomiony z otwartym projektem. Hub tworzy w nim timeline z kadrami i napisami.
8. **Skróty:**
   - `Ctrl+K` otwiera wyszukiwarkę wszystkich akcji.
   - `Spacja` uruchamia i zatrzymuje odtwarzanie.

## 3. Radar: AI znajduje najlepsze momenty na rolki

Zamiast samemu szukać fragmentów w 2-godzinnym streamie, wklej link w zakładce **Radar** (pierwsza u góry). Klipuj tylko materiały, do których klient ma prawa.

1. **Radar → „Znajdź momenty na rolki”:** wklej link do VOD albo zapisu livestreamu (albo wybierz plik z dysku) i wybierz format klienta.
   - **Ile rolek** chcesz z tego nagrania oraz **min. i maks. długość** w sekundach (np. 20–45 s).
   - „Transkrybuj Whisperem” zaznacz tylko wtedy, gdy automatyczne napisy YouTube są słabe. Zwykle Hub bierze napisy z YouTube i jest dużo szybciej.
2. Kliknij **„Szukaj momentów”**. Hub pobiera sam dźwięk, napisy i zapis czatu (to ok. minuty dla godzinnego streamu) i szuka miejsc, gdzie czat wybucha, głos jest mocniejszy, padają mocne słowa i liczby.
3. **Ocena AI:**
   - przy darmowym dostawcy (Gemini, Ollama, Bez AI) rusza sama;
   - przy Claude Hub najpierw pokazuje koszt i czeka na **„Uruchom ocenę AI”**.
4. **Lista momentów:** każdy ma ocenę 0–100, czas, tytuł, tekst hooka na ekran, uzasadnienie i tagi (np. „czat ×4,3”).
   - Tytuł i hook **fioletowe** = zaproponowane przez AI, jeszcze nie zatwierdzone.
   - **„Zrób rolkę”** tworzy z momentu zwykłą rolkę (zakładka Rolki). Dalej pracujesz jak w rozdziale 2.
   - **„Odrzuć”** chowa moment; „Przywróć” go cofa. **„Zobacz na YouTube”** otwiera film dokładnie w tym miejscu.
   - **„Oceń ponownie”** prosi AI o nową ocenę (przy Claude znowu z kosztem).
5. **Autopilot (pełny automat):** zaznacz „Autopilot: sam zrób rolki z najlepszych” przed startem.
   - Hub sam zrobi rolki ze wszystkich momentów z oceną od **progu** (np. 60), doda i zatwierdzi grafiki i według wyboru: wyrenderuje MP4, wyśle do Resolve albo tylko przygotuje.
   - Przy Claude autopilot sam zapłaci najwyżej tyle, ile ustawisz w „Autopilot sam płaci do” (domyślnie 2 zł za radar). Droższa ocena czeka na kliknięcie.
   - Każdą rolkę z autopilota możesz potem normalnie poprawić i wyrenderować jeszcze raz. Przy momencie widać etap: przygotowanie, grafiki, render, gotowe.
6. Skróty `Ctrl+K`: „Nowy radar”, „Przejdź do radaru”, „Oceń momenty ponownie”.

## 4. Grafiki: logo coinów, ikony, wykresy

**Biblioteka** (zakładka **Grafiki** u góry) to jedno miejsce na wszystkie grafiki. „Dodaj do biblioteki” ma cztery źródła:

- **Ikony:** wpisz, czego szukasz, po polsku (np. „rakieta”, „pieniądze”, „uwaga”) albo po angielsku.
  - „Kolorowe” to emoji w stylu Google/Microsoft.
  - „Proste (białe)” to ikony liniowe.
  - Kliknięcie ikony dodaje ją do biblioteki.
- **Logo coina:** wpisz nazwę albo ticker (np. „solana”, „BTC”) i kliknij coin.
- **Wykres coina:**
  - wybierz coin, okres (24 h – całość), tło (ciemny panel albo przezroczyste) i kolor linii;
  - automatyczny kolor linii to zielony przy wzroście i czerwony przy spadku;
  - Hub pobiera dzisiejsze notowania i robi wykres w kilka sekund;
  - w rolce wykres sam się „rysuje”.
- **Plik lub link:** przeciągnij pliki z dysku (PNG, JPG, WebP, GIF, SVG) albo wklej link do obrazka. Przezroczyste marginesy Hub przycina sam.

W polu „Klient” możesz przypisać grafikę do klienta (np. jego logo). Puste pole oznacza grafikę dla wszystkich.

**Grafiki na rolce** (prawy panel edytora, sekcja „Grafiki”):

1. Ustaw film w momencie, w którym ma wejść grafika, kliknij **„+ Dodaj grafikę”** i kliknij grafikę w bibliotece. Pojawi się od tego momentu, w domyślnym miejscu.
2. Na podglądzie 9:16 **kliknij grafikę i przeciągnij ją**. Niebieski róg zmienia rozmiar.
3. Na liście kliknij grafikę, żeby rozwinąć szczegóły:
   - czas wejścia i wyjścia (przyciski ⇤ i ⇥ ustawiają bieżący moment filmu);
   - animacja wejścia: pojawienie, wyskok, wjazd z dołu, wjazd z boku, rysowanie (do wykresów);
   - animacja wyjścia.
4. **„Zaproponuj”:** Hub czyta, co mówi klient.
   - Gdy pada nazwa coina (także odmieniona, np. „bitcoina”, „solany”), proponuje jego logo w tym momencie.
   - Przy słowach typu „rakieta”, „rośnie”, „spadek”, „uwaga”, „pieniądze” proponuje pasującą ikonę.
   - Propozycje są **fioletowe** i **nie trafią do renderu, dopóki ich nie zatwierdzisz** („Zatwierdź” albo „✓ Zatwierdź wszystkie”).
   - Ponowne kliknięcie „Zaproponuj” zastępuje niezatwierdzone propozycje nowymi.
5. **„Ustaw jako domyślne miejsce grafik”:** zaznacz grafikę, ustaw ją, gdzie lubi dany klient, i kliknij ten przycisk. Potem „Zaktualizuj format” zapamięta to w formacie klienta.

## 5. Praca z Resolve

- Timeline od Huba ma w nazwie `· SF xxxxxx`. Każda zmiana w Hubie (kadry, napisy, zakres) tworzy po wysłaniu **nowy** timeline z innym kodem. Poprzednia wersja zostaje nietknięta.
- W tej wersji napisy trafiają do Resolve jako **przezroczysta warstwa wideo** na najwyższej ścieżce, a nie jako edytowalny tekst. Żeby zmienić napis, popraw go w Hubie i wyślij jeszcze raz.
- Materiał trafia do binu **StudioFlow** w Media Pool.
- Pliki dla Resolve (fragment VOD, nakładka napisów, grafiki) Hub kopiuje do `<folder z gotowymi rolkami>\<klient>\Resolve\<nazwa timeline'u>\`. **Nie usuwaj tego folderu, dopóki pracujesz nad tym timelinem**, bo Resolve pokaże „Media Offline”. Po oddaniu rolki stare foldery możesz usuwać.
- **Grafiki** trafiają na osobne ścieżki nad kadrami, każda jako osobny klip z przezroczystością. Możesz je w Resolve przesuwać w czasie, skracać albo usuwać. Żeby zmienić wygląd grafiki, zmień ją w Hubie i wyślij jeszcze raz.
- Hub sam ustawia timeline na 1080×1920 i fps materiału. Nie trzeba zmieniać ustawień projektu (domyślne 24 kl./s Ci nie przeszkadza).
- Gdy Resolve jest otwarty, rozpoznawanie mowy działa na procesorze, żeby nie zabierać pamięci karty. Jest wtedy wolniejsze, to normalne. Przy zamkniętym Resolve Hub używa karty graficznej.

## 6. Aparat i pliki

- **Nagrywaj w H.265 (XAVC HS)**, jeśli możesz. Komputer dekoduje go sprzętowo (Quick Sync), więc wszystko działa szybciej niż przy H.264 4:2:2, który idzie tylko na procesorze.
- Pionowe nagrania z aparatu są obsługiwane: Hub odczytuje obrót z pliku.
- Dźwięk z YouTube Hub zawsze pobiera w AAC, bo Resolve nie czyta Opusa. Nie musisz nic konwertować.
- Klipuj tylko materiały, do których klient ma prawa.

## 7. Do sprawdzenia i odesłania

Po pierwszych dniach pracy daj znać:

- [ ] Czy po „Wyślij do Resolve” **kadry twarzy i wykresu na timelinie wyglądają tak samo jak w podglądzie w Hubie**. To najważniejszy test, bo ta część była pisana bez Resolve. Jeśli nie, zrób zrzut ekranu timeline'u i podglądu z Huba.
- [ ] Ile trwa przygotowanie rolki (od wklejenia linku do statusu „Gotowa”) przy zamkniętym i przy otwartym Resolve.
- [ ] Czy rozpoznawanie mowy po polsku jest wystarczająco dokładne. Które słowa (nazwy coinów, giełd, nazwiska) wychodzą źle? Trafią do słownika.
- [ ] Które czcionki, kolory i animacje napisów mają klienci. Najlepiej po jednej przykładowej rolce każdego klienta.
- [ ] Czy **grafiki w Resolve** stoją dokładnie tam, gdzie na podglądzie w Hubie, i pojawiają się w dobrym momencie.
- [ ] Czy **propozycje grafik** trafiają w sedno. Których coinów lub słów brakuje, a co proponuje niepotrzebnie?
- [ ] Jakie **grafiki i animacje** najczęściej robisz ręcznie, a ich tu jeszcze nie ma (strzałki, podkreślenia, ramki z tekstem, zrzuty tweetów…)?
- [ ] **Radar:** czy najwyżej ocenione momenty to naprawdę te, które byś wyciął? Zapisz 2–3 przykłady trafionych i nietrafionych (link + czas). Z tego nauczymy Radar gustu każdego klienta.
- [ ] Którego dostawcy AI używasz (Gemini, Claude, Ollama) i czy różnica w jakości momentów jest widoczna.
- [ ] Czy rolki z **autopilota** nadają się do publikacji po drobnych poprawkach. Co poprawiasz najczęściej?
- [ ] Gdy coś się wysypie: na dole w „Zadania” kliknij **„Log”** przy zadaniu z błędem, skopiuj treść i wyślij.
