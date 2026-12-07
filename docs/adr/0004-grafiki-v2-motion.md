# ADR 0004: Grafiki v2 – silnik motion, szablony, inteligentne rozmieszczenie, reżyser AI, edytor osi czasu

- Status: **zaakceptowana** (2026-12-07); faza 1 zrobiona, szczegóły na końcu
- Data: 2026-12-07

## Kontekst

Grafiki v1 (ADR 0002) działają, ale po teście na prawdziwej rolce („Wyśmiewali 82k na Bitcoinie”, 2026-12-07) użytkownik ocenił je jako „ogólnie git, ale nie idealne”. Chce dużo więcej opcji edycji efektów, a grafiki mają lądować w dobrych miejscach i wyglądać „mega profesjonalnie”.

Diagnoza na kadrach z tej rolki:

1. **Każda grafika stoi w tym samym punkcie** (x 0,78, y 0,22 – domyślne z formatu). Przy „spadki” zasłania pół twarzy. Hub nie wie, gdzie jest twarz, napisy ani interfejs TikToka/Reels.
2. **To emoji-cliparty** (wykres Noto, worek pieniędzy), a nie zaprojektowane elementy. Wyglądają amatorsko obok profesjonalnych napisów.
3. **Grafika trafia na dosłowne słowo, a nie na sens.** „dolarów” daje worek pieniędzy, a „Bitcoinie” logo BTC, chociaż wykres BTC i tak jest na ekranie. Liczba „82k”, czyli najmocniejszy element tej rolki, nie dostała nic.
4. **Ruch jest ubogi**: pojawienie, wyskok, wjazd. Brak sprężystości, rozmycia ruchu, akcentów i dźwięków (whoosh, pop), brak zbliżeń kamery na puentę.
5. **Mało kontroli**: pozycja, rozmiar i czas na sztywno. Brak osi czasu z przeciąganiem, parametrów stylu, cofania zmian.
6. Animacje istnieją dwa razy (Python do renderu, TS do podglądu), więc każdy nowy efekt to podwójna praca i ryzyko rozjazdu podglądu z renderem.

## Decyzja (proponowana)

### 1. Jeden silnik motion: podgląd i render z tego samego kodu

- Grafiki opisuje **scena** (JSON): warstwy (tekst, kształt, obraz, logo coina, wykres, Lottie), ich właściwości i animacje (klatki kluczowe z krzywymi i sprężynami, presety).
- **Silnik w TypeScript (Canvas 2D, później WebGL)** rysuje scenę na zadany czas `t`. Ten sam kod działa:
  - w podglądzie w Hubie (na żywo, 60 kl./s);
  - w renderze: nowa wtyczka `sf.motion` uruchamia **Edge zainstalowany w Windows** w trybie headless (Playwright, kanał `msedge`, bez pobierania przeglądarki), pobiera klatki RGBA i oddaje je do FFmpeg jako **ProRes 4444 z alfą**. To ten sam format klipu, który dziś trafia do Resolve i trybu ekspresowego.
- Znika podwójna matematyka animacji (`anim.py` + `anim.ts`). Nowy efekt piszemy raz.
- Obsługa **Lottie** (lottie-web): profesjonalne animowane ikony i akcenty od projektantów. Każdą paczkę sprawdzamy pod kątem licencji przed dodaniem.
- Odrzucone:
  - **Remotion**: świetny, ale wymaga Node i własnego Chromium w paczce, a licencja zależy od wielkości firmy;
  - **rysowanie w Pythonie (Pillow/Skia)**: dalej dwie implementacje;
  - **szablony Fusion w Resolve**: nie działają w trybie ekspresowym, a ich API jest niepewne.

### 2. Szablony zamiast pojedynczych obrazków

Biblioteka zaprojektowanych, sparametryzowanych szablonów. Treść (tekst, liczba, coin) i styl klienta wypełniają się same. Pierwszy zestaw (wybrany pod rolki crypto):

| Szablon | Do czego | Przykład |
|---|---|---|
| Karta ceny | coin, cena, zmiana % (zielona/czerwona), licznik „odlicza” do wartości | BTC 82 000 $ ▲ 3,4% |
| Duża liczba (kinetic) | liczba z puenty wskakuje na ekran z akcentem | „82k”, „+40%”, „3x” |
| Strzałka / ramka na wykresie | wskazuje miejsce na panelu wykresu | „TU wsparcie”, kółko wokół świecy |
| Linia poziomu | pozioma linia z etykietą na wykresie | „opór 85k” |
| Plakietka coina | logo w szklanej karcie z poświatą zamiast gołego logo | ETH, SOL |
| Hook na start | tytuł na pierwsze 1–2 s rolki | „Nikt wam tego nie powie” |
| Akcent słowa | „pieczątka” lub podświetlenie ważnego słowa obok napisów | „UWAGA”, „SPADKI” |
| Pasek / lower third | imię prowadzącego, temat, CTA | „Obserwuj po więcej” |
| Reakcja / emoji (oszczędnie) | animowane emoji Lottie, najwyżej 1–2 na rolkę | 🔥 🚀 😱 |
| Pasek postępu | cienki pasek u góry, utrzymuje widza | – |

Każdy szablon ma warianty animacji wejścia i wyjścia (wyskok ze sprężyną, wjazd z rozmyciem ruchu, maska, „maszyna do pisania”, licznik) i opcjonalny dźwięk akcentu.

### 3. Pakiet marki klienta (brand kit)

Rozszerzenie formatu klienta o:
- kolory (główny, akcent, wzrost, spadek);
- czcionki;
- styl kart (szkło / pełny kolor / neon / minimal), zaokrąglenia, cień i poświatę;
- logo, zestaw dźwięków;
- domyślne szablony i ich gęstość.

Wszystkie rolki klienta wyglądają spójnie, a zmiana stylu w jednym miejscu zmienia wszystko.

### 4. Inteligentne rozmieszczenie

- **Mapa ekranu dla każdej rolki**:
  - prostokąty paneli z układu (twarz / wykres);
  - **śledzenie twarzy** w czasie (lekki detektor na CPU, np. MediaPipe lub OpenCV YuNet; kilka klatek na sekundę wystarczy);
  - strefa napisów;
  - **strefy zasłaniane przez interfejs** TikToka, Reels i Shorts (prawa kolumna przycisków, dół z opisem).
- **Sloty zależne od typu grafiki**:
  - karta ceny na styku paneli albo nad wykresem;
  - strzałka i linia poziomu tylko na panelu wykresu;
  - akcent słowa przy napisach;
  - plakietka coina obok głowy, nigdy na twarzy.
- **Solver kolizji** wybiera dla każdej grafiki najlepszy wolny slot w jej czasie: bez nakładania na twarz, napisy, interfejs platformy i inne grafiki. Jeśli miejsca brak, zmniejsza grafikę albo ją pomija.
- Brat może zawsze przeciągnąć grafikę ręcznie. Ręczne zmiany są „przypięte” i solver ich nie rusza.

### 5. Reżyser AI: plan grafik z sensu, nie ze słów

- LLM (domyślnie darmowy Gemini, Claude opcjonalnie) czyta transkrypt rolki ze znacznikami słów, opis układu, katalog szablonów i pakiet marki. Zwraca **plan grafik** w schemacie JSON:
  - szablon;
  - treść;
  - słowo, na którym grafika ma wejść, i długość;
  - typ slotu;
  - ewentualny efekt kamery i dźwięk.

  Plan jest walidowany jak każdy wynik LLM.
- **Reguły rytmu** w kodzie:
  - hook w pierwszych 2 s;
  - jedna grafika na 4–6 s;
  - nic w ostatniej sekundzie przed cięciem;
  - czas na przeczytanie tekstu;
  - najwyżej N emoji.
- **Prawdziwe dane**: karta ceny bierze cenę z CoinGecko z dnia nagrania, a nie z dziś. Liczba wypowiedziana w nagraniu ma pierwszeństwo, bo rolka cytuje prowadzącego.
- Propozycje są fioletowe, dopóki brat ich nie zatwierdzi. Autopilot zatwierdza je sam, jak teraz.
- Bez AI zostaje obecny tryb deterministyczny, ulepszony o liczby, ceny i solver miejsca.

### 6. Efekty „montażowe”

- **Zbliżenia kamery** (punch-in 105–115%) na puentach i mocnych słowach, płynny dojazd do wykresu.
- Krótki flash lub wstrząs przy akcentach, przejście między panelami.
- **Dźwięki akcentów** (whoosh, pop, tick licznika) z darmowej biblioteki z licencją komercyjną, na osobnej ścieżce audio w Resolve.
- W trybie ekspresowym wszystko renderuje się automatycznie. W Resolve zbliżenia idą jako transformacja klipu, o ile API Resolve 21 przyjmie klatki kluczowe (do sprawdzenia w tabeli możliwości). W przeciwnym razie jako wypalony klip.

### 7. Edytor: oś czasu i inspektor

- **Oś czasu ze ścieżkami**: napisy, grafiki, efekty kamery, dźwięki.
  - Przeciąganie, przycinanie krawędzi i przyciąganie do słów i do innych grafik.
  - Powiększanie osi.
  - Odtwarzanie z dźwiękiem.
- **Inspektor** zaznaczonej grafiki:
  - treść;
  - szablon (zamiana jednym kliknięciem z zachowaniem czasu);
  - kolory z pakietu marki albo własne;
  - rozmiar, pozycja (slot albo dowolna);
  - animacje wejścia i wyjścia z podglądem, krzywa, czas trwania;
  - cień i poświata, dźwięk.
- **Biblioteka szablonów** z animowanymi miniaturami. Przeciągasz szablon na oś czasu w miejscu słowa.
- **Cofnij/ponów** (Ctrl+Z/Ctrl+Y), kopiuj i wklej, „zastosuj do wszystkich podobnych”, skróty dla wszystkich akcji i paleta Ctrl+K.
- „Zapisz jako styl klienta”: zmiany trafiają do pakietu marki.

### 8. Resolve

- Każda grafika dalej trafia jako osobny klip ProRes 4444 na ścieżce grafik, a dźwięki na osobną ścieżkę.
- W Resolve dalej można przesunąć albo usunąć każdy element osobno.
- Kod StudioFlow w metadanych klipu pozwala powiązać zmiany z planem grafik.

## Plan wdrożenia (fazy, każda daje widoczny efekt)

1. **Silnik i szablony**:
   - silnik motion, render przez Edge, 10 szablonów z tabeli, pakiet marki;
   - obecne propozycje używają nowych szablonów (np. liczba dostaje „dużą liczbę”, coin dostaje plakietkę);
   - koniec podwójnej matematyki animacji.
2. **Rozmieszczenie**: śledzenie twarzy, strefy platform i napisów, sloty, solver kolizji.
3. **Reżyser AI**: plan grafik z LLM, reguły rytmu, ceny z CoinGecko z dnia nagrania, zbliżenia i dźwięki.
4. **Edytor**: oś czasu ze ścieżkami, inspektor, biblioteka szablonów, cofnij/ponów.
5. **Szlif z bratem**: style jego trzech klientów odwzorowane w pakietach marki na podstawie przykładowych rolek.

**DoD**:
- rolka z autopilota bez ręcznych poprawek ma grafiki, które nie zasłaniają twarzy, napisów ani interfejsu platformy, pasują do treści i wyglądają spójnie ze stylem klienta;
- każdą grafikę da się w edytorze zmienić (treść, szablon, czas, miejsce, animację) w kilka sekund;
- podgląd w Hubie i render są identyczne co do klatki.

## Faza 1 – co powstało (2026-12-07)

- **Silnik** `apps/desktop/src/motion/`:
  - `presets.ts`: wejścia, wyjścia i ruch w trakcie. Sprężyny w postaci zamkniętej, więc klatki są deterministyczne;
  - `templates/*`: szablony;
  - `engine.ts`: warstwa szablonu → transformacja, rozmycie ruchu, odsłonięcie, granice klipu.
- Szablon to **kod rysujący + schemat parametrów** (`ParamSpec`), a nie ogólna scena JSON. Z tego schematu powstaje inspektor w edytorze. Ogólną scenę z klatkami kluczowymi dodamy, gdy edytor osi czasu (faza 4) będzie jej potrzebował.
- **11 szablonów**: karta ceny, duża liczba, wykres na żywo (z danych CoinGecko zapisanych w bibliotece: `data`), plakietka coina, strzałka z podpisem, linia poziomu, tytuł na start, akcent słowa, pasek z podpisem, pasek postępu, obraz z biblioteki (w tym wykresy v1).
- **Czcionki** dołączone do Huba (Montserrat, Inter, Bebas Neue; licencja OFL), identyczne w podglądzie i renderze.
- **Render**: wtyczka `sf.motion` (`motion.render@1`):
  - Playwright w jej venvie uruchamia Edge (`channel="msedge"`) bez okna;
  - strona `motion.html` jest częścią buildu UI, a jej plik wchodzi do klucza cache;
  - przeglądarka oddaje tylko obszar, który grafika może zająć, jako PNG; powtórzone klatki są pomijane;
  - FFmpeg dopełnia klatkę do pełnego rozmiaru i koduje `prores_aw` 4444 z alfą (9× szybciej niż `prores_ks`; ten sam format).
  - Pomiar: 10 szablonów (655 klatek) w 21 s; grafiki rolki 52 s w 15 s.
- **Plan grafik bez AI** (`graphics.suggest@2`, `plugins/graphics/director.py`):
  - liczby z wypowiedzi („82 tysiące dolarów”, „+40%”, „3 razy”);
  - coin z ceną → karta ceny, pierwsza wzmianka coina → plakietka, ostrzeżenia i ruchy → akcent słowa;
  - rytm: min. 3 s odstępu, ok. 1 grafika na 5 s, nic w ostatniej sekundzie;
  - miejsca zależne od układu: karty obok głowy w panelu twarzy, liczby i akcenty nad panelem wykresu, z dala od pasa napisów i przycisków platform.
- **Pakiet marki** (`ReelSpec.brand`) w formacie klienta; edycja w panelu „Styl grafik”.
- Usunięte: `plugins/graphics/anim.py`, `items.py`, `graphics.render_items@1`, `apps/desktop/src/lib/anim.ts`, emoji-ikony tematów w propozycjach.
- Napisy dla Resolve (`captions.overlay@1`) też kodowane `prores_aw`.

## Konsekwencje

- Nowa zależność: Playwright w venvie wtyczki `sf.motion` (rdzeń bez zmian) i zainstalowany Microsoft Edge (jest w Windows 10/11).
- Render grafik może być wolniejszy niż dziś: szacunkowo 2–5 s na grafikę 3 s, do zmierzenia w fazie 1. Wynik idzie do cache jak teraz.
- Schemat grafik w rolce dostaje nową wersję (`GraphicItem@2`: szablon + parametry + slot). Rolki v1 migrujemy automatycznie: obraz z biblioteki staje się szablonem „obraz”.
- To rozszerza Etap 3 (fabryka rolek) zgodnie z priorytetem z ankiety. Etap 4 (uczenie gustu, masowa kolejka) czeka.
