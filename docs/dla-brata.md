# StudioFlow Hub – instrukcja dla brata

> Dokument roboczy, uzupełniany przy każdej zmianie w Hubie. Gotowa wersja zostanie przekazana na końcu.
> Ostatnia aktualizacja: 2026-12-08 (nowe szablony: licznik, piktogramy, pasek PILNE; dekoracje słów w napisach: kółko, podkreślenie, zakreślacz, emoji; asystent montażu: polecenia słowami, zestawy zmian z cofaniem, „Dopracuj z AI”; przepisy efektów, „Przelosuj”, suwak „Spójny ↔ Odważny”, puste miejsca; kamera: płynne zbliżenia na akcentach i najazd na hook, szablon „Błysk”; markery w Resolve: cięcia, hook, grafiki, napisy do sprawdzenia; transkrypcja bez CUDA, gdy biblioteki GPU się nie zainstalują).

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
     - Darmowy plan ma dzienny limit zapytań, osobny dla każdego modelu. Gdy wybrany model jest zajęty („high demand”) albo wyczerpał limit, Hub sam próbuje kolejnych darmowych modeli Gemini (3.8 Flash, 3.6 Flash, 3.5 Flash-Lite). W logu zadania widać, który odpowiedział. Dopiero gdy wszystkie są zajęte albo bez limitu, Hub napisze to wprost; wtedy spróbuj później albo przełącz dostawcę.
     - Jeśli Gemini 4 Hydrogen jest zajęty prawie zawsze, ustaw w „Model” od razu `gemini-3.8-flash`: odpowiada szybciej, a jakość wyboru momentów jest zwykle wystarczająca.
   - **Claude – płatny, najlepsza jakość.** Klucz z console.anthropic.com (wymaga doładowania konta). Przed każdą płatną oceną Hub pokazuje koszt (zwykle kilkadziesiąt groszy do ok. 2 zł za 2-godzinny stream) i pilnuje miesięcznego budżetu (domyślnie 100 zł).
   - **Ollama – darmowy, na tym komputerze, bez internetu** (opcjonalnie). Zainstaluj Ollamę z ollama.com, a potem w terminalu wpisz:
     `ollama pull SpeakLeash/bielik-11b-v3.1-instruct:Q4_K_M`
     Przy otwartym Resolve liczy na procesorze, więc jest wolna (kilka minut na radar). Najlepsza na noc albo przy zamkniętym Resolve.
   - **Bez AI** – za darmo, momenty tylko po reakcji czatu, głośności i mocnych słowach. Bez tytułów i hooków.
   - Klucze trafiają do Menedżera poświadczeń Windows. Hub ich nigdzie nie pokazuje ani nie zapisuje w plikach.
6. **Przebitki ze stocku (od 2026-12-09, darmowe, opcjonalnie):** Ustawienia → „Przebitki (Pexels, Pixabay)”. Wystarczy jeden klucz, z dwoma wyników jest więcej.
   - **Pexels:** załóż konto na pexels.com, wejdź na pexels.com/api, kliknij „Your API Key”, wypełnij krótki formularz (opis: „wyszukiwanie przebitek do montażu rolek”) i skopiuj klucz.
   - **Pixabay:** załóż konto na pixabay.com i wejdź na pixabay.com/api/docs: po zalogowaniu klucz jest na stronie (w sekcji „Parameters”, pole `key`).
   - Wklej klucz w Hubie i kliknij „Zapisz”. Klucze trafiają do Menedżera poświadczeń Windows.
7. **Czcionki klientów:** napisy korzystają z czcionek zainstalowanych w Windows. Jeśli klient ma własną czcionkę, zainstaluj ją (prawy klik → „Zainstaluj dla wszystkich użytkowników”). Potem wpisz jej nazwę w polu „Czcionka”.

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
   - **Styl klienta jednym kliknięciem** (panel „Styl napisów”): **Marek**, **Marek – szeryf**, **Klein**, **MaxData**.
     - Każdy przycisk ustawia wygląd napisów i kolory grafik klienta, a potem dzieli napisy od nowa. Ręczne poprawki napisów wtedy znikają, więc wybierz styl **przed** poprawianiem.
     - Na koniec „Zapisz format klienta”, żeby każda kolejna rolka miała ten styl od razu.
   - **Wygląd napisów:**
     - *Klasyczny*: jak dotąd, słowo po słowie z podświetleniem;
     - *Kinetyczny*: drobne słowa i duża, pochylona fraza kluczowa w kolorze akcentu, schodkowo;
     - *Redakcyjny*: szeryfowy;
     - *Czysty*: drobny tekst i kluczowe słowo wersalikami.
   - **Słowa kluczowe** Hub wybiera sam: liczby, mocne i długie słowa, koniec frazy. Żeby wybrać samemu, w tekście napisu otocz słowo gwiazdkami: `byli *nastawieni*`. Gwiazdki nie pojawią się na filmie.
   - **Dekoracje słów**: po słowie w nawiasie kwadratowym dopisz znak: `ATH[o]` kółko „odręczne” wokół słowa, `spadki[_]` podkreślenie kreską, `uwaga[=]` zakreślacz, `dziś[🔥]` emoji, które wyskoczy po słowie (dowolne emoji, z klawiatury Windows: `Win` + `.`). Można łączyć z gwiazdkami: `*ATH*[o]`. Dekoracja rysuje się chwilę po tym, jak słowo pada. To samo poleceniem w asystencie: „zakreśl ATH kółkiem”, „podkreśl linią spadki”, „zakreśl uwaga”, „dodaj 🔥 po ATH”, „usuń kółko z ATH”.
   - Podgląd napisów w Hubie to ten sam kod co render, więc wygląda identycznie.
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
   - **„Gemini ogląda najlepsze fragmenty”** (domyślnie włączone; tylko linki do publicznych filmów YouTube, za darmo): po wstępnym wyborze z tekstu i czatu Gemini **ogląda** 9–18 kandydatów (obraz i dźwięk) i ocenia każdy: hook, czy jest zrozumiały bez kontekstu, puenta, emocje, obraz. Poprawia też start i koniec. To jego ocena decyduje o kolejności. Pod momentem widać te oceny na fioletowo, a w statusie „Gemini obejrzał N fragm.”.
   - **„Gemini ogląda też cały film”** (domyślnie wyłączone): wolniejsze i częściej „przeciążone”. Włącz tylko, gdy nagranie nie ma ani napisów, ani czatu.
   - Radar uczy się **gustu klienta**: momenty, które zaakceptowałeś albo z których zrobiłeś rolkę, i te odrzucone, idą jako przykłady do następnych radarów tego samego klienta. Odrzucaj więc śmiało to, co nietrafione.
   - „Transkrybuj Whisperem” zaznacz tylko wtedy, gdy automatyczne napisy YouTube są słabe. Zwykle Hub bierze napisy z YouTube i jest dużo szybciej.
   - Gdy film nie ma napisów (np. zaraz po zakończeniu streamu), Hub nie transkrybuje całości, tylko fragmenty, w których coś się dzieje (czat, głos, wskazania Gemini). Status radaru pokazuje, ile minut przeszło przez transkrypcję.
2. Kliknij **„Szukaj momentów”**. Hub pobiera sam dźwięk, napisy i zapis czatu (to ok. minuty dla godzinnego streamu) i szuka miejsc, gdzie czat wybucha, głos jest mocniejszy, padają mocne słowa i liczby.
3. **Ocena AI** (jeśli AI jest niedostępne – brak klucza, wyczerpany darmowy limit, przeciążony Google – radar i tak pokaże momenty z tego, co ma, z żółtą informacją dlaczego):
   - **Gemini przeciążony albo limit na minutę:** nic nie musisz robić. Hub sam spróbuje ponownie (po 3, 5, 10, 15, 30… min, do 8 razy) i napisze, o której. To, co Gemini już ocenił, nie jest wysyłane drugi raz. Możesz kliknąć **„Spróbuj teraz”** albo **„Nie ponawiaj”**. Hub może być w tym czasie otwarty i robić co innego; po ponownym uruchomieniu Huba ponawianie trwa dalej.
   - **Wyczerpany dzienny limit:** Hub spróbuje sam następnego dnia ok. 9:10 (wtedy Google odnawia limit).
   - Autopilot rusza dopiero po pełnej ocenie, nie z oceny „na pół gwizdka”.
   - przy darmowym dostawcy (Gemini, Ollama, Bez AI) rusza sama;
   - przy Claude Hub najpierw pokazuje koszt i czeka na **„Uruchom ocenę AI”**.
4. **Lista momentów:** każdy ma ocenę 0–100, czas, tytuł, tekst hooka na ekran, uzasadnienie i tagi (np. „czat ×4,3”).
   - Tytuł i hook **fioletowe** = zaproponowane przez AI, jeszcze nie zatwierdzone.
   - **„Zrób rolkę”** tworzy z momentu zwykłą rolkę (zakładka Rolki). Dalej pracujesz jak w rozdziale 2.
     - **Hook trafia na ekran**: rolka dostaje na start grafikę „Tytuł na start” z tekstem hooka. Z „Zrób rolkę” jest fioletowa (zatwierdź albo usuń), w autopilocie od razu zatwierdzona.
     - Hub pobiera moment z **zapasem 10 s** z każdej strony. Jeśli start albo koniec jest za wcześnie lub za późno, zmień go w „Zakres rolki” w edytorze (do 10 s w każdą stronę). Bez ponownego pobierania; napisy dla dołożonego kawałka pojawią się same po chwili.
   - Fragmenty, w których prowadzący czyta reklamę albo podaje kod rabatowy, dostają niższą ocenę i tag **„reklama / sponsor?”**.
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
- **Świece AT (od 2026-12-08):** w „Wykres coina” wybierz coin i tryb **„Świece AT (dzień nagrania)”**.
  - Otwórz bibliotekę z edytora rolki i ustaw odtwarzanie tam, gdzie prowadzący mówi o wykresie. Data i godzina ustawią się same na **tę minutę nagrania** (przycisk „Moment z filmu” wraca do niej), więc wykres pokazuje rynek z dnia nagrania, a nie dzisiejszy.
  - Ze streamu YouTube czas jest dokładny. Przy zwykłym filmie YouTube podaje tylko czas publikacji, więc popraw datę, jeśli wiesz, kiedy nagrywano. Przy pliku z aparatu czas bierze się z zegara aparatu.
  - Świeca: 5 min – 1 dzień (do omawiania dnia zwykle 1 godzina, tygodni: 4 godziny lub 1 dzień).
  - Dane z Binance; coiny, których tam nie ma, z CoinGecko (wtedy bez wolumenu).
  - Na rolce to szablon **„Wykres AT”**: świece rysują się po kolei, w inspektorze wpisz poziomy po jednym w linii (np. `64k WSPARCIE`, `85 000 OPÓR`), wybierz MACD albo RSI pod wykresem, włącz lub wyłącz ATH, wolumen i stopkę ze źródłem.
  - **Od 2026-12-09 „Zaproponuj” robi to sam**, gdy prowadzący mówi o analizie technicznej (MACD, RSI, ATH, dywergencja, Fibo, średnie albo co najmniej dwa poziomy z cenami, np. „wsparcie na 82 tysiącach, opór 85”). Hub pobiera świece z tej minuty nagrania (interwał z wypowiedzi: „na dziennym”, „czterogodzinny”; inaczej 1 h) i wpisuje poziomy z wypowiedzianych cen. Propozycja jest fioletowa jak inne; świece dochodzą po kilku sekundach. Jeśli w notatce widzisz „brak daty nagrania”, wykres pokazuje dzisiejsze notowania: popraw datę albo usuń propozycję.
- **Fear & Greed (od 2026-12-09):** gdy prowadzący mówi o „fear and greed” / „strachu i chciwości”, „Zaproponuj” dokłada zegar z wartością indeksu **z dnia nagrania** (alternative.me). Możesz też dodać szablon „Fear & Greed (zegar)” ręcznie i wpisać wartość.
- **Plik lub link:** przeciągnij pliki z dysku (PNG, JPG, WebP, GIF, SVG) albo wklej link do obrazka. Przezroczyste marginesy Hub przycina sam.
- **Klipy wideo (od 2026-12-09):** w tym samym miejscu przeciągnij klip MP4, MOV, WebM albo MKV (do 400 MB).
  - Hub robi lekką kopię bez dźwięku, najwyżej 60 s (dłuższy klip zostanie skrócony), i miniaturę z ▶ i długością. W bibliotece filtr „Klipy”.
  - Kliknięty klip trafia na rolkę jako **„Karta wideo”**: klip w karcie z neonową ramką (kolor akcentu marki), z podpisem pod spodem, np. „Źródło: Reuters”. Proporcje 16:9, 1:1, 4:5 albo 9:16.
  - W inspektorze możesz przełączyć go na **„Przebitkę na pełny ekran”**: klip zasłania cały kadr, a jeśli ustawisz „Zmniejsz do karty”, po podanym czasie maleje do karty u góry, na środku albo na dole (jak u MaxData).
  - „Początek w klipie (ms)” wybiera, od którego miejsca klipu grać. Krótszy klip niż grafika zapętla się.
  - Wrzucaj tylko klipy, do których klient ma prawa (własne nagrania, stock z licencją). Logo i wizerunki osób to odpowiedzialność Twoja i klienta.
- **Przebitki (od 2026-12-09):** zakładka „Przebitki” w „Dodaj do biblioteki” (najpierw klucze, patrz §1 pkt 6).
  - Wpisz hasło (po polsku, np. „giełda”, „miasto nocą”, „pieniądze”), wybierz klipy albo zdjęcia i proporcje, kliknij **Szukaj**.
  - Kliknięty wynik Hub pobiera do biblioteki (klip jako lekką kopię). Autor i licencja są w podpowiedzi przy grafice.
  - Wyniki tego samego hasła Hub pamięta do końca dnia. Pexels pozwala na 200 wyszukiwań na godzinę, więc szukaj konkretnie.
  - Licencje Pexels i Pixabay pozwalają używać ich w rolkach klientów, także zarobkowo, bez podpisywania autora. Nie wolno sprzedawać ani udostępniać samych plików. Uważaj na logo marek i rozpoznawalne osoby w kadrze.
- **Wycinanie tła (od 2026-12-09):** w bibliotece najedź na zdjęcie i kliknij **✂** w lewym górnym rogu.
  - Hub robi kopię „(bez tła)”; oryginał zostaje. Trwa to ok. 15 s; za pierwszym razem Hub pobiera model (ok. 224 MB).
  - Wycięte zdjęcie trafia na rolkę jako **naklejka z białym obrysem**. W inspektorze „Obrys (naklejka)” zmienisz go na kolor akcentu albo wyłączysz.
  - Najlepiej działa na zdjęciach z wyraźną postacią lub przedmiotem. Włosy i drobne krawędzie bywają nierówne: sprawdź w podglądzie.
- **Propozycje przebitek:** w przepisach **Explainer** i **Breaking news** „Zaproponuj” dokłada fioletowe karty wideo albo podzielony ekran tam, gdzie prowadzący mówi o czymś, co dobrze pokazać (giełda, inflacja, złoto, ropa, dolar, nieruchomości, Chiny, USA, podatki, AI…).
  - Taka propozycja nie ma jeszcze klipu. Zaznacz ją i kliknij **„Znajdź przebitkę”**: biblioteka otworzy się z wyszukanym hasłem. Kliknięty klip wypełni propozycję i ją zatwierdzi.
  - Bez klipu propozycja nie trafi do renderu. Autopilot ich nie dodaje.
  - Tematów polityki, wojny i konkretnych osób Hub nie proponuje: tam wybierz klip sam, uważając na prawa.
  - Temat spoza listy? Napisz asystentowi z AI np. „dodaj przebitkę przy pustych półkach” albo „dodaj 2 przebitki”: AI wymyśli hasło po angielsku i doda taką samą propozycję.
  - W zakładce „Przebitki” pod wynikami jest **„Więcej wyników”** (kolejna strona).
  - **Podzielony ekran:** w inspektorze klipu (albo zdjęcia) wybierz szablon „Podzielony ekran”. Klip wjeżdża na górną albo dolną część kadru (ustawiasz, jaką część) z linią w kolorze akcentu.
    - Od 2026-12-09 obraz prowadzącego sam przesuwa się do drugiej połowy (twarz na jej środku), razem z wjazdem klipu. W MP4 i w podglądzie robi to Hub; w **Resolve** jest marker „Podział ekranu: przesuń obraz prowadzącego”, a przesunięcie (Tilt) ustawiasz sam.
    - Jeśli twarz w Twoim kadrze jest gdzie indziej niż w górnej części, wyłącz w inspektorze „Przesuń obraz prowadzącego”.

W polu „Klient” możesz przypisać grafikę do klienta (np. jego logo). Puste pole oznacza grafikę dla wszystkich.

**Grafiki na rolce** (prawy panel edytora, sekcja „Grafiki”). Od 2026-12-07 grafiki to gotowe, animowane **szablony**, nie pojedyncze obrazki. Podgląd w Hubie i render to ten sam kod, więc wygląda identycznie.

1. Ustaw film w momencie, w którym ma wejść grafika, i kliknij **„+ Dodaj grafikę”**. Wybierz szablon:
   - **Karta ceny**: logo coina, cena, która „odlicza” do wartości, zmiana % na zielono albo czerwono;
   - **Duża liczba**: liczba z puenty („82k”, „+40%”, „3x”) wskakuje z rozmyciem, odlicza i ląduje z iskrami;
   - **Plakietka coina**: logo i ticker w szklanej plakietce;
   - **Strzałka z podpisem**: np. „TU ODBICIE” ze strzałką i kółkiem wokół miejsca na wykresie;
   - **Tytuł na start**: hasło na pierwsze sekundy. Słowo w `*gwiazdkach*` dostaje kolor akcentu;
   - **Akcent słowa**: pieczątka typu „UWAGA”, „SPADKI”, „WZROSTY” z ikoną;
   - **Pasek z podpisem**: np. „Obserwuj po więcej”;
   - **Pasek postępu**: cienki pasek u góry przez całą rolkę;
   - **Linia poziomu**: opór, wsparcie albo cel z etykietą, rysuje się po wykresie (przepis „Analiza techniczna” proponuje ją sam);
   - **Błysk**: krótki rozbłysk całego kadru (biały albo w kolorze marki) na cięciu albo mocnym słowie. Zostaw go krótkiego (ok. 0,3 s); „Siła” zmienia jasność;
   - **Ranking (lista 1–10)**, jak u Kleina:
     - u góry tytuł, z boku numery;
     - przy każdej pozycji logo coina wyskakuje przy mówiącym, leci na swoje miejsce, a u góry pojawia się nagłówek („Zcash?”);
     - pozycje wpisujesz w polu „Pozycje”, jedna w linii: `9 Aster @1.2` (miejsce, nazwa, sekunda od początku grafiki);
   - **Licznik (bębenek cyfr)**: cyfry kręcą się w kafelkach jak w automacie i lądują po kolei od lewej na liczbie („82 000 $”). Mocniejszy niż „Duża liczba” przy cenach i kwotach. „Kafelki pod cyframi” można wyłączyć;
   - **Piktogramy (1 na 10)**, jak u MaxData: siatka ludzików (albo monet, domów, portfeli), z których część podświetla się po kolei. Ustawiasz liczbę ikon, ile podświetlić, ile w rzędzie i podpis (`*3 na 10* osób traci`). „Zaproponuj” wstawia je sam, gdy klient mówi „trzech z dziesięciu”, „1 na 10”, „co piąty”;
   - **Breaking news (pasek PILNE)**: czerwony blok „PILNE” z migającą kropką, nagłówek i przewijane tematy pod spodem (oddziel je `•`), wejście z „glitchem”. Przepis „Breaking news” wstawia go sam na pierwsze 3,5 s z pierwszym zdaniem jako nagłówkiem;
   - **Tier lista (S–F)**, jak u Marka: rzędy S, A, B, C, D, F zapełniają się w trakcie rolki. Linia `S Samochód @3` wrzuca „Samochód” do rzędu S w 3. sekundzie. Coin z biblioteki dostaje logo, a reszta to napis w kolorze akcentu;
   - **„Z biblioteki”**: logo coina (staje się plakietką), wykres coina (animowany wykres na żywo) albo dowolny obraz.
2. Na podglądzie 9:16 **kliknij grafikę i przeciągnij ją**. Niebieski róg zmienia rozmiar.
3. Na liście kliknij grafikę. Rozwinie się **inspektor**:
   - czas wejścia i wyjścia (⇤ i ⇥ ustawiają bieżący moment), ⧉ duplikuje grafikę w bieżącym momencie;
   - **teksty i liczby szablonu** (np. cena, ticker, napis), kolor, ikona, styl;
   - **wejście**: wyskok, wjazd z każdej strony, zoom z rozmyciem, odsłonięcie, spadnięcie z odbiciem, pieczątka, pojawienie;
   - **wyjście** i ruch **„W trakcie”** (unoszenie, pulsowanie, kołysanie);
   - **rozmiar** i **obrót** (dwuklik na suwaku obrotu zeruje), „Środek”, „Domyślny wygląd”.
4. **„Zaproponuj”:** Hub czyta, co mówi klient, i sam układa grafiki:
   - liczba z ceną przy coinie („82 tysiące dolarów” przy Bitcoinie) → **karta ceny**;
   - inne mocne liczby („+40%”, „3 razy”) → **duża liczba**;
   - pierwsza wzmianka coina (także odmieniona: „bitcoina”, „solany”) → **plakietka**;
   - „uwaga”, „spadki”, „wzrosty”, „krach”… → **akcent słowa** (najwyżej 2 na rolkę);
   - gdy klient robi ranking („Aster, numer 9 … Toncoin, miejsce 8”, min. 3 pozycje) → jeden **ranking** na całą rolkę z logo coinów. Te coiny nie dostają już osobnych plakietek.

   Hub pilnuje rytmu: min. 3 s między grafikami, ok. jedna na 5 s, nic w ostatniej sekundzie. Karty stawia obok głowy, a liczby i akcenty nad wykresem, z dala od napisów i przycisków TikToka/Reels.
   Propozycje są **fioletowe** i **nie trafią do renderu, dopóki ich nie zatwierdzisz** („Zatwierdź” albo „✓ Zatwierdź wszystkie”). Ponowne „Zaproponuj” zastępuje niezatwierdzone propozycje. Stare grafiki z wcześniejszej wersji (emoji) zostają, dopóki ich nie usuniesz (×).
5. **„Styl grafik (marka klienta)”** (na dole sekcji): kolory (akcent, wzrost, spadek, tekst, tło kart), wygląd kart (szkło, pełne, neon, bez tła), czcionki, zaokrąglenie, poświata, cień. Zmiana od razu dotyczy wszystkich grafik rolki. **„Zaktualizuj format”** zapamięta styl dla klienta.
6. **„Ustaw jako domyślne miejsce grafik”:** dotyczy obrazów z biblioteki. Zaznacz grafikę, ustaw ją, gdzie lubi dany klient, i kliknij ten przycisk. Potem „Zaktualizuj format” zapamięta to w formacie klienta.

**Efekty** (prawy panel edytora, sekcja „Efekty”, nad kamerą). Cały wygląd rolki jednym kliknięciem.

- **Karty przepisów.** Klik w kartę daje fioletowe propozycje grafik i kamery w tym stylu (jak „Zaproponuj”, ale z innym charakterem). Zatwierdzasz je jak zwykle.
  - **Styl domowy**: jak dotąd.
  - **Analiza techniczna**: „opór / wsparcie / cel” z liczbą („opór na 85 tysiącach”) rysuje **linię poziomu** na wykresie, a kamera najeżdża na wykres (w układzie twarz + wykres).
  - **Breaking news**: błysk na liczbach i ostrzeżeniach, mocne zbliżenia, pasek postępu.
  - **Hype**: grafika mniej więcej co 3 s, zbliżenie co 4 s, błysk na liczbach, na końcu „Obserwuj po więcej”.
  - **Ekspert** (jak u Kleina): powolne, delikatne najazdy, płynne wejścia, bez błysków.
  - **Explainer** (jak u MaxData): coś zmienia się co ok. 2 s, karty na przemian z lewej i z prawej.
  - **Ranking / lista**: lista 1–10 i zbliżenie przy każdej pozycji.
  To samo z klawiatury: `Ctrl+K` → „Przepis: Hype” itd.
- **„🎲 Przelosuj”** (klawisz **R**): nowe warianty propozycji przy **tej samej treści i tych samych momentach**: inne wejścia i wyjścia, karty po drugiej stronie, lekko inny obrót i siła zbliżeń. Zatwierdzone rzeczy zostają. Każde „Przelosuj” daje kolejny wariant, a podgląd i render zawsze pokazują to samo.
- **Suwak „Spójny ↔ Odważny”**: „Spójny” to zawsze styl domowy klienta (Przelosuj wtedy nic nie zmienia), „Odważny” losuje szeroko. Domyślnie 30%. Niektóre przepisy (Hype, Breaking news) same podnoszą odwagę.
- Hub pamięta wygląd **10 ostatnich rolek klienta** i unika powtórek, żeby kolejne rolki nie wyglądały identycznie.
- **Przepis i suwak zapisuje „Zaktualizuj format”**, a autopilot stosuje przepis z formatu sam.

**Asystent: „Powiedz, co zmienić…”** (pole pod filmem, klawisz **/**). Piszesz polecenie po polsku, Enter, a zmiana pojawia się na fioletowo jako propozycja.

- Polecenia, które Hub zna **bez AI** (natychmiast i za darmo; linia pod polem pokazuje „Bez AI · …” i czas):
  - `dodaj linię wsparcia na 64k od 0:12`, `linia oporu 85 tysięcy 0:05–0:09`
  - `pokaż cenę BTC 82 tysiące gdy mówi o ATH`, `dodaj liczbę +40% na zielono tutaj`
  - `dodaj plakietkę solany na początku`, `pieczątka „uwaga” przy słowie spadki`, `tytuł „Nikt wam *tego* nie powie” przez 3 s`
  - `strzałka w dół „TU ODBICIE” 0:07`, `wezwanie „Obserwuj po więcej” na końcu`, `dodaj pasek postępu`
  - `zoom na wykres przez 3 s`, `przybliż o 30% gdy mówi o ATH`, `powolny najazd na początku`, `błysk na 0:12`
  - `usuń drugą plakietkę`, `usuń ostatnią grafikę`, `wydłuż tytuł o 2 s`, `przesuń plakietkę na 0:15`, `przesuń pierwszą plakietkę wyżej`
  - `podkreśl ATH`, `wyróżnij „no więc”`, `zrób z tego Hype`
  - `licznik 82 tysiące dolarów`, `piktogramy 3 na 10 osób traci`, `breaking news „Bitcoin powyżej 100k” na początku`
  - `zakreśl ATH kółkiem`, `podkreśl linią spadki`, `dodaj 🔥 po ATH`
  - **Odręczne zaznaczenie czegoś na obrazie** (cena na wykresie, logo, świeca): `narysuj kółko na cenie`, `hand drawn circle tutaj`, `czerwona ramka na wykresie przez 3 s`, `odręczna strzałka`, `podkreślenie pod ceną`, `krzyżyk na wykresie`, `duże zielone kółko`. Kółko pojawia się **na środku kadru i od razu jest zaznaczone**: przeciągnij je na podglądzie na cenę, a róg ramki zmienia rozmiar. Kształt, kolor, grubość i wysokość zmienisz w inspektorze grafiki. Hub (także AI) nie widzi obrazu, więc miejsce wskazujesz Ty.
  - `zakreśl ATH kółkiem` to co innego: kółko wokół **słowa w napisach**.
  - **Wskaźniki i formacje poglądowo** (grafika „Schemat AT”: przykładowe świece, bez prawdziwych cen, z napisem „SCHEMAT POGLĄDOWY”): `wykres macd od dołu`, `MACD przecina od góry`, `RSI wyprzedanie`, `rsi powyżej 70`, `bycza dywergencja`, `niedźwiedzia dywergencja`, `golden cross`, `krzyż śmierci`, `wybicie oporu`, `przebicie wsparcia`, `odbicie od wsparcia`, `podwójne dno`, `podwójny szczyt`, `głowa z ramionami`, `odwrócona głowa z ramionami`. Wykres rysuje się na żywo, a w momencie zdarzenia (przecięcie, wyjście ze strefy, wybicie) pojawia się kółko z podpisem. W inspektorze zmienisz „Co pokazać”, tytuł i **„Wariant”** (inny przebieg świec, gdy dwa schematy w rolce wyglądałyby tak samo).
  - **Fear & Greed poglądowo**: `ekstremalnie niskie poziomy fear and greed` (9), `fear and greed 12`, `skrajna chciwość` (91), `chciwość` (72). Bez daty i źródła, bo to nie odczyt z dnia nagrania.
  „tutaj” albo brak czasu = miejsce odtwarzania.
- **Propozycje grafik z nagrania** robią to samo same: gdy prowadzący mówi o MACD/RSI, a w rolce nie pada coin (albo mówi o formacji: dywergencja, golden cross, podwójne dno, głowa z ramionami, wybicie), Hub proponuje schemat poglądowy zamiast wykresu z danymi. Gdy mówi o poziomie Fear & Greed („ekstremalny strach”), a indeksu z dnia nagrania nie ma, zegar pokazuje opisany poziom bez daty.
- Resztę („niech logo coina przeleci do rogu”, „zrób to bardziej dynamiczne w drugiej połowie”) Hub wysyła do **AI** (dostawca z Ustawienia → AI). Linia pod polem pokazuje wtedy dostawcę i **koszt przed Enterem** (Gemini: 0 zł).
- Pod polem pojawia się **pasek zmian**: opis, co powstało, „◎ Pokaż” (przewija podgląd do zmiany i zaznacza jej grafikę), „✓ Zatwierdź” (klawisz **A**), „✗ Odrzuć” (**X**). Nowa propozycja (też od AI) sama przewija podgląd i zaznacza grafikę. Odrzucenie przywraca dokładnie to, co było. **Ctrl+Z** cofa ostatnią zmianę, także zatwierdzoną. Jeśli części polecenia nie dało się wykonać, pasek pokazuje „pominięte: N” (szczegóły po najechaniu myszą).
- **↑** przywołuje poprzednie polecenia, **☆** zapisuje polecenie jako przycisk pod polem (np. Twoje stałe „zoom na wykres przez 3 s”).
- `Ctrl+K`: wpisz polecenie i wybierz „Asystent: …”.
- **„✨ Dopracuj z AI”** (sekcja „Efekty”): AI przegląda całą rolkę w stylu wybranego przepisu i proponuje poprawki (grafiki, kamera, wyróżnienia). Najpierw pokaże koszt. Zatwierdzasz albo odrzucasz całość jak wyżej.

**Puste miejsca** (cienki pasek pod suwakiem filmu). Pomarańczowe fragmenty to miejsca, gdzie **obraz nie zmienia się dłużej niż próg** (cięcie, grafika i ruch kamery liczą się jako zmiana; propozycje dopiero po zatwierdzeniu). Obok: „Zmiana obrazu średnio co X s”.
- Kliknij pomarańczowy fragment, żeby do niego przejść.
- **„Wypełnij”** proponuje zbliżenia (na najdłuższych słowach) i grafiki **tylko w pustych miejscach**. Reszta rolki zostaje.
- Próg ustawisz w „Efektach” („Puste miejsce po”, domyślnie 3 s). Dla MaxData raczej 2 s, dla Kleina 5 s.

**Kamera** (prawy panel edytora, sekcja „Kamera”, nad grafikami). Rolka nie stoi w miejscu: kadr prowadzącego płynnie się przybliża na mocnych momentach.

- **„+ Zbliżenie”** (albo klawisz **Z**, albo `Ctrl+K` → „Zbliżenie kamery w miejscu odtwarzania”) dodaje zbliżenie w bieżącym momencie: ok. 1,6 s, 118%, z płynnym wjazdem i powrotem.
- Na liście ustawisz **powiększenie** (108–150%) i **na co najeżdża** kamera: prowadzący albo wykres. Kliknięcie ruchu przewija film do jego początku, × go usuwa.
- **„Zaproponuj”** (tu albo w grafikach, to jedno polecenie) układa też kamerę:
  - powolny **najazd na start** (107%, przez cały hook, 2,4 s);
  - **zbliżenia na akcentach**: wypowiedziane liczby („82 tysiące”, „+40%”), „uwaga”, „spadki”, „krach”… oraz momenty grafik;
  - rytm: ok. jedno zbliżenie na 7 s, między nimi spokojny kadr (min. 1,5 s), nic w ostatnich 1,5 s.
  Propozycje są **fioletowe** i nie trafią do renderu, dopóki ich nie zatwierdzisz. Autopilot zatwierdza je sam.
- Podgląd w Hubie pokazuje dokładnie to, co wyjdzie w MP4.
- **W Resolve** zbliżenie to **osobny klip z większym powiększeniem** (skok, jak „punch-in”) i lawendowy marker „Kamera: zbliżenie”. Płynny najazd w Resolve zrobisz klatkami kluczowymi Zoom w Inspektorze, jeśli chcesz. Przycięcie klipów w miejscach zbliżeń jest celowe; dalej możesz je przesuwać i skracać jak zwykle.
- Przy cięciu pauz i dubli (sekcja 6) zbliżenia przesuwają się razem z tekstem. Zbliżenie w wyciętym fragmencie znika.

Render grafik korzysta z **Microsoft Edge** (jest w każdym Windows; Hub otwiera go bez okna). Jeśli w logu zobaczysz „Nie znaleziono przeglądarki Microsoft Edge”, zaktualizuj Edge. Po aktualizacji Huba `StudioFlow.bat` sam przebuduje interfejs (ok. 1 min), bo silnik grafik jest jego częścią.

### Przejścia i efekty (od 2026-12-09)

W edytorze rolki, pod „Kamerą”, jest sekcja **„Przejścia i efekty”**:

- **Whip** (szybkie przesunięcie z rozmyciem), **Zoom**, **Błysk**, **Glitch** (rozszczepienie kolorów i drganie) i **Wstrząs**.
- Wybierz rodzaj i kliknij **„+ Dodaj”**: przejście samo staje na najbliższym cięciu (do 1,5 s od miejsca odtwarzania). Klawisz **T** dodaje whip na najbliższym cięciu. Wstrząs, glitch i błysk możesz dać też w dowolnym miejscu.
- Siła 50/100/150%, przy whipie strzałka zmienia kierunek.
- Przepisy **Hype** (błysk, whip, zoom i wstrząs na liczbach) i **Breaking news** (glitch, błysk) proponują przejścia same po „Zaproponuj”, ale tylko w rolce z cięciami (np. po „Wytnij pauzy” w surówce). Propozycje są fioletowe, do renderu idą zatwierdzone.
- W **MP4** efekty są wypalone. Grafiki i napisy się nie ruszają, czas rolki się nie zmienia.
- W **Resolve** Hub ich nie wstawia, bo Resolve ma lepsze przejścia. Na timeline'ie są markery w kolorze **Sand** („Przejście: whip” itd.): wstaw tam swoje przejście albo efekt.
- Efekty da się też dodać **asystentem**, także bez AI: „whip na cięciu”, „przejście zoom w 0:14”, „przejście w prawo”, „glitch tutaj”, „mocny wstrząs na słowie krach”. Przejście staje na najbliższym cięciu (najdalej 1,5 s od wskazanego miejsca; dalej Hub odpowie, że nie ma cięcia). Jak każdą zmianę asystenta zatwierdzasz ją (A), odrzucasz (X) albo cofasz.

## 5. Praca z Resolve

- Timeline od Huba ma w nazwie `· SF xxxxxx`. Każda zmiana w Hubie (kadry, napisy, zakres) tworzy po wysłaniu **nowy** timeline z innym kodem. Poprzednia wersja zostaje nietknięta.
- W tej wersji napisy trafiają do Resolve jako **przezroczysta warstwa wideo** na najwyższej ścieżce (nad grafikami), a nie jako edytowalny tekst. Żeby zmienić napis, popraw go w Hubie i wyślij jeszcze raz.
- Materiał trafia do binu **StudioFlow** w Media Pool.
- Pliki dla Resolve (fragment VOD, nakładka napisów, grafiki) Hub kopiuje do `<folder z gotowymi rolkami>\<klient>\Resolve\<nazwa timeline'u>\`. **Nie usuwaj tego folderu, dopóki pracujesz nad tym timelinem**, bo Resolve pokaże „Media Offline”. Po oddaniu rolki stare foldery możesz usuwać.
- **Grafiki** trafiają na osobne ścieżki nad kadrami, każda jako osobny klip z przezroczystością. Możesz je w Resolve przesuwać w czasie, skracać albo usuwać. Żeby zmienić wygląd grafiki, zmień ją w Hubie i wyślij jeszcze raz.
- Hub sam ustawia timeline na 1080×1920 i fps materiału. Nie trzeba zmieniać ustawień projektu (domyślne 24 kl./s Ci nie przeszkadza).
- **Markery na timelinie** podpowiadają, co zrobił automat. Najedź na marker albo otwórz listę markerów (Index → Markers), żeby zobaczyć notatkę:
  - fioletowy na początku: sama rolka (nazwa);
  - różowy **„Hook”**: tytuł na start, w notatce jego tekst;
  - zielony **„Grafika: …”**: każda grafika, na całej jej długości;
  - **cięcia automatu**: czerwony „dubel”, żółty „yyy”, niebieski „pauza”. Stoją dokładnie na cięciu, w notatce jest, ile wycięto i jakie słowa. Jeśli cięcie jest złe, wydłuż sąsiedni klip w Resolve albo przywróć fragment w Hubie;
  - lawendowy **„Kamera: zbliżenie”**: w tym miejscu jest zbliżenie (w Resolve skok na osobnym klipie, w MP4 płynne);
  - turkusowy **„Sprawdź napisy”**: napisy nikt jeszcze nie sprawdził (prosto z transkrypcji), na całej ich długości. Literówkę popraw w Hubie i wyślij jeszcze raz.
  - Resolve trzyma jeden marker na klatkę, więc dwa w tym samym miejscu stoją klatkę obok siebie.
- Gdy Resolve jest otwarty, rozpoznawanie mowy działa na procesorze, żeby nie zabierać pamięci karty. Jest wtedy wolniejsze, to normalne. Przy zamkniętym Resolve Hub używa karty graficznej.

## 6. Surówka z dysku: automatyczne cięcie

Gdy klient (np. Marek) przysyła surowe nagranie z aparatu:

1. **Nowa rolka → plik z dysku**, wskaż nagranie. Hub zrobi transkrypcję jak przy VOD.
   - **Kilka ujęć z karty** (C0001, C0002…): zaznacz je w Eksploratorze w kolejności nagrania, Shift + prawy klik → „Kopiuj jako ścieżkę” i wklej. Każdy plik trafi do osobnej linii.
   - Hub połączy je po kolei w jedno nagranie bez utraty jakości.
   - Pliki muszą mieć te same ustawienia nagrywania (kodek, rozdzielczość, kl./s). Jeśli nie mają, Hub napisze, czym się różnią.
   - Połączony plik zajmuje tyle miejsca co oryginały razem (w danych Huba na C:).
2. W edytorze pod „Zakres rolki” kliknij **„Wytnij pauzy i duble”** (albo `Ctrl+K` → „Wytnij pauzy i duble”). Automat, bez AI i bez internetu:
   - skraca pauzy do ok. 0,2 s;
   - wycina „yyy” i „eee”;
   - przy powtórzonym zdaniu zostawia **późniejsze** ujęcie.
3. Po chwili pojawi się fioletowe podsumowanie, np. „Wycięto 0:12.3 · 24 części · duble: 3”. Podgląd od razu przeskakuje wycięte fragmenty. Napisy i grafiki przesuwają się razem z treścią, a Twoje poprawki napisów zostają.
4. **Zoom na cięciach** (obok podsumowania, domyślnie 115%): co druga część jest przybliżona na mówiącego, więc skok obrazu wygląda jak zmiana kadru. Wykres się nie przybliża. „bez” wyłącza zoom. W Resolve to zwykły Zoom klipu w Inspektorze, który możesz zmienić.
5. **Wycięte fragmenty**: pod podsumowaniem jest lista tego, co automat wyciął (duble, „yyy”, pauzy dłuższe niż sekunda), fioletowa i przekreślona.
   - Klik w tekst pokazuje to miejsce w podglądzie (sekundę przed cięciem).
   - **„Przywróć”** wstawia fragment z powrotem. Napisy tego fragmentu wrócą same, a Twoje poprawki w pozostałych napisach zostają.
6. **Samo po przygotowaniu** (obok przycisku): ustawienie formatu, dzięki któremu każda nowa rolka tego formatu (także z autopilota) od razu dostaje cięcie:
   - „pauzy i „yyy”” dla streamów (Klein): celowe powtórzenia zdań zostają;
   - „pauzy, „yyy” i duble” dla surówki z aparatu (Marek).
   - Po zmianie kliknij „Zaktualizuj format”.
7. Nie pasuje nic? **„Przywróć całość”** usuwa cięcia. Napisy ułożą się wtedy od nowa z transkryptu, więc ręczne poprawki napisów przepadną.
8. Render i „Wyślij do Resolve” jak zwykle. W Resolve **każde cięcie to osobny klip** na osi, więc możesz je dalej przesuwać i skracać.

### Obraz i dźwięk (S-Log3, głośność)

Sekcja **„Obraz i dźwięk”** w prawym panelu edytora. Ustaw ją raz w formacie klienta („Zapisz format klienta”), a każda następna rolka ma to samo.

- **Materiał: S-Log3 (Sony)** dla nagrań z aparatu w S-Log3 (szary, płaski obraz).
  - Hub zamienia go na zwykły, kontrastowy obraz. Widać to od razu w podglądzie 9:16 i tak samo wychodzi w MP4.
  - W Resolve Hub nakłada ten sam LUT na **każdy klip** (pierwszy węzeł na stronie Color). Możesz dalej gradować na kolejnych węzłach. Plik LUT leży obok mediów rolki, np. `…\Resolve\<timeline>\slog3_to_rec709.cube`.
  - To neutralna baza, nie „look” klienta. Ciepło skóry czy głęboką czerń jak u Marka nadal robisz w Resolve.
  - **Ekspozycja**: suwak ±2 EV. Jeśli nagrywasz S-Log3 „na prawo” (+1 do +2 EV, jak wielu operatorów), przesuń w lewo, aż skóra wygląda normalnie. Dwuklik zeruje.
  - Aparat nie zapisuje w pliku, że to S-Log3, więc Hub nie wykryje tego sam. Ustaw to w formacie Marka.
- **Głośność**: domyślnie **−14 LUFS**, czyli poziom TikToka, Reels i Shorts.
  - Hub mierzy rolkę i ustawia ją równo, ze szczytami najwyżej −1 dB.
  - „Bez zmian” zostawia dźwięk jak w źródle.
  - **Działa w MP4.** W Resolve dźwięk jest na razie oryginalny: tam użyj Normalize Audio Levels albo Fairlight.
- **„Oczyść głos”**: wycina dudnienie (poniżej 80 Hz) i delikatnie wyrównuje głos. Włącz przy nagraniach z aparatu i ze streamów.


## 7. Aparat i pliki

- **Nagrywaj w H.265 (XAVC HS)**, jeśli możesz. Komputer dekoduje go sprzętowo (Quick Sync), więc wszystko działa szybciej niż przy H.264 4:2:2, który idzie tylko na procesorze.
- Pionowe nagrania z aparatu są obsługiwane: Hub odczytuje obrót z pliku.
- Dźwięk z YouTube Hub zawsze pobiera w AAC, bo Resolve nie czyta Opusa. Nie musisz nic konwertować.
- Klipuj tylko materiały, do których klient ma prawa.

## 8. Do sprawdzenia i odesłania

Po pierwszych dniach pracy daj znać:

- [ ] Czy po „Wyślij do Resolve” **kadry twarzy i wykresu na timelinie wyglądają tak samo jak w podglądzie w Hubie**. To najważniejszy test, bo ta część była pisana bez Resolve. Jeśli nie, zrób zrzut ekranu timeline'u i podglądu z Huba.
- [ ] Ile trwa przygotowanie rolki (od wklejenia linku do statusu „Gotowa”) przy zamkniętym i przy otwartym Resolve.
- [ ] **Czy transkrypcja liczy się na karcie graficznej.** Przy pierwszej rolce (najlepiej przy zamkniętym Resolve) kliknij w „Zadania” **„Log”** przy przygotowaniu rolki. Ma tam być „Urządzenie: cuda”. Jeśli widzisz „Transkrypcja na GPU nie powiodła się – ponawiam na CPU”, wszystko i tak się zrobi, tylko wolniej; skopiuj wtedy cały log i wyślij.
  - Jeśli w logu jest „Środowisko GPU wtyczki … nie zainstalowało się – uruchamiam ją bez bibliotek CUDA”, to biblioteki karty graficznej nie dały się pobrać (np. NVIDIA wycofała plik dla Windowsa). Rolka i tak się zrobi, na procesorze. Wyślij log, poprawię wersję.
- [ ] Czy rozpoznawanie mowy po polsku jest wystarczająco dokładne. Które słowa (nazwy coinów, giełd, nazwiska) wychodzą źle? Trafią do słownika.
- [ ] Które czcionki, kolory i animacje napisów mają klienci. Najlepiej po jednej przykładowej rolce każdego klienta.
- [ ] **Markery:** wyślij do Resolve rolkę po automatycznym cięciu. Czy markery cięć stoją na cięciach, a notatki są czytelne? Czy ich nie jest za dużo? Kolory pasują, czy wolisz inne?
- [ ] **Przepisy:** wypróbuj każdy przepis na tej samej rolce Kleina, MaxData i Marka. Który pasuje do którego klienta? Co w przepisie jest „nie tak” (za gęsto, za mocne zbliżenia, złe wejścia)? Ustaw przepis w formacie klienta i daj znać, który wybrałeś.
- [ ] **Przelosuj i suwak:** czy po kilku „R” warianty są ciekawsze, a nie przypadkowe? Przy jakim położeniu suwaka rolki klienta wyglądają jeszcze „jak jego”?
- [ ] **Dźwięki — pytanie przed kolejnym krokiem:** czy Twoi klienci (Klein, MaxData, Marek) chcą w rolkach **dźwięków efektów** (pop przy wejściu grafiki, „whoosh” przy zbliżeniu, tykanie przy liczniku, uderzenie przy błysku)? Jeśli tak, to u którego klienta i jak głośno (ledwo słyszalne czy wyraźne)? Od odpowiedzi zależy, czy to robię.
- [ ] **Nowe szablony:** wypróbuj licznik, piktogramy i pasek PILNE (przepis „Breaking news”) w 2–3 rolkach. Czy licznik nie trwa za długo (ok. 1,5 s)? Czy piktogramy wyglądają jak u MaxData (jeśli nie, zrzut ekranu ich rolki)? Czy dekoracje słów w napisach (kółko, podkreślenie, zakreślacz, emoji) są czytelne na telefonie?
- [ ] **Świece AT i czas nagrania:** zrób „Świece AT” dla 2–3 rolek (ze streamu i z pliku z aparatu). Czy wykres kończy się na tej minucie, o której mówi prowadzący (porównaj z TradingView)? Przy pliku z aparatu: czy godzina się zgadza, czy przesunięta o 1 h (zegar aparatu)? Napisz, ile wynosi przesunięcie. Czy klienci używają MACD/RSI, czy innych wskaźników (średnie, Fibo)? Czy „Zaproponuj” dodaje wykres AT tam, gdzie trzeba (i nie tam, gdzie nie trzeba)? Jakich słów AT używają prowadzący, a Hub ich nie łapie? Czy zegar Fear & Greed pasuje do stylu klientów?
- [ ] **Wycinanie tła:** wytnij tło z 3–4 zdjęć, jakich używasz (osoba, przedmiot, logo na tle). Czy krawędzie są dobre? Ile to trwa przy otwartym Resolve?
- [ ] **Propozycje przebitek:** zrób 2 rolki w przepisie Explainer. Czy propozycje są w dobrych miejscach i czy hasła trafiają? Jakich tematów brakuje (wypisz słowa)?
- [ ] **Przebitki:** po założeniu kluczy wyszukaj 3–4 hasła, których używasz u klientów. Czy wyniki pasują (po polsku i po angielsku)? Czy podzielony ekran przydałby się z przesunięciem prowadzącego do drugiej połowy, zamiast zasłaniania?
- [ ] **Klipy wideo:** wrzuć 2–3 przebitki (np. z telefonu albo ze stocku) i zrób rolkę z „Kartą wideo” i „Przebitką na pełny ekran” zmniejszaną do karty. Czy podgląd w Hubie nadąża przy odtwarzaniu? Czy w MP4 klip jest płynny i zgadza się z podglądem? Jakich proporcji i podpisów używają klienci (MaxData)?
- [ ] **Przejścia:** zrób 2–3 rolki z cięciami w przepisie Hype albo Breaking news. Czy przejścia w MP4 wyglądają dobrze (whip nie za długi, glitch nie za mocny)? Których rodzajów używają Twoi klienci, a których nie? Czy w Resolve wolisz markery i własne przejścia, czy żeby Hub wstawiał gotowy klip z efektem nad cięciem?
- [ ] **Asystent — 40 poleceń:** zapisz (w notatniku) ok. 40 poleceń, które naprawdę wydajesz przy montażu rolek klientów, tak jak byś je powiedział („daj tu zoom”, „wywal tę drugą plakietkę”…). Wypróbuj je w polu „Powiedz, co zmienić…” i odeślij listę z dopiskiem przy każdym: „Bez AI” / „AI dobrze” / „AI źle” / „nie zrozumiał”. Z tego rozbuduję parser, żeby najczęstsze polecenia nie kosztowały nic.
- [ ] **Dopracuj z AI:** na 2–3 gotowych rolkach kliknij „✨ Dopracuj z AI” (z Gemini i, jeśli masz klucz, z Claude). Czy propozycje coś wnoszą, czy tylko zaśmiecają? Ile z nich zatwierdziłeś?
- [ ] **Puste miejsca:** czy pomarańczowe fragmenty to rzeczywiście nudne momenty? Jaki próg pasuje każdemu klientowi? Czy „Wypełnij” robi z nich coś sensownego?
- [ ] **Kamera:** kliknij „Zaproponuj” w 2–3 rolkach i zatwierdź zbliżenia. Czy trafiają w mocne słowa, czy jest ich za dużo albo za mało? Czy 118% to dobry „punch-in” dla Twoich klientów (Klein, MaxData, Marek)? Czy w MP4 ruch jest płynny, bez drgań? W Resolve: czy skok na osobnym klipie Ci pasuje, czy wolisz, żeby Hub od razu wstawiał klatki kluczowe?
- [ ] Czy **grafiki w Resolve** stoją dokładnie tam, gdzie na podglądzie w Hubie, i pojawiają się w dobrym momencie.
- [ ] Czy **propozycje grafik** trafiają w sedno. Których coinów lub słów brakuje, a co proponuje niepotrzebnie?
- [ ] Jakie **grafiki i animacje** najczęściej robisz ręcznie, a ich tu jeszcze nie ma (zrzuty tweetów, porównania dwóch coinów, odliczanie…)?
- [ ] **Ranking i tier lista:** czy wyglądają jak u Kleina i Marka? Czy „Zaproponuj” wykrywa ranking z wypowiedzi (jak klient mówi miejsca)? Odeślij rolkę, przy której nie wykrył.
- [ ] **S-Log3:** wyślij jedną rolkę Marka do Resolve z „Materiał: S-Log3”. Czy na stronie Color każdy klip ma LUT w pierwszym węźle? Jeśli Hub napisze „Resolve nie przyjął LUT-a”, wyślij log. Czy obraz po LUT-cie jest dobrą bazą (skóra, czerń, przepalenia) w porównaniu z tym, jak gradujesz sam? Zrzut ekranu Hub vs Twój grade.
- [ ] **Autopilot ze streamu:** ustaw w formacie Kleina „Samo po przygotowaniu: pauzy i yyy” i zrób radar z autopilotem. Czy rolki są żywsze? Czy hook na starcie pasuje (treść, miejsce, czas 2,4 s)? Czy zapas 10 s wystarcza, żeby poprawić start i koniec?
- [ ] **Głośność:** czy rolka MP4 z −14 LUFS brzmi tak głośno jak inne rolki na TikToku/Reels? Jaką głośność oddajesz klientom teraz (jeśli wiesz)?
- [ ] **Cięcie surówki:** wytnij pauzy i duble w 1–2 surowych nagraniach od Marka. Czy coś ważnego wypadło? Czy zostały duble? Czy zoom 115% pasuje do stylu Marka? Napisz, w której sekundzie, i jeśli możesz, odeślij 1–2 minuty takiego nagrania (dostroję wykrywanie dubli).
- [ ] **Style klientów:** czy przyciski Marek / Klein / MaxData dają napisy bliskie ich rolkom? Co odbiega (krój, kolor, wielkość, położenie, które słowa są kluczowe)? Zrzut ekranu + jedno zdanie wystarczy.
- [ ] Jak długo trwa render z nowymi napisami (log: „Animacje grafik i napisów”) przy otwartym Resolve.
- [ ] **Nowe szablony grafik:** które wyglądają profesjonalnie, a które trzeba poprawić? Ustaw w „Styl grafik” kolory i czcionki każdego klienta i zapisz format. Odeślij po jednej wyrenderowanej rolce na klienta.
- [ ] Ile trwa krok „Animacje grafik” w logu renderu (linia „Silnik: … klatek”) i czy przy otwartym Resolve komputer nie zwalnia.
- [ ] **Radar z Gemini-sędzią:** zrób radar z linku YouTube (opcja „Gemini ogląda najlepsze fragmenty” włączona). Czy w statusie jest „Gemini obejrzał N fragm.”? Czy kolejność jest lepsza niż wcześniej? Jeśli Gemini był przeciążony: czy Hub sam dokończył ocenę później (o której)?
- [ ] **Radar:** czy najwyżej ocenione momenty to naprawdę te, które byś wyciął? Zapisz 2–3 przykłady trafionych i nietrafionych (link + czas). Z tego nauczymy Radar gustu każdego klienta.
- [ ] Którego dostawcy AI używasz (Gemini, Claude, Ollama) i czy różnica w jakości momentów jest widoczna.
- [ ] Czy rolki z **autopilota** nadają się do publikacji po drobnych poprawkach. Co poprawiasz najczęściej?
- [ ] Gdy coś się wysypie: na dole w „Zadania” kliknij **„Log”** przy zadaniu z błędem, skopiuj treść i wyślij.
