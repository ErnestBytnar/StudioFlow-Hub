# ADR 0007: Asystent montażu, wyzwalacze z treści i efekty „wow”

- Status: **przyjęta, w realizacji** (2026-12-08). Kolejność wdrożenia w [`docs/plan-ulepszen.md`](../plan-ulepszen.md) §7. Zrobione: sesje E1 (kamera, błysk), E2 (przepisy, różnorodność, puste miejsca), E3 (`ReelOps@1`, zestawy zmian, asystent z parserem „Bez AI” i zapytaniem do AI, „Dopracuj z AI”) E7 (licznik, piktogramy, pasek PILNE, dekoracje słów), E5 (data nagrania, `sf.market`, szablon `chart_ta` z MACD/RSI) E6 (propozycje AT z wypowiedzi z samoczynnym pobieraniem świec, Fear & Greed) i E9 (przejścia na cięciach, glitch i wstrząs: wypalone w MP4, markery w Resolve) i E10 (klipy wideo w bibliotece i w silniku: `video_card`, `broll` z przejściem do karty) i E11 (przebitki z Pexels i Pixabay, `split`) i E12 (wycinanie tła ze zdjęć, naklejki, propozycje przebitek z wypowiedzi); E4 (dźwięki) czeka na odpowiedź brata; szczegóły w §13.
- Data: 2026-12-08
- Powiązane: [ADR 0002](0002-grafiki-v1.md) (biblioteka), [ADR 0003](0003-clip-radar-autopilot-llm.md) (LLM, koszty), [ADR 0004](0004-grafiki-v2-motion.md) (silnik motion), [ADR 0005](0005-napisy-kinetyczne.md) (napisy), [ADR 0006](0006-surowka-do-rolki.md) (cięcia, timemap)
- Zastępuje zapowiadany osobny ADR o przebitkach (plan, Q5): źródła, licencje i wycinanie tła opisuje tu §9 i §11.

Oznaczenia jak w planie: **[Z]** zmierzone albo odczytane z kodu, **[S]** szacowane.

## Kontekst

Cel użytkownika (2026-12-08): rolki składane automatycznie mają być **ciekawsze, bardziej różnorodne i bogatsze wizualnie**. Zaawansowany efekt ma się dać wyklikać jednym ruchem albo wpisać zwykłym zdaniem. Liczy się jakość i efekt „wow”, a nie oszczędność minut.

### Co robią rolki klientów (klatki co 0,8 s z plików referencyjnych) [Z]

| Klient | Co daje „wow” |
|---|---|
| MaxData | Zmiana obrazu mniej więcej co sekundę, prawie bez prowadzącego. Wycinanka postaci na mapie kraju wypełnionej flagą. Obiekt 3D (klepsydra) wjeżdża z boku. Piktogramy ludzi dokładane po kolei w rosnącą siatkę. Karta wideo z zaokrągleniami. Stock pełnoekranowy (kontenerowiec), który **kurczy się do karty z turkusową neonową ramką**. Obiekty 3D (beczki, monety) na mapie z flagą. Napisy: biała fraza i turkusowa szeryfowa kursywa albo turkusowe wersaliki. |
| Marek | Tier lista, do której **wlatują obiekty** (emoji domu, zdjęcie auta, klucze, logo marki, litera „S”). Okładka książki **za głową prowadzącego** (postać przed grafiką) z tytułem szeryfem i czerwoną kursywą. Zmiana kadru: postać nisko, czarna przestrzeń u góry na napisy kinetyczne. Logo TradingView w kółku przy dłoni. Stock (zestresowana osoba). |
| Klein | Stały kadr, zero cięć. Ranking 1–10 w kółkach po lewej. Nazwa coina dużą kursywą ze znakiem zapytania. Logo coina **pojawia się duże na środku i leci na swoją pozycję**. Nagłówek szeryfem. Spokój, ale ciągły ruch elementów. |

Wnioski:
1. Rytm daje **ruch obiektów do celu, głębia (postać przed grafiką), karty i przebitki**, a nie liczba cięć (potwierdza plan §2).
2. Każdy klient ma inny temperament: MaxData gęsto, Marek kinetycznie, Klein spokojnie. Różnorodność musi mieścić się w regułach klienta.

### Co Hub ma dziś [Z]

- **Silnik motion** (`apps/desktop/src/motion/`): 13 szablonów (`engine.ts`), 11 wejść, 9 wyjść, 4 ruchy w trakcie (`presets.ts`), rozmycie ruchu. Grafika stoi w jednym miejscu: `MotionItem` ma stałe `x/y/w`, bez ścieżki ruchu.
- **Napisy**: 4 wyglądy, słowa kluczowe i style klientów (`looks.ts`). Słowa nie mają dekoracji (podkreślenie, kółko, emoji).
- **Plan grafik bez AI** (`plugins/graphics/director.py`): liczby, ceny, coiny i akcenty, ok. 1 grafika na 5 s, stałe animacje dla każdego szablonu. **Dwie rolki z podobną treścią wyglądają tak samo.**
- **Kamera**: tylko stały punch-in co drugiej części po cięciu (`cut_zoom`). Brak zbliżeń na akcentach i na tym, co dzieje się na ekranie.
- **Dźwięku efektów, przejść i przebitek nie ma.**
- Paleta Ctrl+K (`CommandPalette.tsx`) ma stałą listę poleceń. Wolnego tekstu nie rozumie.
- Data „z dnia nagrania” jest w rzeczywistości dzisiejsza: `as_of = date.today()` (`services/reels.py:542`).
- LLM jest gotowy jako `llm.structured@1` (Gemini domyślnie, Claude, Ollama), z kosztorysem i budżetem (`services/ai.py`).

## Decyzja

### 1. Jeden język zmian: `ReelOps@1`

Asystent, wyzwalacze z transkryptu, przepisy efektów, różnorodność i reżyser AI **nie dotykają rolki bezpośrednio**. Każde z nich oddaje listę operacji w jednym, wersjonowanym schemacie. Rdzeń je waliduje i stosuje jako **propozycje** (fiolet, `approved: false`), zgrupowane w **zestaw zmian** z nazwą („Asystent: dodaj linię wsparcia…”, „Przepis: Hype”).

- Schemat (Pydantic) mieszka w SDK (`studioflow_sdk.reel_ops`), tak jak `reel_otio`: wspólny dla rdzenia i wtyczek, wersjonowany (niezmiennik 8).
- Operacje:

| Operacja | Co robi |
|---|---|
| `add_graphic` | szablon, parametry, kotwica czasu, długość, miejsce (`auto`, nazwa slotu albo x/y/w), animacje |
| `edit_graphic` / `remove_graphic` | cel: id, `last` albo „n-ta grafika szablonu X” |
| `camera` | `punch` / `push` / `shake` / `pan`, kotwica, długość, zoom 1,0–2,5, cel (`face`, `chart`, `activity`, punkt) |
| `fx` | `flash`, `glitch`, przejście na cięciu (`whip`, `zoom`, `flash`, `glitch`) |
| `sfx` | dźwięk z zestawu, kotwica, głośność |
| `caption` | zakres słów: `emph`, dekoracja (`underline`, `circle`, `marker`, `emoji`) |
| `style` | zmiana stylu napisów lub pakietu marki (np. inny wygląd klienta) |
| `cut` | wycięcie zakresu słów (A7 z planu, te same `media.cuts`) |
| `recipe` | zastosuj przepis efektów do całości lub zakresu |

- **Kotwice czasu zamiast milisekund**: `{word: id}`, `{phrase: "MACD", occurrence: 1}`, `{ms}` (tylko gdy użytkownik podał czas), `{start}`, `{end}`. LLM dostaje słowa z numerami, jak radar dostaje zdania (ADR 0003, pkt 3). Dzięki temu nie zmyśli czasu, a grafika trafia w słowo.
- Zestaw zmian ma: zatwierdź (`A`), odrzuć (`X`), cofnij (`Ctrl+Z`). To pierwszy kawałek cofania (A6 z planu) za darmo.
- Autopilot stosuje zestawy wg dzisiejszej zasady: zatwierdza sam, jeśli format tak mówi. **Wynik asystenta jest zawsze propozycją**, także w trybie „Bez AI”.

### 2. Nowe warstwy rolki: kamera, efekty, dźwięki, ruch grafik

- `ReelOut.camera: list[CameraMove]`: `start_ms`, `end_ms`, warstwa (`main` lub rola panelu), `kind`, szczyt zoomu, cel (punkt w kadrze warstwy albo `face`/`chart`/`activity`), wejście i wyjście w ms, `approved`.
- `ReelOut.fx: list[FxItem]`: `flash`, `glitch`, `shake` i przejścia na szwie cięcia (indeks szwu, rodzaj, długość).
- `ReelOut.sfx: list[SfxItem]`: dźwięk, `at_ms`, głośność w dB, powiązanie z grafiką lub efektem (przesuwa się razem z nią).
- `MotionItem.keys` (opcjonalne): klatki kluczowe `x/y/w/rot/opacity` z krzywą. ADR 0004 odłożył je „do edytora osi”, a rolki klientów pokazują, że to podstawa „wow”: logo leci na pozycję, karta kurczy się z pełnego ekranu, obiekt wlatuje do tier listy.
- **Czas**: wszystko w czasie rolki, w całkowitych ms przyciąganych do klatek. Po zmianie cięć elementy przelicza wyłącznie `services/timemap.py` (nowe `remap_moves`, ta sama zasada co `remap_graphics`). Szwy przejść liczy `timemap.seam` (jest od R3).

### 3. Wzorzec „nakładka efektu” (MP4 i Resolve z jednego dokumentu)

Efekty zmieniające obraz kamery (płynny zoom, wstrząs, przejście) mają dwie realizacje z **tego samego dokumentu OTIO**:

- **Tryb ekspresowy**: wchodzą do grafu FFmpeg warstwy.
  - Płynny zoom: `scale=…:eval=frame` z wyrażeniem zależnym od `t` plus `crop` z przesunięciem `x(t)`, `y(t)`. Składnię sprawdziłem na FFmpeg 8.1 z tego PC [Z: przebieg bez błędu]; brak drgań przy wolnym ruchu jest [S] (spike, pkt „Pomiary”).
  - Wstrząs: deterministyczne `x(t)`, `y(t)` w `crop`.
  - Glitch: `rgbashift` na kilku klatkach.
- **Resolve** (API nie ma klatek kluczowych, ARCHITEKTURA §4.6) ma dwie opcje do wyboru w formacie:
  - **„Skok”** (domyślnie dla Kleina i Marka): klip dzielony na granicach ruchu, środkowa część ze stałym `ZoomX/Y`, `Pan/Tilt` przez `SetProperty`. Ta metoda jest już potwierdzona przez punch-in [Z]. W pełni edytowalne, bez wygładzenia.
  - **„Płynnie (nakładka)”**: krótki klip z wypalonym ruchem (ProRes, kolor jak w źródle, więc most nakłada ten sam LUT) na ścieżce **nad** warstwą, tylko na czas ruchu. Pod spodem zostaje nietknięty oryginał. Brat wyłącza albo usuwa nakładkę jednym kliknięciem. Marker opisuje, co to jest (R3).
- Przejścia są **bez zakładki**: efekt na kilku klatkach końca jednej części i początku następnej (rozmycie kierunkowe i przesunięcie, błysk, zoom, glitch). Długość rolki, cięcia i czasy napisów się nie zmieniają. Odrzucony `xfade` z zakładką, bo przesuwa czas rolki i wymaga zapasów z wyciętych pauz.
- W OTIO ruch kamery to metadane `sf.camera` warstwy, efekty to klipy roli `fx` na własnej ścieżce, dźwięki to ścieżka audio `sfx`. Oba kompilatory czytają je przez `read_plan`.

### 4. Asystent montażu (pole tekstowe i Ctrl+K)

**Dla brata**:
- Pod podglądem pole „Powiedz, co zmienić…” (skrót `/`). Ctrl+K: wpisany tekst, który nie pasuje do polecenia, daje pozycję „Asystent: …”.
- Przy wpisywaniu pod polem widać, kto to zrobi i za ile:
  - „Bez AI · Linia poziomu 64 000 $ · 0:12–0:16 · panel wykresu”;
  - albo „AI · Gemini · 0 zł”;
  - albo „AI · Claude · ≈0,3 zł”.
- Enter uruchamia. Na osi i w podglądzie pojawiają się fioletowe elementy, odtwarzanie skacze do pierwszej zmiany. `A` zatwierdza zestaw, `X` odrzuca.
- Historia poleceń (strzałka w górę) i **„Zapisz jako przepis”**: często używane polecenie staje się przyciskiem.

Przykłady: „dodaj linię wsparcia na 64k od 0:12”, „pokaż MACD BTC, gdy o nim mówi”, „zoom na wykres przez 3 s”, „podkreśl ATH”, „niech logo przeleci do rogu”, „zrób z tego Hype”, „usuń drugą plakietkę”, „wytnij »no więc«”.

**Technicznie**:
1. **„Bez AI” w UI (TypeScript), natychmiast, bez joba.**
   - Gramatyka polskich poleceń: czasowniki (dodaj, pokaż, usuń, przesuń, wydłuż, skróć, przybliż, podkreśl, wytnij) i wyrażenia czasu („od 0:12”, „0:12–0:15”, „przez 3 s”, „na końcu”, „gdy mówi o X”, czyli dopasowanie słowa w transkrypcie).
   - Nazwy szablonów i synonimy pochodzą z katalogu (pkt 3 niżej), coiny ze słownika biblioteki, liczby typu „64k” i „1,2 mln”.
   - Parser oddaje `ReelOps` albo „nie rozumiem” z podpowiedziami.
   - To nie logika AI ani mediów, a UI ma już silnik motion. Rdzeń zostaje czysty (niezmiennik 1). Interakcja < 100 ms (ARCHITEKTURA §5.4).
2. **AI przez job `reel-assist`**:
   - Krok `assist.context@1` (nowa wtyczka `sf.assist`) składa prompt z szablonu `prompts/reel-assist@1.md`. Najpierw stały kontekst pod prompt caching: katalog szablonów i efektów, profil klienta, słowa rolki z numerami, obecne grafiki. Na końcu polecenie.
   - Potem `llm.structured@1` ze schematem `ReelOps@1` (walidowany zawsze) i `assist.resolve@1`: rozwiązanie kotwic, sprawdzenie parametrów z katalogiem, dociągnięcie danych (np. świece przez `market.ohlc@1`).
   - Krok LLM jest `optional`. Bez klucza wraca czytelny błąd i parser „Bez AI”.
3. **Katalog szablonów z jednego źródła**: build UI zapisuje `dist/motion-catalog.json` z `ParamSpec` każdego szablonu, opisami z `i18n/pl.ts`, animacjami, efektami i dźwiękami. Tego samego katalogu używają inspektor, parser i prompt. Nowy szablon jest od razu znany asystentowi.
4. **Koszt**: kosztorys z `services/ai.py` przed wysłaniem, widoczny w polu przy wpisywaniu. Enter na kosztorysie jest potwierdzeniem `confirm_cost`, a budżet miesięczny blokuje twardo jak dziś. Darmowy Gemini jest domyślny.

### 5. Wyzwalacze z transkryptu: analiza techniczna z prawdziwych danych

**Dla brata**: „Zaproponuj” (albo przepis „Analiza techniczna”) sam dokłada:
- świece coina z **dnia i godziny nagrania**;
- linie poziomów z wypowiedzianych cen;
- MACD lub RSI pod wykresem, gdy padają te słowa;
- koronę ATH i wolumen;
- „Fear & Greed”;
- ikony wsparcia i oporu.

W notatce propozycji widać źródło: „dane Binance, 2026-12-06 19:00”.

**Technicznie**:
- **Data i godzina nagrania** zamiast dzisiejszej:
  - YouTube: `release_timestamp`/`timestamp` z yt-dlp; dla streamu początek + przesunięcie momentu, więc wykres kończy się **na minucie, o której prowadzący mówi**;
  - plik z aparatu: `creation_time` z metadanych;
  - na końcu dzisiejsza data, z ostrzeżeniem.
- **Nowa wtyczka `sf.market`** z możliwością `market.ohlc@1` (świece, wolumen) i `market.sentiment@1` (Fear & Greed). Wybór dostawcy przez Router (niezmiennik 2):
  - Binance (publiczne klines bez klucza, interwały od 1 min);
  - CoinGecko jako zapas dla mniejszych coinów (OHLC rzadsze);
  - alternative.me dla Fear & Greed.

  Dane historyczne są niezmienne, więc klucz cache to coin, interwał i zakres (niezmiennik 5).
- **Nowy szablon `chart_ta`** (TS):
  - świece rysowane świeca po świecy;
  - poziomy jako linie **w cenie** (linia 64k trafia w 64k na osi), etykiety;
  - opcjonalny panel MACD/RSI, korona ATH, strefa wsparcia;
  - wskaźniki liczone w `motion/ta.ts` z danych OHLC (EMA, MACD 12/26/9, RSI 14) ze wspólnymi wektorami testowymi, tak jak kolor S-Log3.
- **Reguły w `graphics.suggest@3`** (reżyser bez AI):
  - słownik AT po polsku i angielsku z odmianą: wsparcie, opór, MACD, RSI, „eresaj”, ATH, „szczyt wszech czasów”, średnia 200, fibo, dywergencja, wolumen, likwidacje, dominacja, funding;
  - kontekst coina: ostatnio wymieniony albo domyślny coin klienta;
  - cena w pobliżu słowa „wsparcie”/„opór” staje się poziomem.
- **Likwidacje**: darmowych danych historycznych nie ma (Coinglass jest płatny, poza budżetem). Dlatego tylko liczba z wypowiedzi (karta lub licznik) i ikona. Dominacja BTC: tylko gdy nagranie jest z dziś (darmowe API ma bieżącą wartość).

### 6. Zoom tam, gdzie coś się dzieje

**Dla brata**: w rolce ze streamu z wykresem kamera sama najeżdża na miejsce, gdzie prowadzący prowadzi kursor, rysuje linię albo mówi „zobaczcie tu”, i płynnie wraca. Na osi to fioletowe bloki na ścieżce „Kamera”. Przeciągasz je albo zmieniasz cel kliknięciem w podglądzie.

**Technicznie**:
- **Nowa wtyczka `sf.vision`** (CPU, numpy, FFmpeg) z możliwością `media.activity@1`:
  - dekoduje tylko obszar panelu wykresu, 5 kl./s, w odcieniach szarości, ok. 480 px;
  - wykrywa trzy zdarzenia:
    - **kursor**: mały obszar zmiany poruszający się płynnie;
    - **rysowanie**: zmiana, która zostaje dłużej niż 2 s;
    - **zmiana sceny**: duża zmiana; na niej nie zbliżamy.
  - Wynik: zdarzenia `{t, box, kind, score}` jako artefakt w cache.
- **Słowa wskazujące** z transkryptu („zobaczcie”, „spójrzcie”, „tutaj”, „ten poziom”, „ta świeca”) wzmacniają zdarzenie w pobliżu albo same dają zbliżenie na środek wykresu.
- Reżyser zamienia zdarzenia w `camera`:
  - wejście 350–500 ms, trzymanie 1,2–4 s, min. 3 s przerwy;
  - zoom do 2,0, ale **nie dalej, niż pozwala rozdzielczość źródła** (wycinek ≥ 70% pikseli slotu);
  - proporcje celu dopasowane do slotu.
- Twarz: detektor YuNet (OpenCV, CPU) daje cel `face` dla punch-inów. Te same dane przydadzą się do Q6 (grafiki omijające twarz).
- Koszt CPU [S]: rolka 60 s ze źródła 4K 4:2:2 to ok. 20 s dekodowania (3,4× czasu rzeczywistego [Z]). Materiał ze streamu (NVDEC/QSV) jest szybszy.

### 7. Różnorodność z charakterem klienta

**Dla brata**:
- W formacie suwak **„Spójny ↔ Odważny”** (temperatura 0–1, domyślnie 0,3).
- W rolce przycisk **„Przelosuj” (`R`)**: nowe warianty propozycji (animacje, strony kart, akcenty, przejścia, dźwięki) przy tej samej treści i tych samych czasach.

**Technicznie**:
- Każdy przepis i wygląd klienta definiuje **paletę wariantów z wagami**:
  - wejścia i wyjścia;
  - warianty hooka, przejścia;
  - dekoracje słów;
  - zestaw dźwięków;
  - kolory akcentu w pakiecie marki;
  - gęstość.
- Losowanie jest **deterministyczne** (ziarno = id rolki + numer przelosowania), więc ta sama rolka daje te same klatki w podglądzie i renderze. Temperatura spłaszcza wagi: 0 to zawsze styl domowy klienta, 1 to szerokie losowanie.
- **Pamięć ostatnich 10 rolek klienta**: odcisk wariantów (hook, wejście napisów, rodzina przejść, zestaw dźwięków). Rdzeń go tylko zapisuje i przekazuje, a reżyser karze powtórki.
- Wewnątrz rolki: nie dwa razy to samo wejście pod rząd, karty na przemian z lewej i z prawej, lekkie zmiany obrotu.
- **Reguły klienta** (rozszerzenie `looks.ts` i formatu):
  - dozwolone i zakazane szablony, efekty i dźwięki;
  - limity, np. emoji najwyżej 1;
  - przykłady: Klein bez wstrząsów i glitchy; MaxData gęstość 1 element na 1,5–2 s; Marek punch-iny na frazach kluczowych.

### 8. Nowe efekty i szablony

| Efekt | Gdzie | Uwagi |
|---|---|---|
| Licznik (bębenek cyfr) | szablon `counter` | liczba „odlicza” do wartości, z tykaniem |
| Dekoracje słów w napisach | `captions.ts`, `Word.decor` | podkreślenie rysowane, marker, kółko „odręczne”, emoji po słowie |
| Breaking news | szablon `breaking` | pasek „PILNE”, tykający pasek tematów, wejście z glitchem |
| Piktogramy | szablon `pictograms` | siatka ikon dokładanych po kolei („1 na 10 osób”), jak MaxData |
| Mapa z flagą | szablon `map` | kontur kraju z Natural Earth wypełniony flagą, podświetlenie, jak MaxData |
| Ikony AT | biblioteka | wsparcie, opór, ATH, likwidacja, w stylu marki |
| Animowane emoji | szablon `lottie` | lottie-web, najwyżej 1–2 na rolkę |
| Obiekty 3D | biblioteka | pakiet ikon 3D na licencji CC0 (klepsydra, monety, beczki) |
| Lot do celu | `MotionItem.keys` | logo lub obiekt wlatuje i ląduje (Klein, Marek) |
| Błysk, glitch, wstrząs | `fx` | na akcentach i szwach |
| Przejścia na cięciach | `fx` na szwie | whip, zoom, błysk, glitch, bez zakładki (§3) |
| Karta wideo z neonową ramką | szablon `video_card` | także wejście „pełny ekran → karta” (MaxData) |
| Split-screen | szablon `split` | drugi obraz lub wideo w połowie, wejście wycierane |
| Przebitka | szablony `broll`, `cutout` | stock lub biblioteka na pełny ekran, w karcie albo jako wycinanka |
| Tekst za postacią | warstwa `person` | postać wycięta nad grafikami „za głową” (okładka u Marka) |

- **Wideo w silniku motion** (dla kart, split i przebitek):
  - `AssetSource` dostaje `video(id, t)`;
  - w podglądzie to element `<video>` zsynchronizowany z odtwarzaczem;
  - w renderze to sekwencja klatek wyciągnięta FFmpeg-iem do artefaktu (krótkie klipy, kilkadziesiąt–kilkaset klatek).

  Dalej jeden silnik dla wszystkiego, co się rusza (ADR 0004, pkt 1).
- **Wycinanie postaci**: `vision.matte@1` w `sf.vision` (MODNet lub MediaPipe Selfie Segmentation, licencje Apache 2.0) na CPU, tylko na odcinkach z grafiką „za postacią”. GPU tylko przy zamkniętym Resolve (§2.6 ARCHITEKTURA). Wynik to klip ProRes 4444 z alfą na ścieżce nad grafikami „za”. W Resolve można go wyłączyć. Grafika dostaje flagę `behind_person`.
- **Przebitki** (Q5 z planu):
  - `broll.search@1` / `broll.fetch@1` w nowej wtyczce `sf.stock`: Pexels i Pixabay, klucze w `keyring`;
  - wycinanie tła ze zdjęć (BiRefNet-general-lite, MIT, CPU; wybór modelu w §13 E12) do biblioteki z alfą;
  - zapytania do przebitek proponuje LLM (opcjonalnie, darmowy Gemini) albo słownik tematów bez AI.

### 9. Przepisy efektów jednym kliknięciem

**Dla brata**:
- W edytorze panel **„Efekty”** z kartami przepisów z animowaną miniaturą. Klik daje fioletowy zestaw i podgląd. Ctrl+K: „Przepis: Hype”.
- Format może mieć przepis domyślny: autopilot stosuje go sam.

**Technicznie**: przepis to plik danych `effects/<id>.yaml` (wersjonowany w repo). Rdzeń go tylko wczytuje i przekazuje. Zawiera:
- które wyzwalacze włączyć;
- gęstość i paletę wariantów;
- politykę kamery, przejść i dźwięków;
- poprawki stylu napisów;
- stałe elementy (hook, pasek postępu, CTA na końcu).

Wykonuje go reżyser (`graphics.suggest@3`) i oddaje `ReelOps`. Ten sam przepis może dostać dopracowanie przez LLM („Dopracuj z AI”, czyli reżyser AI z ADR 0004, pkt 5).

| Przepis | Co ustawia |
|---|---|
| **Analiza techniczna** | świece z dnia nagrania, poziomy z wypowiedzi, MACD/RSI na słowa, strzałki, zoom na aktywność wykresu, ciche „swish” i tykanie, napisy czyste z liczbami jako kluczowe |
| **Breaking news** | szablon `breaking` na start, hook jako nagłówek, glitch na pierwszym szwie, błysk na liczbach, uderzenie i narastanie w dźwięku, wersaliki, pasek postępu |
| **Hype** | punch-in na co drugiej frazie kluczowej, wstrząs na liczbach, liczniki, 1–2 emoji, „pop” na wejściach, przejścia błyskiem, temperatura 0,7 |
| **Ekspert** (styl Kleina) | bez wstrząsów i glitchy, powolne najazdy 1,00→1,06 na zdaniach, szklane karty, wejścia płynne, dźwięki wyłączone, ranking, gdy wykryty |
| **Explainer** (styl MaxData) | gęstość 1 element na 1,5–2 s, piktogramy, mapy z flagą dla krajów, przebitki w kartach z neonową ramką, turkusowe wersaliki |
| **Ranking / lista** | `ranking`/`tier_list` z lotem logo do pozycji, dźwięk na każdej pozycji, nagłówek szeryfem |

### 10. Dźwięki akcentów syntetyzowane, bez licencji

- **Nowa wtyczka `sf.sfx`** (`sfx.render@1`, numpy) generuje dźwięki z kodu:
  - whoosh: szum filtrowany z przesuwanym pasmem i obwiednią;
  - pop: sinus z opadającą wysokością;
  - tick, uderzenie (niski sinus i szum);
  - narastanie, „swish” rysowania linii.

  Zero ryzyka licencyjnego. Każdy klient może mieć własny „tembr” (parametry zestawu w formacie). Brat może też dodać własną paczkę dźwięków do biblioteki.
- Rozmieszczenie wg reguł w reżyserze:
  - wejście grafiki z danym presetem dostaje dźwięk z pary (pop przy pop, whoosh przy wjeździe, tykanie przy liczniku);
  - min. 1,5 s odstępu, limit zależny od temperatury i przepisu.
- **MP4**: ślad dźwięków miksowany z głosem **przed** normalizacją głośności (ADR 0006, pkt 3.6), domyślnie 18–24 dB pod głosem [S].
- **Resolve**: osobne klipy WAV na ścieżce A2 „SF dźwięki”, każdy do przesunięcia. Zapas: jeden ślad WAV na całą rolkę, jeśli `AppendToTimeline` nie przyjmie indeksu ścieżki audio (do sprawdzenia).

### 11. Źródła zewnętrzne i licencje

Każde źródło sprawdzamy przed włączeniem: zapisujemy licencję w bibliotece (jak ikony w ADR 0002). Wysyłamy tylko zapytania, bez danych użytkownika.

| Źródło | Do czego | Licencja / warunki | Status |
|---|---|---|---|
| Binance (klines, publiczne) | świece, wolumen | dane rynkowe bez klucza; warunki API do przeczytania | [S] |
| CoinGecko | zapas świec, logo (już używane) | darmowy plan, atrybucja | [Z] używane |
| alternative.me | Fear & Greed | darmowe, atrybucja | [S] |
| Natural Earth | kontury krajów | domena publiczna | [S] |
| flag-icons | flagi SVG | MIT | [S] |
| Pakiet ikon 3D (np. 3dicons) | obiekty 3D | CC0 | [S] |
| LottieFiles | animowane emoji i akcenty | Lottie Simple License, sprawdzić każdą animację | [S] |
| Pexels, Pixabay | przebitki wideo i zdjęcia | darmowe do użytku komercyjnego w nowym utworze, bez sprzedaży samych plików; pokazać źródło przy wynikach; Pixabay: cache 24 h, bez hotlinków (§13 E11) | [Z] |
| MODNet / MediaPipe | wycinanie postaci | Apache 2.0 | [S] |
| BiRefNet-general-lite (ONNX z rembg) | wycinanie tła zdjęć | MIT (U²-Net: Apache 2.0, zapas; DIS i bria-rmbg odrzucone, §13 E12) | [Z] |
| YuNet (OpenCV Zoo) | twarz | do sprawdzenia | [S] |
| RVM | (odrzucone) | GPL-3.0, nie pasuje do dystrybucji | – |

Logo marek i wizerunki osób w przebitkach (np. polityków) to odpowiedzialność montażysty i klienta. UI przypomina o tym przy imporcie, jak przy logo coinów.

### 12. Koszt AI

Kosztorys liczy `services/ai.py`: tokeny ≈ znaki/3,2 plus 4000 tokenów zapasu na myślenie Opusa, kurs 4 zł/$ [Z]. Ceny Claude Opus 5.5: 4 $ za 1 mln tokenów wejścia, 20 $ za 1 mln tokenów wyjścia [Z: `PRICES`].

| Funkcja | Wejście / wyjście [S] | Gemini (domyślnie) | Claude Opus 5.5 |
|---|---|---|---|
| Asystent, 1 polecenie | ok. 7 tys. / 0,8 tys. + myślenie | 0 zł | ok. 0,5 zł wg kosztorysu, realnie 0,2–0,4 zł (cache wejścia, krótsze myślenie) [S] |
| Reżyser AI, 1 rolka | ok. 8 tys. / 2 tys. + myślenie | 0 zł | ok. 0,6 zł |
| Zapytania do przebitek, 1 rolka | ok. 3 tys. / 0,5 tys. | 0 zł | ok. 0,4 zł |
| Wyzwalacze, przepisy, różnorodność, kamera, aktywność, dźwięki, wycinanie | lokalnie | 0 zł | 0 zł |

Miesięcznie [S]: przy 108 rolkach (25 tygodniowo) i ok. 150 poleceniach asystenta:
- **Gemini: 0 zł**;
- **Claude na wszystkim: ok. 130–200 zł, czyli ponad budżet 100 zł**.

Dlatego:
- „Bez AI” ma obsłużyć co najmniej połowę poleceń [S];
- Gemini jest domyślny;
- Claude służy do trudnych poleceń z kosztorysem w polu (Sonnet 5.5 o połowę taniej, jako wybór użytkownika w ustawieniach);
- budżet blokuje twardo jak dziś.

## Zgodność z niezmiennikami (CLAUDE.md)

| Niezmiennik | Jak spełniony |
|---|---|
| Rdzeń bez logiki AI i mediów | LLM i prompty: `sf.assist`; dane rynkowe: `sf.market`; obraz: `sf.vision`; dźwięk: `sf.sfx`; przebitki: `sf.stock`; reguły: `graphics.suggest@3`. Rdzeń waliduje i stosuje `ReelOps`, przelicza czasy w `timemap` (dozwolone) i zapisuje odciski wariantów. Parser „Bez AI” jest w UI, nie w rdzeniu. |
| Możliwości zamiast dostawcy | `llm.structured@1`, `market.ohlc@1`, `market.sentiment@1`, `media.activity@1`, `vision.matte@1`, `sfx.render@1`, `broll.search@1`, `broll.fetch@1`, `graphics.suggest@3`; wybór przez Router |
| Rdzeń nie importuje wtyczek | wspólne typy w SDK (`reel_ops`, `reel_otio`) |
| Operacja > 200 ms to job | asystent AI, dane, aktywność, wycinanie, dźwięki, render to joby z postępem i anulowaniem; parser „Bez AI” działa w UI poniżej 100 ms |
| Artefakty niezmienne, cache | dane historyczne, zdarzenia aktywności, maski, dźwięki: klucz = wejścia + wersja wtyczki + parametry |
| Przez pipe tylko ścieżki | sekwencje klatek, maski i WAV-y jako pliki |
| Wersjonowanie | `ReelOps@1`, `GraphicItem` z `keys` (minor), `Word.decor` (minor), `graphics.suggest@3` |
| Resolve tylko przez Bridge | nakładki, dźwięki, LUT na nakładkach, podział klipów: nowe kroki mostu, idempotentne, `sf:<id>` |
| Jeden dokument OTIO dla MP4 i Resolve | kamera, efekty, dźwięki w OTIO; dwa kompilatory |
| Fiolet dla AI | każdy zestaw zmian (asystent, przepis, wyzwalacz, przelosowanie) jest propozycją, dopóki nie zatwierdzony |
| Ctrl+K i klawiatura | „Asystent: …”, „Przepis: …”, `/` (pole asystenta), `R` (przelosuj), `A`/`X` (zestaw), `Ctrl+Z` |
| Kosztorys przed płatnym krokiem | kosztorys w polu asystenta przed Enterem; Enter = `confirm_cost`; budżet twardy |
| Prompty w `prompts/`, schemat zawsze walidowany | `prompts/reel-assist@1.md`, `prompts/reel-director@1.md`; schemat `ReelOps@1` |
| Czas bez floatów | kotwice słów, ms całkowite przyciągnięte do klatek, `timemap` |
| Prawa do materiału | przebitki tylko z licencją; ostrzeżenie o wizerunkach i logo |

## Odrzucone alternatywy

- **LLM zmienia rolkę bezpośrednio (JSON całej rolki)**: trudna walidacja, ryzyko zgubienia pracy, brak cofania. `ReelOps` daje małe, sprawdzalne kroki.
- **Remotion lub After Effects jako silnik efektów**: druga implementacja animacji i licencje (powód z ADR 0004).
- **Makra Fusion dla ruchu kamery w Resolve**: brak sprawdzonego API do parametryzacji (ARCHITEKTURA §4.6). Zostaje jako możliwy trzeci tryb po spike'u.
- **`xfade` z zakładką** dla przejść: zmienia długość rolki i czasy napisów (§3).
- **Gotowe paczki dźwięków jako domyślne**: licencje i powtarzalność. Synteza jest domyślna, paczka brata opcjonalna.
- **Płatne dane o likwidacjach (Coinglass)**: poza budżetem 100 zł.

## Konsekwencje

- Rolka ma więcej warstw (kamera, efekty, dźwięki, ścieżki ruchu). Edytor dostaje ścieżki „Kamera”, „Efekty”, „Dźwięki” (część fazy 4 ADR 0004).
- **Render będzie dłuższy** [S]: napisy już dziś dominują (ok. 110 s na rolkę 52 s [Z: ADR 0005]). Nakładki Resolve i sekwencje klatek wideo dokładają sekundy na element. Wyniki są w cache.
- Pięć nowych wtyczek (`sf.assist`, `sf.market`, `sf.vision`, `sf.sfx`, `sf.stock`), każda z własnym venvem. Rdzeń bez nowych zależności.
- Tryb „płynnie (nakładka)” w Resolve to świadomy kompromis edytowalności: ruch wypalony, ale oryginał pod spodem nietknięty.
- Różnorodność kłóci się z powtarzalnym stylem klienta, więc domyślna temperatura to 0,3, a reguły klienta mają pierwszeństwo.

## Pomiary i spike'i przed wdrożeniem

1. Płynny zoom w FFmpeg: drgania przy wolnym najeździe (źródło 1080p i 4K), czas renderu z dodatkowym `scale` na klatkę.
2. Resolve 21: indeks ścieżki audio w `AppendToTimeline`, `SetLUT` na nakładce, podział klipu i `SetProperty` na częściach (u brata).
3. `media.activity@1` na 3 prawdziwych fragmentach streamów z TradingView: trafność kursora i rysowania.
4. Wycinanie postaci na CPU: klatki na sekundę i jakość włosów na materiale Marka (1080p z 4K).
5. Asystent: zestaw 40 poleceń brata (zbiór testowy), odsetek obsłużonych bez AI i poprawność z Gemini i z Claude.
6. Ślepy test u brata: 3 rolki bez efektów i 3 z przepisem. Czy klienci chcą dźwięków efektów (pytanie z planu, Q7)?

## 13. Stan wdrożenia

**Sesja E1 (2026-12-08): kamera i błysk** [Z]

- Warstwa `camera` w rolce (`CameraMove`: `start_ms`, `end_ms`, `zoom` 1,0–2,5, `ease_in_ms`, `ease_out_ms`, `target` speaker/chart, opcjonalny punkt `focus_x/y`, `approved`, `note`), kolumna `reels.camera` (migracja 0005). Czas rolki. Przy cięciach i zmianie zakresu przelicza go `timemap.remap_graphics` jak grafiki.
- Wspólna krzywa: `camera_frames`/`camera_zoom` w `studioflow_sdk.reel_otio` i `lib/camera.ts` (wspólne wektory testowe). Ruch przyciągnięty do klatek, smoothstep na wejściu i wyjściu, krótki ruch dzieli czas między wejście i wyjście.
- OTIO: warstwa, której dotyczy ruch, jest cięta na granicach ruchu. Klip w środku ma kadr z powiększeniem szczytowym (skok w Resolve, przez zwykły `transform_for`) i metadane `camera` z krzywą. Most nie wymagał zmian. Marker „Kamera: zbliżenie” (Lavender).
- Render ekspresowy: klip z ruchem dostaje własny łańcuch `trim` → `crop` bazowy → `scale` z `eval=frame` (wyrażenie `camera_expr`) → `crop` slotu w punkcie zaczepienia, nałożony na czas klipu. Test porównuje klatki MP4 ze statycznym kadrem z tej samej krzywej (różnica < 6 poziomów szarości, bez ruchu > 12).
- Reżyser (`graphics.suggest@2`, wtyczka 2.2.0) zwraca też `camera`: najazd 107% przez hook (2,4 s), zbliżenia 118% na liczbach, słowach-pieczątkach i momentach grafik; ok. 1 ruch na 7 s, min. 4 s między startami i 1,5 s spokoju, nic w ostatnich 1,5 s. Przełącznik `GraphicDefaults.camera` (domyślnie włączony).
- Szablon motion `flash` (pełny kadr, szybki szczyt i wygaszenie, kolor i siła).
- UI: sekcja „Kamera” (dodaj w miejscu odtwarzania, klawisz `Z`, paleta `Ctrl+K`, powiększenie, cel, zatwierdzanie), podgląd pokazuje płynny ruch jak MP4.

**Odłożone:** `ReelOps@1` przechodzi do sesji E3 (asystent), bo dopiero tam ma pierwszego użytkownika. Wariant Resolve „płynnie (nakładka)” i klatki kluczowe zoomu: po teście brata na realnym Resolve (dla-brata §8). Warstwy `fx` i `sfx`: w sesjach, które je wprowadzają.

**Sesja E2 (2026-12-08): przepisy, różnorodność, puste miejsca** [Z]

- **Przepisy** `effects/<id>.yaml` (format w `effects/README.md`): gęstość i odstęp grafik, dozwolone szablony, linie poziomu, palety wariantów, polityka kamery (najazd na hook, siła i częstość zbliżeń, czasy wjazdu, cel speaker/chart, akcenty), błyski (`flash.at`: numbers/stamps/graphics; klucz `on` YAML czyta jako `true`), stałe elementy (pasek postępu, wezwanie na koniec), `temperature_min`. Rdzeń je wczytuje (`services/effects.py`, `GET /api/effects`) i przekazuje jako dane; znaczenie zna tylko reżyser (`style_of` w `plugins/graphics/director.py`). Brak pola = styl domowy, więc bez przepisu wynik jest jak w E1 (stare testy bez zmian).
- **Możliwość została `graphics.suggest@2`** (wtyczka 2.3.0): nowe parametry są opcjonalne (`recipe`, `seed`, `temperature`, `recent`, `ranges`, `max_still_ms`), więc to nie zmiana łamiąca. Wynik ma dodatkowo `fingerprint`.
- **Różnorodność** (`plugins/graphics/variety.py`): wybór z wag z potęgą `1/T − 1` (T = 0: najcięższy wariant, styl domowy; T = 0,5: według wag; T = 1: równo). Ziarno `"<id rolki>:<numer przelosowania>"` (SHA-256), więc ten sam wariant daje te same klatki. Kara ×0,2 za to samo wejście dwa razy z rzędu i ×0,6 za każdą z 10 ostatnich rolek klienta z tym wariantem. Karty na przemian z lewej i z prawej, drgnięcie obrotu i siły zbliżenia ∝ T.
- **Pamięć klienta**: kolumna `reels.variety` (migracja 0006: `reroll`, `recipe`, `fingerprint`). Rdzeń zbiera odciski 10 ostatnich rolek tego samego klienta (po `Format.client`) i przekazuje je reżyserowi.
- **Format**: `GraphicDefaults.recipe`, `temperature` (0,3), `max_still_ms` (3000). Autopilot używa przepisu z formatu.
- **Puste miejsca**: liczone tylko w UI (`lib/dynamics.ts`) z warstw zatwierdzonych (szwy cięć, wejścia i wyjścia grafik, ruchy kamery; ranking, tier lista i wykres liczą się jako ruch). „Wypełnij” wysyła wszystkie luki naraz (`SuggestIn.ranges`, jedno zadanie, bez wyścigu zapisów). Reżyser planuje akcenty w lukach, a `fill_gap` dzieli resztę zbliżeniami na najdłuższych słowach, aż żaden fragment nie przekracza progu. Propozycje poza lukami zostają.
- **UI**: sekcja „Efekty” (karty, „Przelosuj” `R`, suwak, próg), pasek pod filmem, `Ctrl+K` „Przepis: …” i „Przelosuj propozycje”.

**Odłożone z E2:** poprawki stylu napisów w przepisie (zmieniałyby zatwierdzony styl, a nie propozycję: poczekają na zestawy zmian z `ReelOps@1` w E3), reguły klienta z §7 (zakazane szablony, limity) i animowane miniatury kart. Szablony `breaking`, glitch i wstrząs z przepisów Breaking news i Hype dojdą w E7 (F8).

**Sesja E3 (2026-12-08): asystent montażu i zestawy zmian** [Z]

- **`ReelOps@1`** (`core/studioflow_core/schemas.py`): `add_graphic`, `edit_graphic`, `remove_graphic`, `camera` (punch/push), `fx` (błysk), `caption` (wyróżnienie słów), `recipe`. Kotwica: numer słowa napisów, fraza z numerem wystąpienia, czas w ms albo początek/koniec rolki. Cel edycji: id, szablon i numer kolejny (`nth`, −1 = ostatni).
- **Zestawy zmian** (`services/changes.py`, kolumna `reels.changes`, migracja 0007): rdzeń rozwiązuje kotwice, sprawdza parametry z katalogiem szablonów, stosuje operacje jako propozycje (`approved: false`, pole `change` w grafice i ruchu kamery) i zapamiętuje stan sprzed zmiany każdego dotkniętego elementu. Zatwierdzenie (`A`) zatwierdza elementy zestawu, odrzucenie (`X`) przywraca stan sprzed, `Ctrl+Z` odrzuca najnowszy nieodrzucony zestaw (także zatwierdzony). Pamięć: 30 zestawów na rolkę. Operacja, której nie da się wykonać, trafia do `errors` zestawu („3. Nie ma grafiki »ranking«”), reszta się stosuje. Zestaw bez żadnej zmiany to błąd 422.
- **Katalog szablonów** z buildu UI (`apps/desktop/src/motion/catalog.ts` → `dist/motion-catalog.json`, wtyczka Vite przy `closeBundle`): nazwy, miejsca, czasy, parametry z typami i opcjami. Ten sam plik czyta rdzeń (walidacja) i prompt. Test UI pilnuje zgodności z kopią w `core/tests/fixtures`.
- **Parser „Bez AI”** w UI (`lib/assist/parse.ts`): czasowniki (dodaj/pokaż, usuń, przesuń, wydłuż/skróć, podkreśl/wyróżnij, zoom/przybliż/najazd, błysk, „zrób z tego …”), czas („0:12”, „0:05–0:09”, „przez 3 s”, „gdy mówi o …”, „na początku/końcu”, „tutaj”), liczby mówione („64k”, „85 tysięcy”, „1,2 mln”, „+40%”), coiny, kolory, kolejność („drugą plakietkę”). Linia podglądu przed Enterem mówi, co się stanie i kiedy.
- **Zapytanie do AI**: polecenia, których parser nie zna, idą do joba `reel-assist` (`llm.structured@1`, prompt `prompts/reel-assist@1.md`). LLM dostaje płaski schemat (parametry jako lista `key/value`, bo nie każdy dostawca przyjmuje słowniki o dowolnych kluczach), rdzeń zamienia go na `ReelOps@1` i waliduje. Koszt widać w linii podglądu, zanim padnie Enter; płatny dostawca wymaga `confirm_cost`, budżet jak w radarze, koszt zapisywany jako „assist”.
- **„✨ Dopracuj z AI”** (sekcja „Efekty”, `Ctrl+K`): te same rury w trybie reżysera (`DIRECTOR_RULES` w prompcie: przejrzyj całą rolkę w stylu przepisu, popraw rytm, nie dubluj), z kosztorysem w oknie potwierdzenia.
- **UI**: pole „Powiedz, co zmienić…” pod filmem (`/`, historia `↑`, zapisane polecenia ☆ jako przyciski), pasek zestawów (✓/✗, `A`/`X`, „Cofnij” `Ctrl+Z`), `Ctrl+K` „Asystent: <tekst>”.

**Odstępstwa od projektu:** schemat `ReelOps@1` jest w rdzeniu, nie w SDK (SDK nie ma zależności od Pydantic, a operacje stosuje tylko rdzeń). Nie ma wtyczki `sf.assist`: prompt składa rdzeń z szablonu w `prompts/` (jak test AI), a LLM wołany jest przez możliwość `llm.structured@1`, więc niezmiennik „bez logiki AI w rdzeniu” zostaje. `assist.resolve@1` niepotrzebne: kotwice i parametry rozwiązuje deterministyczny kod zestawów zmian. „Zapisz jako przepis” zastąpiły zapisane polecenia (przepis z kilku poleceń wróci, gdy przepisy dostaną operacje, E8).

**Odłożone z E3:** operacje `cut` (A7 z planu §5), `sfx` i `style` (w sesjach, które je wprowadzają), dane rynkowe w poleceniach („pokaż MACD”, `market.ohlc@1`), osobny prompt reżysera `reel-director@1` (na razie tryb w `reel-assist@1`) i zbiór 40 poleceń testowych od brata (dla-brata §8).

**Uzupełnienia E9–E12 (2026-12-09): efekty w asystencie, przebitki z AI, kolejne strony stocku, prawdziwy podział** [Z]

- `ReelOps@1`, operacja `fx`: oprócz `flash` (grafika błysku) także `whip`, `zoom`, `glitch`, `shake` z `strength` i `direction`. Zmiana zgodna wstecz (nowe pola opcjonalne), więc bez nowej wersji.
  - Trafiają do warstwy `fx` rolki jako propozycje zestawu zmian. Zestaw pamięta je jak grafiki (`before["fx"]`), więc zatwierdź, odrzuć i cofnij działają tak samo; `FxItem` dostał pole `change`.
  - Przejście (`whip`, `zoom`) rdzeń przyciąga do najbliższego cięcia surówki (najdalej 1,5 s). Bez cięcia w pobliżu operacja kończy się błędem z wyjaśnieniem. Glitch blisko cięcia (0,4 s) też staje na cięciu. Efekt nachodzący na inny jest odrzucany.
  - Parser „Bez AI”: „whip na cięciu”, „przejście zoom w 0:14”, „przejście w prawo”, „glitch tutaj”, „mocny wstrząs na słowie krach” (mocny/delikatny zmienia siłę).
  - Prompt asystenta dostaje listę cięć i istniejących efektów; tryb reżysera stawia przejścia tylko na cięciach.
- Hasła przebitek z AI: katalog szablonów dla asystenta zawiera teraz szablony klipów (`video_card`, `broll`, `split`) z polem `query` i znacznikiem `clip`. AI (domyślnie darmowy Gemini) dodaje je bez klipu, z angielskim hasłem do stocku, także dla tematów spoza słownika. Dalej to ta sama propozycja co z reżysera: „Znajdź przebitkę”, bez klipu nie idzie do renderu. Zamiast osobnego kroku LLM w „Zaproponuj”: polecenie asystenta („dodaj przebitki”, tryb „Dopracuj”) już ma transkrypt, kosztorys i zestawy zmian.
- Zakładka „Przebitki”: przycisk „Więcej wyników” dokłada kolejną stronę (bez powtórek), dopóki strona wraca pełna.
- Prawdziwy podział ekranu: obraz kamery przesuwa się w pionie tak, żeby oczy prowadzącego (40% wysokości kadru) były na środku odsłoniętej części.
  - Przesunięcie to efekt `slide` w warstwie efektów. Nie jest zapisywany w rolce: rdzeń wylicza go przy renderze z zatwierdzonych podziałów z klipem (`split_slide`), a UI tak samo dla podglądu (`splitSlide`); te same liczby w testach obu stron.
  - Krzywa: ten sam wjazd co karta (420 ms, wyjazd 294 ms, ease-in-out cubic), w `reel_otio.fx_values/fx_exprs` i `lib/fx.ts` ze wspólnymi wektorami. Przesunięcie jest ograniczone do 90% wysokości podziału, więc odsłonięty pas zawsze zostaje pod kartą.
  - W MP4 wypalone przed innymi efektami (whip w czasie podziału działa na przesuniętym obrazie). W Resolve marker, Tilt ustawia montażysta (jak przy przejściach, §3).
  - Parametr szablonu `shift` („Przesuń obraz prowadzącego”, domyślnie włączony) wyłącza przesunięcie, gdy twarz jest w innym miejscu kadru.

**Sesja E12 (2026-12-09): wycinanie tła ze zdjęć, naklejki, propozycje przebitek z wypowiedzi** [Z]

- Model sprawdzony 2026-12-09: **BiRefNet-general-lite** (repozytorium BiRefNet na licencji MIT; plik ONNX z wydań rembg, MIT, ten sam co sesja `birefnet-general-lite` w rembg).
  - Odrzucone: model DIS (`isnet-general-use`), bo licencja wag jest niejasna (zbiór DIS5K ma osobne warunki); `bria-rmbg`, bo do użytku komercyjnego wymaga płatnej umowy.
  - U²-Net (Apache 2.0) jest słabszym zapasem; nie wdrożony.
- Wtyczka `sf.cutout` 1.0.0, `image.cutout@1`:
  - onnxruntime na procesorze, 4 wątki (karta i większość procesora zostają dla Resolve); ok. 14 s na zdjęcie na i7-14700 (8 wątków: 10 s);
  - przetwarzanie jak w rembg: 1024×1024, normalizacja ImageNet, sigmoid i min-max; do tego przyciąganie wartości bliskich 0 i 1, żeby płaskie tło nie zostawiało mgiełki;
  - przezroczystość, którą zdjęcie już miało, zostaje;
  - model (224 MB) pobierany jednorazowo do katalogu modeli Huba (`SF_MODELS_DIR`, nowa zmienna od hosta), ze sprawdzeniem MD5 i rozmiaru.
- Rdzeń: `POST /api/assets/{id}/cutout`, przepis `asset-cutout` (wycięcie, potem `graphics.import@1`: przycięcie przezroczystych marginesów i miniatura). Kopia „(bez tła)” z kluczem `cutout:<id>`: drugi raz nic się nie liczy. Tylko dla rodzaju `image`.
- Szablon `image`: obrys „naklejka” (`outline`: biały albo akcent), sylwetka w jednym kolorze odbita 16 razy wokół zdjęcia (pamięć podręczna na zdjęcie i kolor). Wycięte zdjęcie trafia na rolkę od razu z białym obrysem.
- Propozycje przebitek bez AI (`plugins/graphics/broll_topics.py`, wtyczka 2.7.0):
  - słownik 24 tematów: polskie słowo (rdzeń albo dokładna forma) daje angielskie hasło do stocku, np. „giełda” → `stock market trading screen`, „złoto” → `gold bars` (a „złotych” to banknoty PLN);
  - polityka, wojna i nazwiska są pominięte celowo: licencje stocków zabraniają sugerowania poparcia politycznego, a rozpoznawalne osoby wymagają zgody;
  - pierwsza wzmianka tematu, najwyżej `broll_max` na rolkę, szablon z wag przepisu (`graphics.broll`): Explainer karta wideo i podział, Breaking news podział i karta; styl domowy bez przebitek;
  - propozycja ma hasło (ukryty parametr `query`) i pole `broll`;
  - rdzeń jej nie zatwierdza (autopilot pomija), a przebitka bez klipu nie trafia do renderu;
  - w inspektorze „Znajdź przebitkę: „…”” otwiera bibliotekę na zakładce „Przebitki” z wyszukanym hasłem. Wybrany klip (po pobraniu) wypełnia propozycję i ją zatwierdza; zdjęcie trafia do podziału albo staje się obrazem w miejscu karty.

**Odłożone z E12:** ~~hasła przebitek z LLM~~ (zrobione w uzupełnieniach), wycinanie postaci z wideo (`vision.matte@1`, E13–E14), ręczna poprawka maski.

**Sesja E11 (2026-12-09): przebitki ze stocku (Pexels, Pixabay), podzielony ekran** [Z]

- Warunki sprawdzone 2026-12-09 (strony API i licencji obu serwisów, regulaminy z 2026-10-20):
  - obie licencje pozwalają na użytek komercyjny i przeróbki bez podawania autora;
  - nie wolno sprzedawać ani rozpowszechniać samych plików (także przyciętych czy z filtrem), sugerować poparcia przez osoby czy marki z kadru ani używać ich w znaku towarowym;
  - za zgody osób i marek z kadru odpowiada użytkownik;
  - klip w zmontowanej rolce to nowy utwór, więc jest dozwolony;
  - oba API wymagają pokazania źródła przy wynikach wyszukiwania, a Pexels także widocznego linku;
  - Pixabay: odpowiedzi trzeba trzymać w pamięci podręcznej przez 24 h; pliki pobiera się na swój dysk zamiast linkować do serwerów Pixabay; masowe pobieranie jest zabronione;
  - Pexels: nie wolno kopiować ani masowo pobierać zasobów ani budować konkurencyjnej usługi; limit to 200 zapytań na godzinę i 20 000 na miesiąc.
- Wtyczka `sf.stock` 1.0.0:
  - `broll.search@1` przeszukuje oba serwisy, do których jest klucz (sekrety `pexels_api_key`, `pixabay_api_key` w `keyring`), i przeplata wyniki;
  - stan każdego serwisu: `ok`, `no_key` albo opis błędu;
  - wysyłane jest tylko hasło, z językiem polskim (`pl-PL`/`pl`) i `safesearch` w Pixabay;
  - wybierany jest plik o dłuższym boku do 1920 px;
  - rdzeń dokłada do kluczy cache dzień (`day`), więc te same wyniki wracają do końca dnia (wymóg 24 h);
  - `broll.fetch@1` pobiera tylko z hostów dostawcy (https, `pexels.com`/`vimeo.com`/`vimeocdn.com`, `pixabay.com`), z limitem rozmiaru i bez adresu z kluczem w błędach.
- Rdzeń:
  - `POST /api/stock/search` uruchamia job `stock-search`;
  - `POST /api/stock/pick` uruchamia przepis `asset-stock-video` (pobranie i `media.clip@1`) albo `asset-stock-photo` (pobranie i `graphics.import@1`);
  - klucz bez duplikatów to `provider:id:rodzaj`;
  - `source` zasobu zawiera dostawcę, licencję, stronę i autora.
- UI:
  - zakładka „Przebitki” w „Dodaj do biblioteki”: hasło, klipy albo zdjęcia, proporcje;
  - wyszukiwanie dopiero po kliknięciu „Szukaj” (limity API);
  - wyniki z dostawcą i długością, stopka „Zdjęcia i filmy: Pexels · Pixabay” z linkami i przypomnieniem o logo i wizerunkach;
  - w Ustawieniach sekcja „Przebitki” na dwa klucze.
- Szablon `split`:
  - klip albo zdjęcie z biblioteki (ukryty parametr `media`) na górnej lub dolnej części kadru (25–75%);
  - odsłania się od krawędzi bez ściskania obrazu, z linią w kolorze akcentu i podpisem przy linii;
  - inspektor przełącza klip między kartą, pełnym ekranem i podziałem, a zdjęcie między obrazem i podziałem.
- Test end-to-end na sztucznym dostawcy: wyszukanie, wybór, klip w bibliotece z autorem i licencją, a ponowny wybór zwraca ten sam zasób bez pobierania.

**Odłożone z E11:** ~~prawdziwy podział z przesunięciem obrazu kamery do drugiej połowy~~ (zrobione w uzupełnieniach), podgląd klipu po najechaniu w wynikach; ~~kolejne strony wyników~~ (zrobione w uzupełnieniach).

**Sesja E10 (2026-12-09): wideo w silniku, karta wideo, przebitka na pełny ekran** [Z]

- Biblioteka przyjmuje klipy (MP4, MOV, M4V, WebM, MKV, do 400 MB): rodzaj `video`, przepis `asset-video`, możliwość `media.clip@1` we wtyczce `sf.media` 1.2.0. Wtyczka robi kopię H.264 8-bit 4:2:0 bez dźwięku (dłuższy bok do 1920 px, do 60 s, `faststart`) i miniaturę. Długość i informacja o skróceniu trafiają do `source` zasobu. Kopia działa w każdej przeglądarce i dobrze się przewija; oryginał zostaje nietknięty.
- Silnik: `AssetSource.video(id, ms)` zwraca klatkę klipu w czasie klipu (źródło zapętla klip). Szablon liczy czas klipu jako `from_ms` plus czas grafiki (`clipMs`).
  - W podglądzie jest jeden wyciszony `<video>` na klip. Gdy edytor odtwarza (kolejne pytania o rosnący czas), element też gra i jest korygowany przy rozjeździe ponad 0,25 s. Gdy edytor stoi albo skacze, element przewija się dokładnie. Serwer obsługuje zakresy bajtów (206).
  - W renderze `sf.motion` 1.1.0 wyciąga FFmpeg-iem tylko używany fragment klipu (`clip_spans`: od `from_ms` przez długość grafik, cały klip, gdy grafika wychodzi poza koniec i zapętla) jako JPEG z klatkażem rolki. Strona dociąga brakujące klatki i rysuje klatkę ponownie (pamięć podręczna do 240 klatek). Pliki z folderu klatek serwuje tylko `Server.dir_url`, bez wyjścia poza folder.
  - Test: klip czerwony/niebieski z `from_ms` 500 daje kolejno czerwony, niebieski i znowu czerwony (zapętlenie).
- Szablony (dodawane z biblioteki, nie z listy szablonów; `FROM_LIBRARY`):
  - `video_card`: klip w zaokrąglonej karcie z ramką neon (akcent marki z poświatą), kartą albo bez ramki; proporcje 16:9, 1:1, 4:5, 9:16 (wycięcie środka); podpis na pastylce pod kartą (np. źródło); powolny najazd 2% przez 4 s;
  - `broll`: klip na cały kadr (z lekkim odjazdem), opcjonalnie po `card_at_ms` maleje w 650 ms do karty z neonową ramką u góry, na środku albo na dole (styl MaxData „pełny ekran → karta”).
  - Inspektor przełącza klip między kartą a przebitką.
- Grafika z usuniętym klipem nie trafia do renderu (jak obraz). Do Resolve klipy idą jak inne grafiki: wyrenderowany ProRes 4444 nad obrazem.

**Odłożone z E10:** `split` (E11, razem z przebitkami ze stocku), dźwięk klipu (zawsze wyciszony), przycinanie klipu w bibliotece (jest `from_ms`), propozycje przebitek z wypowiedzi (E11–E12).

**Sesja E9 (2026-12-09): przejścia na cięciach, glitch i wstrząs** [Z]

- Warstwa `fx` w rolce (`FxItem`: `kind` whip/zoom/flash/glitch/shake, `start_ms`, `end_ms`, `lead_ms` = szczyt, czyli cięcie przejścia, `strength` 0,1–2, `direction` dla whipa, `approved`, `note`), kolumna `reels.fx` (migracja 0008). Czas rolki; po zmianie cięć przelicza ją `timemap.remap_graphics`, jak kamerę.
- Wspólna krzywa: `fx_frames`/`fx_values` w `studioflow_sdk.reel_otio` i `lib/fx.ts` (wspólne wektory testowe), wyrażenia FFmpeg z tych samych wzorów (`fx_exprs`; test liczy je w Pythonie i porównuje z wektorami). Przed szczytem efekt narasta (u²), po nim wygasa ((1−v)²). Przejścia są **bez zakładki** (§3): długość rolki, cięcia i napisy się nie zmieniają.
- **Zmiana wobec §2/§3**: efekty nie są klipami roli `fx` na osobnej ścieżce OTIO, tylko listą w metadanych timeline'u (`studioflow.fx`, przyciągnięte do klatek). Nie mają własnych plików, a pusty klip bez mediów mógłby wywrócić most i inne programy. `read_plan` zwraca je jako `plan["fx"]`.
- Render ekspresowy (wtyczka `reel` 1.8.0): każdy efekt działa na kopii złożonego obrazu kamery przyciętej do swoich klatek (`trim`), nałożonej tylko na ten czas. Grafiki i napisy są nad efektami i się nie ruszają. Realizacja:
  - whip: rozmycie poziome (`avgblur`) i przesunięcie, z drugą kopią w luce;
  - zoom: `scale` z `eval=frame` i wycięcie środka;
  - błysk: `eq=brightness` zależne od czasu;
  - wstrząs i glitch: obraz powiększony o 14% i przesuwany; glitch dodaje `rgbashift`.
  - Test: poza efektami klatki MP4 = źródło, szczyt zoomu = wycięcie z tej samej krzywej, whip wyraźnie zmienia obraz. Kontrola wzrokowa klatek.
- **Resolve**: efekty nie są wstawiane (Resolve ma lepsze natywne przejścia, zasada „nie dubluj”). Most dostaje marker w kolorze Sand na cięciu („Przejście: whip” itd.) z notatką, że w MP4 efekt jest wypalony.
- **Reżyser** (`graphics.suggest@2`, wtyczka 2.6.0, nowe wejście `seams`: cięcia surówki w ms rolki, liczy je rdzeń): przepis ma sekcję `fx` (`transitions`: rodzaje z wagami, `share`: część cięć, `shake: [numbers]`). Przejścia rozkładane równo po cięciach z min. 2,5 s odstępu, nie bliżej niż 1 s od początku i końca, bez dwóch tych samych rodzajów z rzędu, kierunek whipa losowany z ziarnem. Wstrząs (420 ms, najwyżej 2) na wypowiedzianych liczbach, z dala od przejść. Hype: błysk, whip, zoom na 60% cięć i wstrząs na liczbach; Breaking news: glitch i błysk na połowie cięć. Styl domowy: zwykłe cięcia.
- Rdzeń przyjmuje propozycje efektów jak ruchy kamery (niezatwierdzone zastępowane, zatwierdzone zostają, bez nakładania); do renderu idą tylko zatwierdzone.
- UI: sekcja „Przejścia i efekty” (rodzaj, „+ Dodaj” w miejscu odtwarzania z przyciąganiem przejścia do najbliższego cięcia w promieniu 1,5 s, siła 50/100/150%, kierunek whipa, zatwierdzanie, usuwanie), skrót `T` (whip na najbliższym cięciu), paleta `Ctrl+K`. Podgląd rysuje efekty na kanwie z tej samej krzywej (rozmycie whipa izotropowe, kolorowe duchy zamiast `rgbashift`: przybliżenie, ruch i czas jak w MP4).

**Odłożone z E9:** ~~efekty w zestawach zmian `ReelOps@1` i polecenia asystenta~~ (zrobione w uzupełnieniach), nakładka „płynnie” w Resolve (wypalony klip na ścieżce nad warstwą, §3), dźwięki przejść (z E4), efekty jako zmiana obrazu w mierniku pustych miejsc (wstrząs i glitch poza cięciami).

**Sesja E6 (2026-12-09): propozycje AT z wypowiedzi, Fear & Greed** [Z]

- **Słownik AT w reżyserze** (`plugins/graphics/director.py`, wtyczka 2.5.0): MACD, RSI („eresaj”), ATH („szczyt wszech czasów”, „all time high”), dywergencja, Fibo, średnie (mocne sygnały) oraz wykres/świece i wolumen (słabe), plus dotychczasowe wsparcie, opór i cel. Interwał z wypowiedzi („na dziennym”, „czterogodzinny”, „H1”, „piętnastominutowy”; domyślnie 1 h).
  - Rozmowa o AT (`ta_talks`): sygnały w odstępach do 10 s. Wykres świecowy dostaje mocny sygnał, dwa poziomy z ceną albo słowo „wykres” z drugim sygnałem. Jeden poziom zostaje linią `level_line` (jak dotąd), a samo „na wykresie” niczego nie dodaje.
  - Coin: ostatnio wymieniony przed rozmową albo pierwszy w trakcie. Bez coina nie ma wykresu.
  - Propozycja `chart_ta`: poziomy z wypowiedzianych cen („82000 WSPARCIE”), MACD albo RSI (także przy dywergencji), 5,5–9 s. Liczby poziomów nie wracają jako duże liczby, a w czasie wykresu nie zaczyna się żadna inna grafika.
  - Miejsce: większy wolny pas nad albo pod napisami, w strefie bezpiecznej (do 0,78 wysokości), tak szeroko, jak się mieści (`free_place`).
  - `graphics.suggest@2` zostaje: zmiana jest addytywna (opcjonalne wejście `recorded_on`, opcjonalne pole `market` w propozycji, nowe szablony). ADR §5 przewidywał `@3`; nie trzeba go, bo stare wyniki pozostają poprawne.
- **Samo pobieranie świec po „Zaproponuj”** (rdzeń, `_suggested`): dla propozycji z `market` rdzeń liczy minutę nagrania (`recorded_at` + pozycja w źródle przez `services/timemap.py`, czyli z uwzględnieniem cięć), szuka w bibliotece tych samych świec (klucz `ohlc:<SYMBOL>:<interwał>:<minuta>`, dane historyczne się nie zmieniają), a jeśli ich nie ma, zleca job `asset-market` z `attach = {reel_id, graphic_id}`. Gdy świece przyjdą, `AssetService.on_market` podpina je pod propozycję (`ReelService.attach_market`); jeśli pobieranie się nie uda, niezatwierdzona propozycja znika. Bez daty nagrania: dzisiejsze notowania i dopisek w notatce „brak daty nagrania: sprawdź datę”. Autopilot pomija wykres AT, bo renderuje od razu.
- **Fear & Greed** (szablon `fear_greed`, `motion/templates/sentiment.ts`): półokrągła skala w pięciu strefach alternative.me, wskazówka wychyla się z lekkim przestrzałem, liczba i nazwa strefy po polsku („SKRAJNY STRACH” … „SKRAJNA CHCIWOŚĆ”), data i źródło na dole.
  - Reżyser proponuje go, gdy pada „fear and greed”, „strach i chciwość” albo „indeks strachu”, i zna wartość z dnia nagrania.
  - Wartość pobiera wtyczka propozycji (`plugins/graphics/sentiment.py`, alternative.me, jedno zapytanie, wartości dzienne UTC). **Zmiana wobec §5**: nie ma osobnej możliwości `market.sentiment@1`, bo do planu potrzebna jest jedna liczba, a nie plik; osobny job tylko by opóźnił propozycje. Dzień nagrania (`recorded_on`) liczy rdzeń ze środka rolki; bez daty nagrania brany jest dzisiejszy dzień (`as_of`).
- Przepis „Analiza techniczna” ma oba szablony na początku listy; styl domowy też je zna (wymagają wyraźnej rozmowy o AT albo o indeksie).
- Kontrola: testy reżysera (rozmowa o AT, progi, coin z kontekstu, ATH dwoma słowami, Fear & Greed), test rdzenia (propozycja → job świec → podpięcie, ponowne użycie z biblioteki, minuta nagrania przez cięcia), prawdziwe wartości z alternative.me, klatki z renderu `sf.motion`.

**Odłożone z E6:** ikony AT (wsparcie i opór jako pieczątki; wykres AT pokrywa ten przypadek), polecenia asystenta „wykres AT …” (potrzebują pobrania świec z poziomu `ReelOps@1`), strefa wsparcia jako pas, liczba z wypowiedzi jako zapas dla Fear & Greed, likwidacje i dominacja (§5: brak darmowych danych historycznych).

**Sesja E5 (2026-12-08): świece z dnia nagrania, `chart_ta`** [Z]

- **Data i godzina nagrania** w rolce (`media.recorded_at`, ISO UTC początku pliku źródłowego, i `media.recorded_kind`):
  - stream z YouTube: `release_timestamp` + początek pobranego fragmentu (`recorded_kind: live`, dokładne co do sekundy; wtyczka `sf.ingest-ytdlp` 1.3.0);
  - zwykły film z YouTube: `timestamp`, czyli czas publikacji (`upload`); nagranie mogło być wcześniej, więc UI to mówi i pozwala poprawić datę;
  - plik z aparatu: `creation_time` z ffprobe (`camera`; `sf.media` 1.1.0). Czy Sony zapisuje tam UTC, czy czas lokalny, sprawdzi brat (dla-brata §8).
  - UI liczy moment z filmu jako `recorded_at` + pozycja w źródle (przez `lib/timemap.ts`, więc cięcia rolki nie przesuwają czasu).
- **`sf.market` 1.0.0** z `market.ohlc@1`:
  - Binance `data-api.binance.vision/api/v3/klines` (publiczne, bez klucza), pary USDT, USDC, FDUSD po kolei; interwały 5m, 15m, 1h, 4h, 1d; ostatnia świeca to ta, w której mieści się podana minuta;
  - ATH = najwyższe dzienne maksimum do końca wykresu (do 3 stron po 1000 dni);
  - zapas: CoinGecko `market_chart/range` (coin spoza Binance), ceny grupowane w świece, świeca otwiera się na zamknięciu poprzedniej, puste przedziały ciągną ostatnią cenę; bez wolumenu i ATH;
  - wynik: `ohlc.json` (`{symbol, quote, interval, source, end_ms, candles: [[t, o, h, l, c, v]], ath}`) i podgląd PNG. Dane historyczne są niezmienne, więc cache po parametrach jest bezpieczny (niezmiennik 5).
  - `Fear & Greed` (`market.sentiment@1`) przechodzi do E6.
- **Rdzeń**: `POST /api/assets/market` (`MarketIn`), job `asset-market` → grafika biblioteki rodzaju `chart` z `source.ohlc = true` i warstwą `data`. Rdzeń nie liczy niczego z notowań.
- **`motion/ta.ts`**: EMA (start średnią z pierwszych n), MACD 12/26/9, RSI 14 Wildera, szczyt i ATH, poziomy z tekstu („64k WSPARCIE”, „85 000 OPÓR”, „0,52 cel”), okrągła podziałka osi. Testy na przykładach StockCharts (EMA 10, RSI 14).
- **Szablon `chart_ta`** (`motion/templates/ta.ts`): świece pojawiają się po kolei (ostatnia „rośnie” od otwarcia), linia bieżącej ceny, wolumen, okrągła oś cen, poziomy **w cenie** (wsparcie zielone, opór czerwony, reszta w akcencie; poziom daleko poza wykresem: etykieta ze strzałką przy krawędzi), korona ATH na szczycie albo przerywana linia ATH, panel MACD (histogram, linia, sygnał) albo RSI (strefa 30–70, ostatnia wartość), stopka „dane: Binance · do 20.11.2026 19:00”. Bez danych rysuje się jak obraz (zgodność wstecz). Nie ma go w katalogu asystenta, bo wymaga pliku z biblioteki (jak `chart`).
- **UI**: w bibliotece „Wykres coina” ma dwa tryby: „Świece AT (dzień nagrania)” (data i godzina domyślnie z miejsca odtwarzania w edytorze, przycisk „Moment z filmu”, interwał) i dotychczasową „Linię”. Świece z biblioteki trafiają na rolkę jako `chart_ta`.
- Kontrola: prawdziwe świece BTC 1h z Binance i mniejszy coin z CoinGecko; klatki z renderu `sf.motion` (MACD i RSI, poziomy, oś).

**Odłożone do E6:** słownik AT w reżyserze (`graphics.suggest@3`: wsparcie/opór/MACD/RSI/ATH z wypowiedzi, cena obok słowa jako poziom, coin z kontekstu), automatyczne pobieranie świec po „Zaproponuj”, `market.sentiment@1` (Fear & Greed), ikony AT, polecenia parsera („wykres AT …”), strefa wsparcia jako pas.

**Sesja E7 (2026-12-08): nowe szablony i dekoracje słów** [Z]

E4 (dźwięki) poczeka na odpowiedź brata, czy klienci chcą dźwięków (plan §7.3), więc E7 poszło wcześniej. Nie zależy od niczego zewnętrznego.

- **`counter`** (bębenek cyfr, `motion/templates/stats.ts`): każda cyfra kręci się na własnym bębnie (prawe kolumny o więcej obrotów), lądują od lewej z małym „przeskokiem” tuż przed końcem. Znaki niebędące cyframi (spacje, `$`, `%`) stoją. Logika położenia bębnów (`drumCells`) jest czystą funkcją czasu, z testem: start „00 000 $”, koniec dokładnie „82 000 $”.
- **`pictograms`**: siatka 2–50 ikon (osoba, moneta, dom, portfel; rysowane wektorowo, bez plików), ikony wyskakują po kolei, potem podświetlają się wybrane. Podpis z `*gwiazdkami*`.
- **`breaking`** (`templates/news.ts`): blok „PILNE” z migającą kropką, nagłówek wjeżdżający spod bloku, przewijany pasek tematów, wejście z glitchem (przesunięte pasma i kolorowe duchy; przesunięcia deterministyczne co 40 ms, więc podgląd = render).
- **Dekoracje słów** (`Word.decor`, opcjonalne pole, zmiana niełamiąca): `underline` (falujące pociągnięcie), `marker` (zakreślacz pod słowem), `circle` (odręczne kółko, celowo niedomknięte), dowolne emoji po słowie (sprężynka). Rysuje je `drawDecor` w `motion/captions.ts` w obu stylach napisów, ok. 0,1–0,5 s po wejściu słowa. W edytorze składnia `słowo[o]`, `[_]`, `[=]`, `[🔥]` (`lib/captions.ts`). Granice renderu napisów rosną tylko, gdy jakaś dekoracja jest.
- **Reżyser** (`graphics.suggest@2`, wtyczka 2.4.0): proporcje z wypowiedzi („trzech z dziesięciu”, „1 na 10”, „co piąty”; 2–50 ikon) dają piktogramy także w stylu domowym. Przepis może wybrać szablon dla liczb bez ceny coina (`graphics.numbers`, wagi, np. `{counter: 3, big_number: 2}`) i pasek PILNE na start (`fixed.breaking`: pierwsze zdanie jako nagłówek, ceny coinów z rolki w pasku tematów). Breaking news i Hype z tego korzystają. Licznik dostaje pełną kwotę („75 842 $”), bo kręcą się cyfry, nie skrót.
- **Asystent**: katalog z buildu zna nowe szablony od razu; parser „Bez AI” rozumie „licznik …”, „piktogramy 3 na 10 …”, „breaking news »…«” oraz dekoracje („zakreśl ATH kółkiem”, „podkreśl linią …”, „zakreśl …”, „dodaj 🔥 po …”, „usuń kółko z …”). Operacja `caption` dostała `decor`, a `emph` może być `null` (dekoracja bez zmiany wyróżnienia).
- Kontrola wzrokowa: klatki z renderu wtyczki `sf.motion` (Edge bez okna) dla wszystkich trzech szablonów i czterech dekoracji.

**Odłożone z E7:** mapa z flagą (dane Natural Earth i flagi: osobna sesja z licencjami w repo), Lottie (zależność `lottie-web` i licencje animowanych emoji), lot do celu (`MotionItem.keys`, potrzebuje edytora klatek kluczowych), glitch i wstrząs obrazu kamery (to efekty na wideo, nie na grafice: razem z przejściami w E9), tykanie licznika (z dźwiękami w E4).

### Poprawka asystenta (2026-12-09): odręczne zaznaczenie na obrazie

Problem zgłoszony przez użytkownika: „narysuj hand drawn circle na cenę” dawało coś innego (kółko na **słowie** „cenę” w napisach albo kartę ceny), a powstałej zmiany nie było widać ani nie dało się nią zarządzać.

- Nowy szablon **`draw_mark`** („Odręczne zaznaczenie”, `motion/templates/marks.ts`): kółko, ramka, podkreślenie, strzałka, krzyżyk, ptaszek, rysowane na żywo ręką (~0,56 s), potem stoją. Parametry: kształt, kolor, grubość, wysokość wobec szerokości; położenie i rozmiar z podglądu.
- Parser „Bez AI”: kształt + słowa „odręczne/narysuj/hand drawn” albo „na cenie/na wykresie/w kadrze/tutaj” daje `draw_mark`, a nie dekorację napisów; dekoracja słowa zostaje dla „zakreśl ATH kółkiem”, gdy słowo jest w napisach. „Strzałka” bez „odręczna/narysuj” to nadal `callout`.
- Prompt `reel-assist@1`: AI nie widzi obrazu, więc rzeczy w kadrze zaznacza `draw_mark` bez x/y i mówi, że trzeba je przeciągnąć; `caption.decor` tylko dla wypowiedzianych słów.
- Zestaw zmian ma `summary` (co zrobiono). Pasek propozycji pokazuje je zamiast samego polecenia, ma „◎ Pokaż” (przewija podgląd i zaznacza grafikę), a nowa propozycja pokazuje się sama.

### Schematy AT poglądowo (2026-12-09)

Prośba użytkownika: gdy w nagraniu mowa o MACD, RSI, formacjach albo poziomie Fear & Greed (albo montażysta wpisze np. „wykres macd od dołu”), pokazać obraz tego zjawiska, niekoniecznie na prawdziwych danych.

- Szablon **`ta_scene`** (`motion/templates/scene.ts`) na przykładowych świecach z `motion/scenes.ts`: 16 scen (MACD od dołu/od góry, RSI wyprzedanie/wykupienie, bycza/niedźwiedzia dywergencja, golden/death cross, wybicie/przebicie, odbicie od wsparcia/oporu, podwójne dno/szczyt, (odwrócona) głowa z ramionami). Scena spadkowa to wzrostowa odbita w pionie. Świece są deterministyczne dla sceny i wariantu (`variant`), a zdarzenie jest **odczytywane ze wskaźników** (`ta.ts`), nie wpisane na sztywno; test sprawdza je dla 12 wariantów każdej sceny. Panele MACD/RSI rysuje ten sam kod co `chart_ta`. Na grafice: „SCHEMAT POGLĄDOWY”, bez cen na osi.
- Parser „Bez AI”: `sceneIn` i `fearGreedIn` (`lib/assist/parse.ts`); prompt `reel-assist@1` zna sceny i skalę Fear & Greed.
- Reżyser (`graphics.suggest@2`, wtyczka 2.8.0): mowa o MACD/RSI bez coina albo nazwana formacja (także bez słów o wskaźnikach: `pattern_talks`) daje `ta_scene`; z coinem i bez formacji zostaje wykres z prawdziwych świec. Fear & Greed bez indeksu z dnia nagrania: wartość z opisu („ekstremalnie nisko” = 9), bez daty i źródła. Przepis „Analiza techniczna” ma `ta_scene` na liście szablonów.

