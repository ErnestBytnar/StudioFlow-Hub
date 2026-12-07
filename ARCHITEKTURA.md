# StudioFlow Hub — koncepcja produktu i architektura

> Status: **KROK 1 — koncepcja** (bez kodu aplikacji) · Data: 2026-12-06
> Dokument żywy: każda istotna decyzja, która go zmienia, trafia też do `docs/adr/` (Architecture Decision Records).

---

## 0. TL;DR

**StudioFlow Hub** to lokalne centrum dowodzenia dla montażysty pracującego w DaVinci Resolve. Hub robi całą „kuchnię” wokół montażu: pozyskanie i przygotowanie materiału, transkrypcję, wstępny montaż, wyszukiwanie momentów na shortsy, napisy, audio, opisy, render i kontrolę jakości. Wynik ląduje w Resolve jako gotowe projekty, biny, timeline'y, markery i napisy. Montażysta zostaje przy tym, co robi najlepiej: przy decyzjach twórczych.

**Po Etapie 0 (pomiary u brata) najważniejszym celem jest fabryka powtarzalnych rolek 9:16**: szablony formatów per klient, animowane napisy i grafiki proponowane z transkryptu, a zaraz potem wyszukiwanie momentów w livestreamach.

Kluczowe decyzje:

| Obszar | Decyzja |
|---|---|
| Powłoka aplikacji | **Tauri 2** (natywne okno, tray, skróty globalne, małe instalki) |
| UI | **React + TypeScript + Vite**, Tailwind + Radix/shadcn, TanStack Query/Virtual, Zustand |
| Rdzeń | **Python 3.12 + FastAPI (asyncio)** jako lokalny serwis, który działa dalej także po zamknięciu okna |
| Media | **FFmpeg/ffprobe** (dołączone), PyAV, yt-dlp, OpenTimelineIO, audiowaveform |
| AI lokalnie | faster-whisper + wyrównanie wav2vec2 (PL), pyannote, Silero VAD, Demucs/DeepFilterNet, MediaPipe/YOLO, SigLIP, Ollama |
| AI w chmurze | Wymienni dostawcy za warstwą **Capability → Provider Router** (Claude, OpenAI, Gemini, Deepgram/AssemblyAI, ElevenLabs, stocki…) |
| Dane | **SQLite (WAL) + FTS5 + sqlite-vec**, artefakty na dysku, cache adresowany treścią |
| Wtyczki | Manifest + SDK; 4 runtime'y: in-process, **izolowany venv przez `uv`**, plik wykonywalny/skrypt, HTTP; jednoplikowe skrypty z metadanymi inline (PEP 723) |
| Resolve | Osobny proces **Resolve Bridge** z negocjacją możliwości; 4 tryby połączenia (zewnętrzne API, most wewnątrz Resolve, wymiana plików, panel Workflow Integration); **OTIO jako wewnętrzny model timeline'u** |
| Sekrety | Windows Credential Manager (`keyring`), nigdy plaintext |

### 0.1 Stanowisko docelowe (zmierzone w Etapie 0)

Pełne wyniki: [`docs/spikes.md`](docs/spikes.md).

| Element | Stan (pomiar 2026-12-06) | Konsekwencje dla projektu |
|---|---|---|
| DaVinci Resolve | **Studio 21.1**, baza Disk | **Tryb A potwierdzony**: Python 3.12 + `DaVinciResolveScript`, wywołania ~0,1 ms. Panele Workflow Integration (Electron) dostępne. Dokumentacja API nie leży już w `Developer/Scripting/README.txt`, więc nową lokalizację ustalamy w pakiecie uzupełniającym. Nowy folder `OGraf HTML Templates` (szablony grafiki HTML) do zbadania. |
| GPU | **RTX 4060 8 GB**, sterownik 610.88 | **Resolve zajmuje 4,4–7,1 GB VRAM** podczas montażu (wolne: mediana 3,3 GB, w najgorszych 10% czasu 1,1–1,5 GB). AI na GPU tylko, gdy Resolve odpuści (§2.6). NVENC: ~350 kl./s 1080p (H.264/HEVC/AV1). |
| CPU | **i7-14700** (bez K), 20 rdzeni / 28 wątków, **Intel UHD 770 aktywna** | Duży zapas (średnio 14% przy montażu). CPU dekoduje 4K H.264 4:2:2 w 3,4× czasu rzeczywistego. Quick Sync dekoduje **HEVC** 4:2:2 10-bit (ale nie H.264 4:2:2). |
| RAM | 32 GB | Resolve do 10 GB, wolne min. 7,4 GB, więc budżet Hub przy montażu wynosi ok. 4 GB. |
| Dyski | NVMe 1 TB (C:, 85 GB wolne); materiał na **zewnętrznym USB SSD 1 TB z 7 GB wolnego**; USB HDD (54 GB wolne) | **Miejsce na dysku to realny problem.** Hub musi mieć menedżer miejsca (limity cache, sprzątanie, ostrzeżenia), a brat potrzebuje dodatkowego dysku (rekomendacja: wewnętrzny NVMe 2 TB na materiał/cache). |
| Aparat | **Sony ZV-E10 II, XAVC S 4K: H.264 4:2:2 10-bit, 25p, ~150 Mbit/s, S-Log3, nagrywa w pionie** (obrót 90°), timecode w pliku | Własny materiał jest już pionowy (bez reframe). Domyślny CST S-Log3 → Rec.709 w profilu. **Rekomendacja: XAVC HS (H.265) 4:2:2 10-bit**, bo dekoduje go Quick Sync i pliki są mniejsze. |
| Profil pracy | **3 klientów**, podobny styl; **20–30 rolek/tydz.** z livestreamów (np. 2,7 h) i własnych klipów 2–3 min; 2–3 dłuższe filmy/mies.; PL + EN; budżet AI **100 zł/mies.** | **Najbardziej męczy: szukanie i tworzenie grafik, animacja napisów i grafik.** „Dużo formatów się powtarza”, więc szablony formatów + grafiki + animowane napisy to priorytet nr 1 (§1.3 M, §7). |

**Najważniejsze decyzje wynikające z pomiarów:**

1. **GPU dla AI tylko „na przerwach” Resolve.** Przy montażu Hub nie uruchamia modeli na GPU (wolnego VRAM bywa 1,1 GB). Ciężkie zadania (Whisper, separacja audio, embeddingi) idą, gdy Resolve jest bezczynny lub zamknięty, w trybie nocnym, albo na CPU/w chmurze. Na GPU najwyżej jeden model naraz, kwantyzowany (`int8_float16`).
2. **LLM do treści w chmurze** (budżet 100 zł/mies. z dużym zapasem; zadania tekstowe to grosze na rolkę). Lokalny LLM tylko offline lub przy zamkniętym Resolve.
3. **Proxy/podglądy przez NVENC z jawnym `-pix_fmt yuv420p`** (NVENC H.264 nie przyjmuje 4:2:2 10-bit) i z **zachowaniem timecode'u i obrotu źródła** (warunek podpięcia proxy w Resolve, do potwierdzenia).
4. **Materiał z aparatu**: przy obecnym H.264 4:2:2 dekoduje CPU (płynnie na prostych timeline'ach). Hub proponuje proxy przy złożonych timeline'ach, a bratu rekomendujemy przejście na XAVC HS (H.265 4:2:2 → Quick Sync).
5. **Ingest z YouTube: zawsze dźwięk AAC.** Resolve nie odczytuje Opus (MKV/WebM import bez dźwięku). Wideo może być w najlepszej jakości (AV1/VP9 działają). Dla **livestreamów** pobieramy także **zapis czatu** jako sygnał do szukania momentów.
6. **Priorytet produktu: szablony formatów, animowane napisy i grafiki** (moduł M), a dopiero potem szukanie momentów w livestreamach.

---

## 1. Wizja produktu

### 1.1 Gdzie naprawdę ucieka czas montażysty

Typowy dzień montażysty YouTube/Shorts poza samym montażem:

1. **Pozyskanie i porządkowanie materiału**: linki od klientów, dyski, karty, pliki z telefonów i OBS (VFR!), nazwy w stylu `IMG_4471.MOV`.
2. **Techniczne przygotowanie**: proxy, konwersja VFR→CFR (rozjazd audio w Resolve), synchronizacja audio z rekordera, problematyczne kodeki (HEVC 10-bit 4:2:2 itp.).
3. **Odsłuch i „przesiew”**: przewijanie godzin materiału, żeby znaleźć dobre fragmenty, wycinanie ciszy, „yyy” i powtórzonych dubli.
4. **Shortsy**: szukanie momentów, przerabianie 16:9 na 9:16, napisy word-by-word, hooki.
5. **Tekst**: tytuły, opisy, rozdziały (timestampy po finalnym montażu!), tagi, przypięty komentarz.
6. **Audio**: głośność pod platformy, odszumianie, ducking muzyki.
7. **Dostarczenie**: kilka formatów renderu, nazewnictwo per klient, QC, upload.
8. **Poprawki od klienta**: „w 0:45 wytnij, w 1:20 głośniej” — ręczne przeklikiwanie.

Każdy z tych kroków jest powtarzalny, w dużej mierze deterministyczny albo dobrze wspierany przez AI. Wymagają jednak przeskakiwania między 6–10 narzędziami. **Hub zamienia to w jeden przepływ z jednym miejscem decyzji.**

### 1.2 Zasady produktowe

1. **Resolve to stół montażowy, Hub to kuchnia.** Nie budujemy kolejnego edytora. Wszystko, co Hub wytwarza, ma trafić do Resolve w postaci natywnej i edytowalnej (biny, timeline'y, markery, napisy, kompozycje Fusion). Nie wypalamy niczego „na sztywno”, chyba że to jedyna rozsądna opcja.
2. **AI proponuje, człowiek decyduje jednym klawiszem.** Każda sugestia AI (cięcie, short, tytuł, B-roll) przechodzi przez szybki widok „Triage”: akceptuj (`A`), odrzuć (`X`), popraw (`E`). Sugestie AI są wizualnie oznaczone (kolor fioletowy), dopóki człowiek ich nie zatwierdzi.
3. **Transkrypt jest kręgosłupem.** Słowo z dokładnym czasem to uniwersalny indeks materiału. Z niego wynikają rough cut, shortsy, napisy, rozdziały, opisy, wyszukiwanie i B-roll.
4. **Policzone raz, nigdy więcej.** Każdy wynik (transkrypt, stemy audio, embeddingi, proxy) jest cache'owany po kluczu treści. Ponowne uruchomienie przepisu na tym samym materiale trwa sekundy.
5. **Nic nie blokuje.** Każda dłuższa operacja to job z postępem, ETA, anulowaniem i logiem. UI nigdy nie czeka na serwer.
6. **Profil klienta zamiast ustawień.** Montażysta pracuje dla wielu klientów. Każdy ma swój zestaw: styl napisów, LUFS, LUT, intro/outro, presety renderu, słownik nazw, ton opisów. Wybór klienta ustawia wszystko naraz.
7. **Lokalnie domyślnie, chmura świadomie.** Darmowe modele lokalne są ustawieniem domyślnym. Płatne API są opcją z widocznym kosztem przed uruchomieniem i miesięcznym budżetem.

### 1.3 Moduły funkcjonalne

Poniżej autorski zestaw funkcji. Przy każdej podaję, **dlaczego** daje zwrot z czasu. Gwiazdką ★ oznaczam mechanizmy nieszablonowe, których nie ma w typowych „AI clip makerach”.

#### A. Intake — pozyskanie i przygotowanie materiału

- **Uniwersalne wejście**: wklej URL (lub listę/playlistę), przeciągnij folder, wskaż kartę SD, ustaw *watch folder*. Pobieranie przez yt-dlp (z możliwością osobnej aktualizacji, bo serwisy często się zmieniają) z wyborem jakości, napisów źródłowych i miniatury.
- ★ **Ingest z YouTube „pod Resolve”**: YouTube serwuje wyższe rozdzielczości głównie jako VP9/AV1 z dźwiękiem Opus w kontenerach, z którymi Resolve bywa na bakier. Hub wybiera format świadomie: H.264/AAC w MP4, gdy jakość jest ta sama, a AV1 (dekodowany sprzętowo przez RTX 40 w Resolve Studio) przy 1440p/4K. W razie potrzeby remuxuje do MP4/MOV i konwertuje audio do AAC/PCM. Tabelę „co Resolve 21 przyjmuje bez problemu” ustalamy w Etapie 0. Przy okazji Hub zapisuje **metadane źródła**: tytuł, kanał, rozdziały, napisy autora (lepsze niż automatyczne), wykres najczęściej odtwarzanych fragmentów i komentarze z timestampami (sygnały dla Clip Radar, moduł D).
- **Karta z aparatu Sony** (ZV-E10 II): rozpoznanie struktury `PRIVATE/M4ROOT/CLIP`, odczyt metadanych z plików XML (timecode, profil obrazu, np. S-Log3), kopiowanie z weryfikacją sumy kontrolnej, automatyczne przypisanie LUT/CST z profilu klienta.
- ★ **Media Doctor**: każdy plik przechodzi diagnozę ffprobe, po której Hub wydaje werdykt „czy Resolve to dobrze zje”, a potem automatycznie naprawia problemy:
  - **VFR → CFR** (telefony, OBS, Zoom): eliminuje klasyczny rozjazd audio w Resolve.
  - Kodeki trudne do dekodowania na danej maszynie → materiał montażowy (DNxHR/ProRes) albo tylko proxy. Reguły są per profil sprzętowy. Dla RTX 4060: H.264/HEVC **4:2:2 10-bit** zawsze przez proxy/transkod (brak sprzętowego dekodowania na NVDEC tej generacji), a 4:2:0 zwykle bez zmian (dekoduje NVDEC w Resolve Studio).
  - Brakujący timecode, dziwne kanały audio (mono na lewym kanale), niestandardowe fps.
- **Proxy poza Resolve**: generowanie proxy w tle (DNxHR LB / ProRes Proxy na CPU albo H.264/HEVC przez **NVENC**, kilka razy szybciej), a następnie **podpięcie ich przez API** (`LinkProxyMedia`). Resolve nie musi nic generować, a montaż rusza od razu. Kodowanie NVENC korzysta z osobnego układu w GPU i prawie nie zabiera VRAM ani mocy CUDA, więc może działać nawet w trybie „Montuję”.
- **Synchronizacja audio**: wywołanie natywnego `AutoSyncAudio` Resolve albo własna korelacja przebiegów (gdy trzeba zsynchronizować wiele kamer i rekorder bez timecode'u).
- **Nazewnictwo i struktura**: szablon nazw per klient (`{data}_{klient}_{projekt}_{kamera}_{nr}`), struktura folderów projektu, deduplikacja (hash), metadane trafiające do Resolve jako metadane klipu.

**Zwrot:** 20–60 minut dziennie na czynnościach, które są w 100% mechaniczne, plus zero „magicznych” rozjazdów audio.

#### B. Transkrypt-kręgosłup

- Transkrypcja z **czasem na poziomie słowa**: faster-whisper large-v3/turbo plus wyrównanie wymuszone polskim modelem wav2vec2. Opcjonalnie diaryzacja mówców (pyannote) oraz dostawcy chmurowi (Deepgram/AssemblyAI/OpenAI) jako fallback lub wybór jakościowy.
- **Słownik klienta** (nazwiska, marki, żargon) wstrzykiwany jako podpowiedź do modelu, a po transkrypcji korekta LLM z tym słownikiem, z diffem do akceptacji.
- ★ **Wykrywanie „yyy/eee” mimo że Whisper je ukrywa**: Whisper ma tendencję do pomijania wypełniaczy. Hub porównuje aktywność mowy (VAD + energia) z wyrównanymi słowami. Fragment, w którym „ktoś mówi, a słów nie ma”, to niemal zawsze wypełniacz albo zająknięcie. Działa to dla polskiego bez specjalnych modeli.
- **Edytor transkryptu** zsynchronizowany z odtwarzaczem: klik w słowo przenosi do kadru, J/K/L, wyszukiwanie, zaznaczanie zakresów, mówcy w kolorach.

**Zwrot:** transkrypt sam w sobie oszczędza godziny odsłuchu, a każdy kolejny moduł korzysta z niego za darmo.

#### C. Rough Cut Engine — wstępny montaż z transkryptu

- Automatyczne usuwanie: **ciszy** (progi per klient, z zostawianiem „oddechu”), **wypełniaczy**, oraz ★ **powtórzonych dubli**: gdy prowadzący powtarza zdanie, bo się pomylił, Hub wykrywa zbliżone semantycznie zdania (embeddingi + podobieństwo tekstu) i zostawia ostatnie, zwykle najlepsze, ujęcie.
- ★ **Montaż tekstem**: usuwasz zdania w transkrypcie, a Hub buduje z tego timeline.
- ★ **Nieniszczący, „recenzowalny” wynik w Resolve**: wycięte fragmenty nie znikają. Trafiają na wyłączoną ścieżkę lub są oznaczone markerami z kategorią („cisza 1.8 s”, „dubel #2”), więc montażysta jednym ruchem przywraca to, co AI wycięło za mocno.
- Parametry (min. długość ciszy, „oddech” na brzegach cięć, agresywność) są zapisane w profilu klienta.

**Zwrot:** dla gadających głów, podcastów i webinarów to największa pojedyncza oszczędność, często 50–70% czasu pierwszego przejścia.

#### D. Shorts Factory

- ★ **Clip Radar (hybrydowy scoring momentów)**:
  1. Tani lokalny przesiew sygnałów: energia i dynamika głosu, tempo mowy, śmiech, zmiany mówcy, „punchline'owa” struktura zdań, zmiany scen. ★ **Dla materiałów z YouTube dodatkowo sygnały widowni**: wykres najczęściej odtwarzanych fragmentów („Most replayed”, jeśli dostępny), komentarze z timestampami („3:42 hahaha”) i rozdziały autora. To darmowa, bardzo mocna wskazówka, które momenty już się sprawdziły u prawdziwych widzów.
     ★ **Livestreamy (główne źródło brata)**: zapisy streamów są długie (np. 2,7 h), zwykle bez rozdziałów, „Most replayed” i komentarzy z czasami (tak było w teście). Najmocniejszym sygnałem jest wtedy **zapis czatu na żywo** (yt-dlp pobiera go jako `live_chat`): nagłe skoki liczby wiadomości na minutę, fale reakcji („XD”, „KEKW”, „?!”, emotki), donacje i pytania widzów. Czat jest przesunięty względem obrazu o kilka–kilkanaście sekund (opóźnienie streamu), więc szczyty przesuwamy w tył i dopasowujemy do granic zdań z transkryptu.
  2. Shortlista trafia do LLM, który ocenia hook, kompletność myśli i potencjał, zwracając **ustrukturyzowany JSON** z zakresami przyciętymi do granic słów/zdań, tytułem, hookiem i uzasadnieniem.
  3. Triage: podgląd w pętli, `A`/`X`/`E`, regulacja początku/końca o słowo w lewo/prawo.
- ★ **Hook Surgery**: zaawansowana technika profesjonalistów. Najmocniejsze zdanie z końca fragmentu zostaje skopiowane na początek jako „cold open”, a potem następuje kontekst. Hub proponuje takie nieliniowe struktury i buduje je jako timeline (a nie jako wypalony plik).
- **Reframe 16:9 → 9:16**:
  - Etap 1: *statyczny kadr per segment*. Detekcja twarzy/mówcy, cięcie kadru przy zmianie mówcy. Wykonywalne w 100% przez API Resolve (właściwości Pan/Zoom/Crop klipu). Pokrywa większość podcastów i gadających głów.
  - Etap 2: *dynamiczny tracking*. Hub generuje **kompozycję Fusion z animowanym Transformem** z danych trackingu i podpina ją do klipu, więc wynik pozostaje edytowalny w Resolve.
  - Brat ma Resolve Studio, więc w Etapie 0 sprawdzamy, czy natywny **Smart Reframe** da się wywołać przez API. Jeśli tak, staje się dostawcą `reframe@1` obok naszej implementacji, a wybór zależy od jakości na jego materiale. Własny reframe zostaje dla przypadków, w których Smart Reframe się myli (np. kilka osób w kadrze, przełączanie na mówiącego wg diaryzacji).
- **Napisy dla shortów** (szczegóły w module „Captions” w sekcji 4.5): style per klient, podświetlanie słowo po słowie, emoji/akcenty z LLM (opcjonalnie), ★ **podgląd stref bezpiecznych** TikTok/Reels/Shorts (gdzie interfejs platformy zasłania napisy).
- **Jeden master, wiele formatów**: z jednego wyboru momentu powstają timeline'y 9:16, 1:1 i 4:5 w Resolve.
- ★ **Szablony układów 9:16 dla klipowania**: wybierane automatycznie wg treści (liczba twarzy, wykryta kamerka/gra), z możliwością zmiany jednym klawiszem w Triage:
  - *Twarz*: kadr na mówiącego, przełączany wg diaryzacji,
  - *Split*: dwie osoby góra/dół (podcasty, wywiady),
  - *Kamerka + gra/ekran*: facecam u góry, gameplay/ekran na dole (streamy, tutoriale),
  - *Dopasuj z rozmytym tłem*: cały kadr 16:9 na rozmytym tle (gdy nie da się przyciąć).

  Każdy układ to szablon timeline'u w Resolve (ścieżki, pozycje, maski) wypełniany przez Bridge.
- ★ **Masowa kolejka shortów**: wklejasz 10 linków wieczorem. W nocy Hub pobiera, transkrybuje, wyszukuje momenty i przygotowuje układy, a rano w Inbox czeka np. 60 kandydatów do przeglądu w Triage. Przy profilu treści brata to główna dźwignia czasu.
- ★ **Tryb ekspresowy (świadomy wyjątek od zasady „wszystko przez Resolve”)**: proste shorty (układ + napisy, bez dodatkowej obróbki) Hub może wyrenderować sam, przez FFmpeg + NVENC z napisami jako overlay, bez otwierania Resolve. W Triage są dwa przyciski: „Renderuj ekspresowo” i „Wyślij do Resolve” (do dopracowania). Oba korzystają z tego samego dokumentu OTIO i stylu napisów, więc short wysłany ekspresowo można później otworzyć w Resolve.
- **Prawa do materiału**: klipowanie cudzych filmów tylko za zgodą (kanały klientów, programy klipowe). Profil klienta przechowuje źródła, z których wolno ciąć.

**Zwrot:** wyszukanie i zbudowanie 8–10 shortów z godzinnego odcinka skraca się z kilku godzin do przeglądu propozycji i dopracowania. Przy masowej kolejce i trybie ekspresowym czas na jeden prosty short schodzi do pojedynczych minut, głównie na decyzję.

#### E. Audio Lab

- **Analiza głośności** (EBU R128) i cele per platforma/klient (np. YouTube ~-14 LUFS, true peak ≤ -1 dBTP) jako raport plus sugestie. Ostateczny miks zostaje w Fairlight.
- **Separacja i oczyszczanie**: izolacja głosu (Demucs/DeepFilterNet lokalnie lub API typu ElevenLabs/Adobe), wynik jako osobne stemy podpięte w Resolve obok oryginału (nieniszcząco).
- ★ **Audio Doctor**: raport problemów przed montażem (clipping, przydźwięk 50 Hz, różnice poziomów między mikrofonami, cisza na kanale). Montażysta dowiaduje się o problemie, zanim zmontuje 20 minut.
- ★ **Beat markers**: detekcja bitów w muzyce, która trafia do Resolve jako markery na timeline. Cięcie do rytmu bez ręcznego tapowania.
- **Ducking muzyki**: generowany stem muzyki z wyciszeniem pod mową (sidechain w FFmpeg). API Resolve nie pozwala ustawiać automatyki głośności, więc to świadomy kompromis (patrz 4.6).

#### F. Publish Kit — tekst i metadane

- Z transkryptu i profilu klienta: warianty tytułów (A/B), opis, tagi, przypięty komentarz, hooki do shortów, teksty na miniaturę, posty do social mediów.
- ★ **Rozdziały zgodne z FINALNYM montażem**: Hub czyta gotowy timeline z Resolve i przelicza czasy słów z materiału źródłowego na czas osi (patrz 4.5 „Edit-aware remap”). Timestampy rozdziałów są poprawne po ręcznych zmianach montażysty, bez ponownej transkrypcji.
- ★ **Kandydaci na miniaturę z gradowanego materiału**: Hub prosi Resolve o stille z finalnej osi (z korekcją barwną) i wybiera klatki z ostrą twarzą, otwartymi oczami i wyraźną ekspresją.
- **Brand Voice**: profil klienta definiuje ton, zakazane słowa, CTA i język. Hub uczy się z wcześniej zaakceptowanych tekstów (few-shot, patrz moduł L).

#### G. Deliver & QC

- **Orkiestracja renderu**: wszystkie wersje (16:9 4K, shortsy 9:16, wersja bez muzyki dla klienta…) dodawane do kolejki renderu Resolve przez API z presetów klienta. Hub monitoruje postęp.
- ★ **QC po renderze** (automatycznie): czarne i „flash” klatki, cisza, LUFS/true peak gotowego pliku, długość vs limity platform, zgodność rozdzielczości/fps, nazwa pliku wg szablonu klienta. Raport „zielony/czerwony” przed wysłaniem.
- **Wysyłka**: Google Drive / folder klienta / YouTube (szkic prywatny z metadanymi z Publish Kit) jako wtyczki, które można dodać później.

#### H. Footage Brain — pamięć całego archiwum

- ★ **Wyszukiwanie semantyczne po wszystkich projektach**: po treści wypowiedzi (transkrypty, FTS + embeddingi) i po obrazie (embeddingi klatek kluczowych SigLIP/CLIP). Zapytanie „ujęcia plaży o zachodzie słońca” albo „moment, gdzie mówi o cenach” zwraca wyniki z miniaturą i in/out.
- Jeden klawisz: **„Wyślij do Resolve”**. Klip trafia do Media Pool z ustawionym in/out jako subclip.
- ★ **Asystent B-roll**: dla każdego zdania w timeline Hub proponuje B-roll z własnego archiwum, a potem ze stocków (Pexels/Pixabay za darmo, płatne jako wtyczki). Po akceptacji klip ląduje na V2 we właściwym miejscu osi.

**Zwrot:** rośnie z czasem. Im więcej projektów przejdzie przez Hub, tym cenniejsze archiwum.

#### I. Profile klientów (Brand Kits)

Jeden obiekt na klienta: struktura folderów, szablon nazw, szablon projektu Resolve (`.drp`), ustawienia timeline'u, LUT-y, presety renderu, cele LUFS, styl napisów, słownik, Brand Voice, domyślne przepisy, miejsce dostarczenia. **To on eliminuje setki drobnych kliknięć tygodniowo.**

#### J. Przepisy (Recipes) i automatyzacje

- Przepis to deklaratywny graf kroków (DAG) złożony z możliwości wtyczek, np. „Odcinek podcastu”: ingest → CFR → sync → transkrypt → rough cut → timeline w Resolve → kandydaci na shorty → Publish Kit.
- Uruchamiany ręcznie, z menu kontekstowego, przez wrzucenie folderu na klienta, z *watch folder* albo z triggera („po zakończeniu renderu → QC → upload”).
- Częściowe ponowne uruchomienie („od kroku X”), retry, cache wyników kroków.
- ★ **Tryb nocny**: ciężkie zadania GPU kolejkowane na czas, gdy komputer jest wolny (patrz 2.6).

#### K. Feedback → markery

- ★ Klient przysyła maila lub wiadomość („0:45 wytnij to, 1:20 za cicho, logo większe na końcu”). Montażysta wkleja tekst, LLM parsuje go do listy poprawek z czasami, a Hub **wstawia je jako markery z notatkami na właściwej osi w Resolve** (z uwzględnieniem offsetu startu timeline'u). Później, opcjonalnie, import komentarzy z Frame.io itp.

**Zwrot:** mały wysiłek implementacyjny, duża codzienna ulga, zero pomyłek w przeliczaniu czasów.

#### L. Pętla uczenia (Taste Profile)

- ★ Hub zapisuje decyzje montażysty: zaakceptowane/odrzucone shorty, poprawione tytuły, oraz **różnicę między rough cutem AI a finalnym timeline'em** (odczytanym z Resolve). Z tego:
  - automatycznie kalibruje parametry (np. „zawsze wydłuża pauzy o ~0.2 s” → zmiana „oddechu” w profilu klienta),
  - buduje przykłady few-shot dla LLM per klient („takie hooki akceptuje, takie odrzuca”).
- Bez trenowania modeli. To po prostu dane i prompty, więc jest tanie i przejrzyste.

#### M. Formaty, animowane napisy i grafiki ★ (największy ból brata wg ankiety)

Brat: *„najbardziej męczy szukanie grafik, tworzenie grafik, animacja napisów, animacja grafik”* oraz *„głównie montuję rolki w tym samym stylu, dużo formatów się powtarza”*. Napisy słowo po słowie robi już natywnym auto-caption w Resolve, więc problemem nie jest transkrypcja, tylko **animacja i oprawa**.

- ★ **Szablony formatów (per klient)**: format to nazwany, powtarzalny przepis na rolkę, np. „Klient A – rolka z livestreamu”. Zawiera szablon timeline'u (ścieżki, układ 9:16, intro/outro, muzykę/ducking), styl animowanych napisów, zestaw grafik i reguły ich wstawiania, preset renderu i miejsce dostawy. Wybór formatu + materiał to gotowy timeline w Resolve. Formaty są wersjonowane i można je „nagrać” z istniejącej, ręcznie zrobionej rolki (Hub odczytuje oś przez API i proponuje szablon).
- ★ **Animowane napisy jako Text+/makro Fusion**: Hub instaluje w Resolve makra napisów per klient (pop-in, podświetlenie aktywnego słowa, skala/odbicie, akcent kolorem na słowach kluczowych) i wstawia je przez API z czasami słów (pomiar: ~67 ms na napis, 200 napisów ≈ 15 s). Źródłem czasów może być nasz transkrypt **albo natywne napisy z Resolve** (do sprawdzenia, czy API pozwala je odczytać). Każdy napis zostaje edytowalny w Resolve, a poprawki tekstu robi się w Hub i odświeża jednym kliknięciem.
- ★ **Biblioteka grafik z wyszukiwaniem**: lokalna, przeszukiwalna po polsku i angielsku biblioteka ikon, naklejek, strzałek, podkreśleń i animowanych elementów: zestawy na wolnych licencjach (np. ikony SVG), zasoby klientów (logo, kolory, fonty) i własne grafiki brata. Indeks semantyczny (embeddingi tekst↔obraz), więc zapytanie „pieniądze”, „uwaga” albo „telefon” od razu pokazuje pasujące elementy.
- ★ **Propozycje grafik z transkryptu**: LLM czyta transkrypt rolki i proponuje, gdzie i jaka grafika pasuje (słowo-klucz → ikona → moment → animacja wejścia/wyjścia). Propozycje w Hub są fioletowe (AI, niezatwierdzone). Zaakceptowane trafiają na oś Resolve jako **edytowalne klipy Fusion/Text+** z animacją z szablonu, w kolorach klienta.
- **Generowanie brakujących grafik** (opcjonalne): prosta grafika wektorowa/ikona z opisu przez dostawcę obrazów (chmura, z kosztorysem; budżet brata 100 zł/mies., więc domyślnie wyłączone) albo lokalnie, gdy GPU jest wolne. Wynik trafia do biblioteki klienta.
- **Animacje grafik jako presety**: zestaw makr ruchu (wjazd, pop, bounce, shake, rysowanie linii) stosowanych do dowolnej grafiki. Spójny styl bez ręcznego keyframe'owania.
- Do zbadania: **szablony OGraf (HTML)** widoczne w instalacji Resolve 21. Jeśli Resolve renderuje grafiki HTML, to łatwiejszy sposób na animowane elementy (CSS/JS) niż makra Fusion, a Hub mógłby je generować.

**Zwrot:** przy 20–30 rolkach tygodniowo nawet 10 minut oszczędności na oprawie jednej rolki to 3–5 godzin tygodniowo.

### 1.4 Priorytety wg zwrotu z czasu

| Moduł | Oszczędność / tydzień (szacunek) | Trudność | Kolejność |
|---|---|---|---|
| Intake (YouTube/livestreamy, karta Sony) + Media Doctor + proxy + menedżer miejsca | wysoka, codzienna | niska–średnia | 1 |
| Transkrypt-kręgosłup | wysoka (fundament reszty) | średnia | 2 |
| **Formaty + animowane napisy + grafiki (M)** | **najwyższa: wskazana w ankiecie jako największy ból**, 20–30 rolek/tydz. w powtarzalnym stylu | wysoka | 3 |
| Clip Radar dla livestreamów + masowa kolejka (D) | wysoka (szukanie momentów w 2–3 h streamach) | wysoka | 4 |
| Rough Cut Engine | średnia (własne klipy są krótkie, 2–3 min) | średnia | 5 |
| Publish Kit + Deliver/QC (w tym wysyłka na Google Drive) | średnia | średnia | 6 |
| Feedback → markery | średnia, bardzo tania | niska | 6 (przy okazji) |
| Footage Brain + B-roll | rośnie z czasem | wysoka | 7 |
| Pętla uczenia | rośnie z czasem | średnia | 8 |

Kolejność ustawiona wg ankiety z Etapu 0 (2026-12-06): 3 klientów, 20–30 rolek tygodniowo z livestreamów i własnych krótkich klipów, największy ból to grafiki i animacja napisów.

### 1.5 Czego świadomie NIE robimy

- **Własnego edytora timeline'u / NLE.** Resolve robi to lepiej. Hub ma tylko lekkie podglądy i triage.
- **Dublowania funkcji, które Resolve Studio robi natywnie dobrze** (np. Smart Reframe, natywna transkrypcja, Voice Isolation). Brat ma Studio, więc to realna oszczędność pracy. Bridge wykrywa wersję i może **wywołać** natywną funkcję przez API zamiast ją reimplementować. Tam, gdzie API nie sięga, Hub przygotowuje wszystko i prowadzi montażystę do jednego kliknięcia w Resolve. Własną implementację piszemy tam, gdzie daje przewagę: polski, słowniki, word-level timing, praca między projektami, LLM, automatyzacja, przetwarzanie w nocy bez otwartego Resolve.
- **Kolorkorekcji „AI”.** Najwyżej stosujemy LUT-y/DRX z profilu klienta.
- **Pobierania treści bez praw.** Ingest z sieci służy materiałom, do których montażysta/klient ma prawa.

---

## 2. Stos technologiczny

### 2.1 Widok ogólny

```mermaid
flowchart LR
  subgraph Desktop["Tauri 2 (okno, tray, skróty, powiadomienia)"]
    UI["React + TS UI"]
  end
  subgraph Core["Rdzeń — Python 3.12 / FastAPI (127.0.0.1)"]
    API["REST + WebSocket"]
    EVT["Event Bus"]
    JOB["Job Engine (DAG, zasoby, cache)"]
    REG["Plugin Registry + Capability Router"]
    SEC["API Center (keyring, koszty, budżety)"]
    DB[("SQLite WAL\nFTS5 + sqlite-vec")]
  end
  subgraph Workers["Procesy robocze (izolowane)"]
    W1["Wtyczka: transkrypcja\n(venv: torch+CUDA)"]
    W2["Wtyczka: audio stems\n(venv)"]
    W3["Wtyczka: skrypt / exe"]
    W4["Wtyczka: HTTP / chmura"]
    RB["Resolve Bridge\n(osobny proces)"]
  end
  FS[("Dysk: projekty, proxy,\nartefakty, modele")]
  RES["DaVinci Resolve"]

  UI <-->|HTTP + WS| API
  API --- EVT --- JOB --- REG
  JOB --> DB
  REG <-->|JSON-RPC stdio| W1 & W2 & W3 & W4
  REG <-->|JSON-RPC| RB
  RB <-->|Scripting API / pliki / most w Resolve| RES
  W1 & W2 & W3 --> FS
  RES --> FS
```

### 2.2 Wybory i uzasadnienia

| Warstwa | Wybór | Dlaczego | Odrzucone alternatywy |
|---|---|---|---|
| Rdzeń | **Python 3.12, FastAPI, asyncio, Pydantic v2** | Cały ekosystem audio/wideo/AI oraz **API skryptowe Resolve są w Pythonie**. FastAPI daje OpenAPI za darmo, z którego generujemy typy dla UI. | Node/Go/Rust: trzeba by i tak wołać Pythona do AI i Resolve, czyli dwa ekosystemy bez zysku. |
| Powłoka | **Tauri 2** | Natywne okno na WebView2 (Chromium na Windows), mały instalator, tray, globalne skróty, powiadomienia, auto-updater, uruchamianie rdzenia jako *sidecar*. | Electron: działa, ale ciężki (osobny Chromium, ~150 MB+). PySide/Qt: trudniej o nowoczesny, gęsty UI i szybkie iteracje designu. |
| UI | **React 19 + TypeScript + Vite**, Tailwind, Radix/shadcn, TanStack Query/Router/Virtual, Zustand | Dojrzały ekosystem komponentów, wirtualizacja dużych list (transkrypt 10k+ słów), łatwy dark design system. | Svelte/Solid: świetne, ale mniejszy ekosystem gotowych, dostępnych komponentów. |
| Komunikacja UI↔rdzeń | REST (komendy, zapytania) + **WebSocket** (zdarzenia, postęp, logi) | Postęp jobów w czasie rzeczywistym. UI może się zamknąć, a joby lecą dalej w rdzeniu. | gRPC: zbędna złożoność lokalnie. |
| Kontrakt API | OpenAPI → `openapi-typescript` | Jedno źródło prawdy (modele Pydantic) dla typów w TS. | Ręczne typy po obu stronach. |
| Baza | **SQLite (WAL)** + SQLAlchemy 2 + Alembic, **FTS5** (pełnotekstowe po transkryptach), **sqlite-vec** (wektory) | Jeden plik, zero administracji, wystarczająco szybka dla jednego stanowiska, transakcje, łatwy backup. | Postgres/Redis: serwery do utrzymania u brata. LanceDB: opcja, jeśli sqlite-vec nie wystarczy przy dużym archiwum obrazu. |
| Kolejka/joby | **Własny lekki Job Engine na SQLite** | Potrzebujemy rzeczy, których gotowce nie mają naraz: harmonogram świadomy VRAM/GPU, priorytety, pauza w trakcie pracy Resolve, DAG z cache kroków, anulowanie, postęp strumieniowany. To kilkaset linii. | Celery (wymaga brokera), Huey/Dramatiq (brak scheduling'u zasobów i DAG). |
| Media | **FFmpeg/ffprobe** (statyczny build dołączony do instalki), **PyAV** (precyzyjny dostęp do klatek), **audiowaveform** (peaki), **PySceneDetect** | Standard branżowy. Wywołania zawsze jako lista argumentów, postęp z `-progress pipe:1`. | — |
| Pobieranie | **yt-dlp** (jako osobno aktualizowana wtyczka) | Najlepsze pokrycie serwisów. Musi być aktualizowany niezależnie od aplikacji. | — |
| Timeline | **OpenTimelineIO (OTIO)** jako wewnętrzny model + eksport do FCPXML/EDL/OTIO + budowanie przez API | Standard ASWF, Resolve importuje/eksportuje OTIO i FCPXML. Matematyka czasu (`RationalTime`) eliminuje błędy przy 23.976/29.97. | Własny format osi: wymyślanie koła na nowo. |
| AI lokalnie | faster-whisper (CTranslate2), wav2vec2-PL (wyrównanie), pyannote (diaryzacja), Silero VAD, Demucs / DeepFilterNet, MediaPipe / YOLO (twarze), SigLIP (embeddingi obrazu), sentence-transformers wielojęzyczne, **Ollama / LM Studio** (lokalne LLM) | Darmowe, działają offline, dobra jakość dla polskiego (Whisper large-v3). | — |
| AI w chmurze | Za warstwą Capability (patrz 3.6): **Claude** (Anthropic SDK; domyślnie `claude-opus-5-5`, model ustawialny per zadanie), OpenAI, Gemini, Deepgram/AssemblyAI, ElevenLabs, stocki | Wymienność. Żadna funkcja nie zależy od jednego dostawcy. | Twarde wpięcie jednego API. |
| Sekrety | **`keyring` → Windows Credential Manager (DPAPI)** | Klucze zaszyfrowane per użytkownik systemu, nigdy w bazie ani w logach. | `.env` / plaintext w SQLite. |
| Pakiety Python | **uv** | Błyskawiczne tworzenie venvów per wtyczka, lockfile'e, uruchamianie skryptów z metadanymi PEP 723. Klucz do izolacji zależności. | pip/conda: wolne, konflikty. |
| Pakiety JS | **pnpm** | Szybki, monorepo-friendly. | — |
| Logi | **structlog** (JSON) per job + widok w UI | Diagnostyka zdalna („Eksportuj paczkę diagnostyczną”). | — |

### 2.3 Model procesów

- **`studioflow-core`** to jeden proces Pythona (FastAPI na `127.0.0.1:<losowy port>`, token sesyjny). Startowany przez Tauri jako sidecar albo (opcjonalnie) przy logowaniu do systemu. **Zamknięcie okna nie zatrzymuje jobów** (tray pokazuje postęp).
- **Procesy robocze wtyczek** to osobne procesy (każdy we własnym venv), komunikujące się przez **JSON-RPC 2.0 po stdio**. Duże dane nigdy nie płyną przez pipe, tylko **ścieżki do artefaktów na dysku**. Crash CUDA w wtyczce nie kładzie rdzenia.
- **Ciepłe workery**: proces z modelem (np. Whisper large-v3 w VRAM) żyje między jobami i jest zwalniany po czasie bezczynności lub gdy VRAM jest potrzebny Resolve. Eliminuje to sekundy ładowania modeli przy każdym zadaniu.
- **Resolve Bridge** to osobny proces z interpreterem zgodnym z `fusionscript`. Wywołania API Resolve są blokujące i potrafią zawisnąć (np. gdy w Resolve jest otwarte okno modalne), dlatego mają timeouty i watchdog.

### 2.4 Dane, artefakty i cache

**Model pojęciowy:**

```
Workspace
 └─ Client (profil/brand kit)
     └─ Project
         ├─ Asset (plik źródłowy: wideo/audio/obraz; fingerprint)
         │   └─ Artifact (wynik pochodny: proxy, audio 16 kHz, transkrypt, stemy,
         │                embeddingi, klatki, napisy, kandydaci na shorty…)
         ├─ Timeline (OTIO; wersje; powiązanie z timeline'em w Resolve)
         ├─ Job / JobRun (DAG kroków, status, log, koszt)
         └─ Deliverable (render + raport QC + metadane publikacji)
```

- **Artefakty są niezmienne i typowane** (`Transcript@1`, `CaptionTrack@1`, `ClipCandidates@1`, `AudioStem@1`, `Timeline@1`…). Wtyczki deklarują typy wejść i wyjść, dzięki czemu UI wie, co można uruchomić na czym, a przepisy łączą się automatycznie.
- **Cache adresowany treścią**: `klucz = hash(fingerprint wejść + id wtyczki + wersja wtyczki + parametry)`. Fingerprint pliku to rozmiar + mtime + xxhash z pierwszych/ostatnich MB, więc działa szybko nawet przy 100 GB materiału. Trafienie w cache oznacza wynik natychmiast.
- **Układ na dysku** (konfigurowalny per klient):

```
D:\Projekty\<Klient>\<Projekt>\
  00_INGEST\        oryginały (nietykalne)
  01_MEZZ\          pliki po Media Doctor (CFR/transkod)
  02_PROXY\
  03_AUDIO\         stemy, czyste ścieżki
  04_GFX\           napisy, kompozycje Fusion, overlaye
  05_EXPORT\        FCPXML/OTIO/SRT
  06_RENDER\        rendery + raporty QC
  .studioflow\      cache artefaktów, miniatury, peaki, manifest projektu
```

- Dane aplikacji (baza, konfiguracja, logi): `%LOCALAPPDATA%\StudioFlow\`. Modele AI w osobnym, wskazywalnym katalogu (duże), z menedżerem miejsca i polityką czyszczenia (LRU, limit GB).
- **Windows i polskie znaki**: wszystkie ścieżki obsługiwane jako `pathlib`/Unicode, wsparcie dla długich ścieżek, testy na nazwach typu `Wywiad_Łódź_ąęśćż.mov`.

### 2.5 Job Engine

- Job = DAG kroków. Krok = wywołanie **możliwości** (capability) z parametrami. Router wybiera dostawcę (patrz 3.6).
- Stany: `queued → waiting_resources → running → (succeeded | failed | cancelled | paused)`. Wszystko trwałe w SQLite, więc restart aplikacji nie gubi kolejki.
- Każdy krok raportuje `progress (0–1)`, komunikat, ETA i log. Rdzeń publikuje to na Event Bus, a UI widzi to przez WebSocket (z throttlingiem do ~10 Hz).
- Anulowanie kooperacyjne (token anulowania w SDK) plus twarde zabicie procesu po timeoucie.
- Retry z backoffem dla API chmurowych, **fallback do innego dostawcy** zgodnie z polityką.
- Częściowe uruchomienia: „przelicz od kroku X” korzysta z cache dla poprzednich kroków.

### 2.6 Harmonogram świadomy zasobów i współistnienie z Resolve ★

Resolve też potrzebuje GPU. Jeśli Whisper i Demucs zajmą VRAM w trakcie montażu, playback w Resolve zacznie się dławić. Dlatego:

- Każda wtyczka deklaruje zapotrzebowanie (`gpu_vram_gb`, `cpu_threads`, `io_heavy`, `network`). Scheduler pilnuje budżetów (NVML do odczytu VRAM/obciążenia).
- **Tryby pracy** przełączane jednym kliknięciem lub automatycznie:
  - *Montuję*: Hub wykrywa aktywność Resolve (playback/render przez API, obciążenie GPU). Ciężkie joby GPU są wstrzymywane lub przenoszone na CPU, a lekkie (API, ffprobe) idą dalej.
  - *Pełna moc*: wszystko równolegle.
  - *Noc*: kolejka ciężkich zadań startuje o ustalonej godzinie lub przy bezczynności. Na rano wszystko jest gotowe (powiadomienie + podsumowanie).
- Render w Resolve ma najwyższy priorytet: Hub nie startuje ciężkich jobów GPU, gdy Resolve renderuje.

**Profil sprzętowy „RTX 4060 / 8 GB”** (domyślny dla brata). Zużycie Resolve zmierzone w Etapie 0 (16,5 min montażu), wartości modeli orientacyjne:

| Model / zadanie | VRAM (ok.) | Zasada |
|---|---|---|
| faster-whisper `large-v3-turbo`, `int8_float16` | ~2 GB | domyślny ASR; `large-v3` (~3 GB) jako opcja „jakość” |
| Wyrównanie wav2vec2-PL | ~1–1,5 GB | sekwencyjnie po ASR, w tym samym workerze |
| pyannote (diaryzacja) | ~1–2 GB | sekwencyjnie |
| Demucs / separacja głosu | ~2–4 GB | przetwarzanie w segmentach; preferowany tryb nocny |
| SigLIP (embeddingi klatek) | ~1 GB | indeksowanie archiwum w nocy |
| Lokalny LLM 7–8B Q4 (Ollama) | ~5–6 GB | **tylko gdy Resolve nie używa GPU**; domyślnie LLM w chmurze |
| Resolve Studio przy montażu (pomiar) | **4,4–7,1 GB** (mediana 4,9) | ma pierwszeństwo; wolnego VRAM bywa tylko 1,1 GB |

- **Budżet VRAM dla Hub (po pomiarze)**: w trybie *Montuję* budżet GPU wynosi **0**. Zadania AI idą na CPU (20 rdzeni, przy montażu średnio 14% zajętości), do chmury albo czekają. Model na GPU startuje tylko wtedy, gdy NVML pokazuje ≥ 2× jego zapotrzebowania wolne przez ≥ 60 s i Resolve jest bezczynny (bez playbacku i renderu). *Pełna moc* (Resolve zamknięty) i *Noc*: ~7 GB, ale wciąż jeden ciężki model naraz.
- **Budżet RAM**: Resolve zajmuje do 10 GB, a wolne minimum to 7,4 GB, więc Hub przy montażu mieści się w ok. 4 GB (modele CPU kwantyzowane, jeden naraz).
- **Budżet dysku**: Hub pilnuje wolnego miejsca (ostrzeżenie < 50 GB, wstrzymanie zapisu cache/proxy < 20 GB), pokazuje, co zajmuje miejsce, i proponuje sprzątanie (proxy i podglądy można odtworzyć, a oryginałów nigdy nie rusza).
- **Ciepłe workery z krótkim czasem życia**: przy 8 GB model nie może „wisieć” w VRAM, gdy brat wraca do montażu. Hub zwalnia go natychmiast po wykryciu aktywności Resolve, a nie po bezczynności.
- **Fallback zamiast czekania**: jeśli job jest pilny, a GPU zajęte przez Resolve, Router może (za zgodą, wg polityki) wykonać go w chmurze (np. ASR) albo na CPU. UI pokazuje wybór i koszt.
- **NVENC/NVDEC to osobne układy**, więc kodowanie proxy i podglądów może iść równolegle z montażem bez odbierania VRAM modelom ani Resolve (pomiar: enkoder NVIDIA przy montażu w 0% użyty, dekoder prawie nieużywany).
- **Trzy silniki wideo**: NVENC/NVDEC (RTX 4060), **Quick Sync** (Intel UHD 770, potwierdzone) i CPU. Scheduler rozdziela zadania FFmpeg między nie. Zmierzona macierz dekodowania:

  | Materiał | NVDEC | Quick Sync | CPU |
  |---|---|---|---|
  | H.264 / HEVC 4:2:0 (YouTube, telefony) | ✅ | ✅ | ✅ |
  | **H.264 4:2:2 10-bit** (XAVC S z ZV-E10 II) | ❌ | ❌ | ✅ (4K: 3,4× RT) |
  | HEVC 4:2:2 10-bit (XAVC HS) | ❌ | ✅ | ✅ |
  | AV1 / VP9 (YouTube) | ✅ (Ada) | ✅ | ✅ |

  Kodowanie 1080p: NVENC ~350 kl./s (H.264/HEVC/AV1), QSV 98–146 kl./s (bez AV1), x264 veryfast ~420 kl./s. NVENC wymaga 4:2:0/4:4:4, więc dla źródeł 4:2:2 wtyczka zawsze wymusza `-pix_fmt`. W trybie ekspresowym kilka shortów renderuje się równolegle na NVENC i QSV.
- **CPU i RAM** (i7-14700, 32 GB): w trybie *Montuję* Hub ogranicza się do rdzeni E (efektywnych) i ok. 4 GB RAM (pomiar: Resolve do 10 GB, wolne min. 7,4 GB), żeby Resolve miał rdzenie P i pamięć. W trybach *Pełna moc*/*Noc* limity rosną. CPU-fallback transkrypcji (`large-v3-turbo` int8 na CPU) jest wolniejszy niż GPU, ale wystarczający, żeby zadanie nie czekało, gdy brat montuje. Realną szybkość mierzymy w Etapie 0b (pierwszy test Whispera nie dał wyników).

### 2.7 Dystrybucja, aktualizacje, diagnostyka

- Instalator Tauri (NSIS/MSI) zawiera: UI, przenośny Python (`python-build-standalone`), `uv`, FFmpeg/ffprobe, skrypty mostu Resolve. Modele AI pobierane na żądanie z postępem (menedżer modeli).
- **Auto-update** przez updater Tauri (prywatne releasy). Brat dostaje poprawki bez kombinowania. yt-dlp ma osobny, szybszy kanał aktualizacji.
- **Pierwsze uruchomienie (onboarding)**: wykrycie GPU/CUDA, wersji i edycji Resolve, ustawienia zewnętrznego skryptowania, wolnego miejsca. Hub proponuje profil sprzętowy i instaluje most do Resolve.
- **„Eksportuj paczkę diagnostyczną”**: logi, konfiguracja i wersje (bez sekretów) do przesłania developerowi.

---

## 3. Architektura wtyczek (filar 1)

### 3.1 Pojęcia

| Pojęcie | Znaczenie | Przykład |
|---|---|---|
| **Capability** (możliwość) | Abstrakcyjna, wersjonowana umowa: co robi, jakie typy przyjmuje i zwraca | `transcribe`, `separate_audio`, `llm.generate`, `llm.structured`, `stock.search`, `detect.faces`, `media.transcode`, `publish.upload` |
| **Provider** (dostawca) | Konkretna implementacja możliwości w ramach wtyczki | `faster-whisper (lokalnie)`, `deepgram (chmura)` dla `transcribe` |
| **Plugin** (wtyczka) | Paczka dostarczająca dostawców, akcje UI, kroki przepisów, typy artefaktów | `sf.transcribe.whisper` |
| **Artifact type** | Typowany wynik z wersją schematu | `Transcript@1` |
| **Recipe** (przepis) | DAG kroków na możliwościach | „Odcinek podcastu” |
| **Action** | Jednorazowa akcja widoczna w UI / palecie komend | „Wyślij zaznaczone do Resolve” |
| **Trigger** | Zdarzenie uruchamiające przepis | `asset.ingested`, `resolve.render.finished`, `watch_folder` |

**Najważniejsza zasada:** funkcje i przepisy wołają **możliwości**, nigdy konkretne wtyczki. Dodanie nowego dostawcy (np. lepszego modelu ASR za rok) nie wymaga zmian w żadnym innym miejscu.

### 3.2 Runtime'y wtyczek

| Runtime | Do czego | Izolacja | Wysiłek autora |
|---|---|---|---|
| `python-inproc` | Lekkie wtyczki bez ciężkich zależności (logika, API HTTP przez wspólnego klienta) | Brak (ten sam proces co rdzeń) | Minimalny |
| `python-isolated` | Wszystko z torch/CUDA/ciężkimi bibliotekami | **Własny venv tworzony przez `uv`** + osobny proces (JSON-RPC stdio) | Mały (manifest + requirements) |
| `exec` | Dowolny program/skrypt: `.exe`, `.ps1`, `.bat`, Node, binarka CLI | Osobny proces; argumenty z szablonu w manifeście, postęp przez prosty protokół na stdout | Bardzo mały |
| `http` | Zewnętrzne usługi/API opisane deklaratywnie (endpoint, auth, mapowanie pól) lub serwer MCP | Brak kodu lokalnego | Bardzo mały |

Izolowane venvy rozwiązują największy praktyczny problem lokalnych narzędzi AI: **piekło zależności** (różne wersje torch/CUDA dla WhisperX, Demucs, pyannote). Każda wtyczka ma swój świat, a `uv` tworzy go w sekundy z cache.

### 3.3 Manifest wtyczki (`plugin.toml`)

```toml
[plugin]
id          = "sf.transcribe.whisper"
name        = "Transkrypcja — faster-whisper (lokalnie)"
version     = "1.2.0"
sdk         = ">=1.0,<2.0"           # zgodność z SDK rdzenia
runtime     = "python-isolated"
entry       = "whisper_plugin:WhisperPlugin"

[runtime.python]
python       = "3.12"
requirements = "requirements.lock"    # generowane przez uv
gpu_extras   = ["cuda12"]             # instalowane, gdy wykryto NVIDIA

[[provides]]
capability = "transcribe@1"
inputs     = { media = ["Video", "Audio"] }
outputs    = { transcript = "Transcript@1" }
locality   = "local"                  # local | cloud
cost       = { model = "free" }
resources  = { gpu_vram_gb = 2.5, cpu_fallback = true, warm = true }

[settings]                             # schemat → automatyczny formularz w UI
model    = { type = "enum", values = ["large-v3", "large-v3-turbo", "medium"], default = "large-v3-turbo", label = "Model" }
language = { type = "string", default = "pl", label = "Język" }
diarize  = { type = "bool", default = false, label = "Rozpoznawaj mówców" }

[secrets]
# np. hf_token = { label = "Token Hugging Face (dla diaryzacji)", required_for = ["diarize"] }

[[actions]]
id    = "retranscribe-selection"
label = "Przetranskrybuj zaznaczenie"
on    = "TimeRange"                   # pojawia się w menu kontekstowym zakresu
```

### 3.4 SDK (`studioflow_sdk`) — jak wygląda wtyczka

```python
from studioflow_sdk import Plugin, capability, Context
from studioflow_sdk.types import MediaRef, Transcript

class WhisperPlugin(Plugin):
    def warmup(self, ctx: Context) -> None:
        self.model = load_model(ctx.settings.model, device=ctx.device())  # ciepły worker

    @capability("transcribe@1")
    async def transcribe(self, ctx: Context, media: MediaRef) -> Transcript:
        audio = await ctx.media.audio_16k(media)            # współdzielony, cache'owany artefakt
        duration = await ctx.media.duration(media)
        words = []
        for seg in self.model.transcribe(audio, language=ctx.settings.language):
            ctx.check_cancelled()
            ctx.progress(seg.end / duration, f"{ctx.tc(seg.end)} / {ctx.tc(duration)}")
            words.extend(seg.words)
        return Transcript.from_words(words, language=ctx.settings.language)
```

`Context` daje: postęp, logowanie, anulowanie, ustawienia, **sekrety (tylko zadeklarowane)**, katalog tymczasowy, dostęp do artefaktów i pomocników mediów (z cache), informację o urządzeniu (CUDA/CPU) i formatowanie timecode'u. Autor wtyczki nie musi znać rdzenia.

### 3.5 Najprostsza ścieżka: wtyczka w jednym pliku ★

Brat (albo ktokolwiek) wrzuca jeden plik do `plugins/` i po sekundzie widzi nową akcję w UI. Metadane inline wg PEP 723 (zależności instaluje `uv`) plus blok StudioFlow:

```python
# /// script
# dependencies = ["pillow"]
# ///
# /// studioflow
# id = "brat.watermark-preview"
# name = "Dodaj znak wodny do podglądu"
# on = "Video"
# settings = { opacity = { type = "float", default = 0.3 } }
# ///
from studioflow_sdk.simple import run

@run
def main(ctx, video):
    out = ctx.output_path("preview_wm.mp4")
    ctx.ffmpeg(["-i", video.path, "-i", ctx.asset("logo.png"), "-filter_complex", "...", out])
    return out
```

Analogicznie skrypt `.ps1`/`.bat` z nagłówkiem komentarza `# studioflow: ...` staje się akcją `exec`. **To spełnia wymóg „banalnie prostego” rozszerzania.**

### 3.6 Provider Router i Centrum API (filar 3)

**Router** wybiera dostawcę dla każdej możliwości wg polityki:

- **Polityki**: `local-first` (domyślna), `quality-first`, `cheapest`, `offline` (twarde zero chmury), `fixed:<provider>`.
- Polityka ustawiana globalnie, per klient, per przepis i per krok, np. „transkrypcja lokalnie, ale opisy przez Claude”.
- **Łańcuchy fallback**: `faster-whisper → (OOM/błąd) → deepgram`.
- **Kosztorys przed uruchomieniem**: dostawcy chmurowi deklarują model kosztu (za minutę audio, za tokeny, za znak). UI pokazuje „Ten przepis: ~0,38 $ (Claude) + 0 $ (lokalnie)” przed startem.
- **Budżety**: miesięczny limit per dostawca/klient. Po przekroczeniu następuje automatyczny przełącz na lokalny odpowiednik albo pytanie.

**Centrum API (ekran w UI):**

- Lista dostawców z statusem (klucz ustawiony / działa / błąd), przyciskiem **„Testuj połączenie”**, informacją, które możliwości odblokowuje, i zużyciem/kosztem w bieżącym miesiącu.
- Dodanie klucza: wklej → test → zapis do **Windows Credential Manager**. Klucze nigdy nie trafiają do bazy, logów, paczek diagnostycznych ani do wtyczek, które ich nie zadeklarowały.
- **Menedżer modeli lokalnych**: Whisper, Demucs, modele Ollama itp. Pobieranie z postępem, rozmiar na dysku, wymagany VRAM, usuwanie.
- **Endpointy kompatybilne**: dowolny serwer zgodny z popularnymi API (LM Studio, vLLM, własny serwer) dodawany przez podanie URL, czyli runtime `http`.

**Warstwa LLM** (`llm.generate@1`, `llm.structured@1`):

- Każde zadanie tekstowe (scoring shortów, tytuły, parsowanie feedbacku) definiuje **schemat JSON wyniku**. U dostawców, którzy to wspierają, używamy natywnych *structured outputs* (u Claude: `output_config.format` / `messages.parse()`). Lokalnie (Ollama) używamy trybu JSON + walidacji Pydantic + naprawy.
- Prompty jako wersjonowane szablony w repo (nie w kodzie), z przykładami few-shot z pętli uczenia (moduł L).
- Długi, stały kontekst (profil klienta, Brand Voice, transkrypt) na początku promptu, aby wykorzystać **prompt caching** u dostawców, którzy go oferują. Daje to duże oszczędności przy wielu zapytaniach o ten sam odcinek.
- Zadania nieinteraktywne (np. nocne generowanie opisów dla całego archiwum) mogą iść przez **Batch API** (u Anthropic ok. 50% taniej).
- Wybór modelu per zadanie w ustawieniach. Domyślnie najbardziej zdolny model dostawcy (dla Claude: `claude-opus-5-5`). Tańsze modele to świadomy wybór użytkownika w Centrum API, nie decyzja kodu.

### 3.7 UI generowany z manifestu

- `settings` → formularz (pola, walidacja, domyślne wartości, podpowiedzi).
- Typ wyniku → **wbudowany „viewer” artefaktu** (transkrypt, lista kandydatów, przebieg audio, siatka klatek, raport QC). Wtyczka nie pisze UI w 95% przypadków.
- Dla zaawansowanych: opcjonalny panel jako **Web Component** dostarczany przez wtyczkę, ładowany w izolowanym kontenerze, z dostępem tylko do API Hub.

### 3.8 Cykl życia, wersjonowanie, bezpieczeństwo

- **Hot reload**: obserwacja `plugins/`. Nowa lub zmieniona wtyczka jest walidowana (manifest, zgodność SDK), środowisko budowane w tle, a rejestracja odbywa się bez restartu.
- **Wersjonowanie**: możliwości i typy artefaktów mają wersje główne (`transcribe@1`). SDK trzyma kompatybilność wstecz w obrębie wersji głównej. Rdzeń odmawia załadowania niezgodnej wtyczki z czytelnym komunikatem.
- **Zdrowie**: health-check workerów, restart po awarii, kwarantanna wtyczki, która crashuje wielokrotnie.
- **Zaufanie**: wtyczki to lokalny kod z pełnymi uprawnieniami użytkownika (jak skrypty w Resolve). UI pokazuje pochodzenie (wbudowana / lokalna / z repozytorium) i deklarowane uprawnienia (sieć, sekrety, ścieżki).
- **Wbudowane funkcje też są wtyczkami.** Rdzeń nie zawiera żadnej logiki „AI”, tylko orkiestrację. Dzięki temu architektura wtyczek jest od pierwszego dnia sprawdzona na prawdziwych zadaniach.

### 3.9 Format przepisu (`recipes/*.yaml`)

```yaml
id: podcast-episode
name: "Odcinek podcastu (2 kamery + rekorder)"
client_defaults: true                 # bierze ustawienia z profilu klienta
triggers:
  - watch_folder: "{client.ingest_dir}/podcast"
steps:
  - id: ingest
    use: media.ingest@1
  - id: doctor
    use: media.doctor@1               # CFR, transkod, raport
    needs: [ingest]
  - id: sync
    use: audio.sync@1
    needs: [doctor]
    with: { method: auto }            # natywny AutoSyncAudio Resolve lub korelacja
  - id: transcript
    use: transcribe@1
    needs: [sync]
    with: { language: pl, diarize: true }
    provider: { policy: local-first, fallback: [assemblyai] }
  - id: roughcut
    use: edit.rough_cut@1
    needs: [transcript]
    with: { remove: [silence, fillers, retakes], review_track: true }
  - id: to_resolve
    use: resolve.build_timeline@1
    needs: [roughcut]
    with: { project_template: "{client.drp}", timeline: "01_ROUGH" }
  - id: shorts
    use: shorts.find@1
    needs: [transcript]
    with: { count: 10, max_duration: 59 }
    schedule: night                   # ciężkie: odpal w trybie nocnym
```

W późniejszym etapie przepisy edytowalne wizualnie (graf w UI), ale YAML pozostaje źródłem prawdy, łatwym do wersjonowania i do wygenerowania przez LLM.

---

## 4. Integracja z DaVinci Resolve (filar 2)

### 4.1 Co daje ekosystem Resolve

1. **Scripting API (Python/Lua)**: projekty, Media Pool, biny, import mediów, tworzenie timeline'ów i dokładanie klipów z zakresami, markery z `customData`, metadane klipów, linkowanie proxy, auto-sync audio, eksport/import timeline'ów (FCPXML/EDL/OTIO/AAF…), napisy, właściwości klipów (pan/zoom/crop), kompozycje Fusion, grade (LUT/CDL/DRX), stille/galeria, kolejka renderu i presety. W nowszych wersjach dochodzą funkcje AI (np. transkrypcja, napisy z audio, detekcja cięć).
2. **Formaty wymiany**: FCPXML, OTIO, EDL, SRT, DRP (projekt), DRT (timeline), presety renderu.
3. **Fusion**: kompozycje (`.comp`/`.setting`) jako tekst, więc **generowalne programowo** (animowane napisy, reframe z keyframe'ami). Do tego makra/szablony Text+ instalowane do Resolve.
4. **Skrypty w menu Workspace → Scripts** (Utility/Comp/Edit…): uruchamiane z wnętrza Resolve, działają też w wersji darmowej.
5. **Workflow Integration Plugins**: panele HTML/JS osadzane w interfejsie Resolve.

> ✅ Brat ma **Resolve Studio**, więc pełne zewnętrzne API jest dostępne (po włączeniu *Preferences → System → General → External scripting using: Local*).
> ⚠️ Konkretne metody wciąż zależą od **wersji** Resolve. Założenia poniżej weryfikujemy w Etapie 0 z pliku `README.txt` z katalogu `Developer/Scripting` zainstalowanej wersji. Bridge ma **negocjację możliwości**: przy połączeniu wykrywa wersję/edycję i włącza tylko to, co działa.

### 4.2 Tryby połączenia (degradacja w dół, nigdy „nie działa”)

| Tryb | Jak | Kiedy | Możliwości |
|---|---|---|---|
| **A. Zewnętrzne API** — **podstawowy u brata** | Bridge (osobny proces) łączy się przez moduł `DaVinciResolveScript` / `fusionscript`; w Resolve: *External scripting using: Local* (onboarding Hub prowadzi przez to ustawienie i je sprawdza) | Resolve **Studio** ✅ | Pełne, w czasie rzeczywistym, z odczytem zwrotnym (markery-komendy, status renderu, aktywny timeline) |
| **B. Most wewnątrz Resolve** | Skrypt `StudioFlow Bridge` instalowany przez Hub do folderu skryptów Resolve. Uruchomiony z *Workspace → Scripts* łączy się z Hub (lokalny HTTP) i wykonuje kolejkę komend obiektem `resolve` dostępnym wewnątrz | Awaryjny (np. gdy zewnętrzne skryptowanie zostanie wyłączone) | Prawie pełne; wymaga kliknięcia. **Niski priorytet** przy Studio |
| **C. Wymiana plików** | Hub generuje FCPXML/OTIO/SRT/EDL/DRP do folderu `05_EXPORT` | Zawsze; też jako artefakt do archiwum i eksport do innych NLE | Timeline'y, napisy, markery (przez formaty) |
| **D. Panel w Resolve** | Workflow Integration Plugin: mini-UI Hub w oknie Resolve (joby, kandydaci na shorty, „wstaw na oś”, markery-komendy z przyciskami) | Studio ✅; zakres API panelu do weryfikacji w wersji brata | Wygoda: nie trzeba przełączać okien. Przy Studio robimy go wcześniej: Etap 3, razem z fabryką rolek |

### 4.3 Resolve Bridge — architektura

- **Osobny proces** z własnym interpreterem zgodnym z `fusionscript`. Rdzeń rozmawia z nim przez JSON-RPC, tym samym protokołem co z wtyczkami. Bridge **jest** wtyczką z możliwościami `resolve.*`.
- **Wersjonowany protokół komend**, wspólny dla trybów A i B. Przykładowe komendy:
  `project.ensure`, `project.import_template`, `bin.ensure`, `media.import`, `media.link_proxy`, `media.set_metadata`, `audio.autosync`, `timeline.build_from_otio`, `timeline.import_file`, `timeline.read` (eksport OTIO/EDL), `markers.add`, `markers.read`, `markers.sync`, `subtitles.import`, `clip.set_transform`, `fusion.apply_comp`, `still.grab_export`, `render.load_presets`, `render.enqueue`, `render.status`, `page.open`.
- **Idempotencja**: każdy obiekt tworzony przez Hub (bin, timeline, marker) dostaje identyfikator StudioFlow, w markerach w `customData` (`sf:<id>`), w klipach w metadanych. Ponowne wysłanie aktualizuje zamiast duplikować, a odczyt zwrotny wie, co jest „nasze”.
- **Odporność**: timeouty, kolejka komend z potwierdzeniami, automatyczne ponowne łączenie, wykrywanie okien modalnych (komenda nie odpowiada → komunikat „Resolve czeka na Twoją decyzję w oknie dialogowym”).
- **Status w UI**: zawsze widoczny wskaźnik (Połączono / Tryb B / Tylko pliki), wersja i edycja Resolve, aktywny projekt i timeline.

### 4.4 Wewnętrzny model osi: OTIO + „Timeline Compiler” ★

Hub nie składa timeline'ów ad hoc. Każdy rough cut, short czy wersja formatu to najpierw **dokument OTIO** (wersjonowany, z diffem, z podglądem w Hub). Następnie **Timeline Compiler** wybiera najlepszą drogę do Resolve:

- **API** (tryby A/B): dla prostych struktur (klipy z zakresami na ścieżkach, markery, właściwości transformacji). Szybkie, nie wymaga dialogów importu.
- **FCPXML/OTIO import przez API** (`ImportTimelineFromFile`): dla złożonych struktur (wiele ścieżek, luki, przejścia).
- **Wymiana plików** (tryb C) jako ostateczność.

Zaleta: jedna logika montażowa niezależna od wersji Resolve, testowalna bez Resolve (testy snapshot dokumentów OTIO), a w przyszłości eksport też do Premiere/FCP, jeśli brat dostanie takiego klienta.

### 4.5 Konkretne integracje

1. **Rusztowanie projektu z profilu klienta**: nowy projekt z szablonu `.drp` klienta (biny, ustawienia timeline'u, color management, presety renderu), struktura binów `RAW / PROXY / AUDIO / GFX / SHORTS / SF_AI`, import mediów z metadanymi (kamera, scena, mówca, słowa kluczowe), kolory klipów wg typu.
2. **Proxy z zewnątrz**: proxy wygenerowane przez Hub są podpinane do klipów (`LinkProxyMedia`), więc Resolve nie musi nic generować.
3. **Rough cut jako recenzowalny timeline**: klipy zachowane na V1/A1. Fragmenty wycięte przez AI są na wyłączonej ścieżce lub oznaczone markerami w kolorach kategorii (cisza / wypełniacz / dubel) z notatką. Przywrócenie trwa sekundę.
4. ★ **Markery jako dwukierunkowy protokół komend**: montażysta pracuje w Resolve i stawia marker z nazwą-komendą albo w umówionym kolorze:
   - `!short` (lub kolor różowy) z zakresem → Hub buduje z tego fragmentu shorta (9:16 + napisy) jako nowy timeline w binie `SHORTS`,
   - `!broll <opis>` → Hub szuka B-rolla i wstawia propozycje na V2 jako klipy z markerem do akceptacji,
   - `!fix audio` → raport Audio Doctor dla tego zakresu,
   - `!caption` → napisy dla zakresu.

   Hub odczytuje markery (na żądanie, skrótem albo cyklicznie w trybie A), wykonuje komendy, a wynik oznacza w `customData`. **Resolve staje się interfejsem Hub, a montażysta nie musi opuszczać timeline'u.**
5. ★ **Edit-aware remap** (odczyt finalnego montażu): Hub eksportuje timeline (OTIO/EDL) i mapuje każdy klip osi na zakres źródła. Słowa z transkryptu źródłowego przenoszone są na czas osi. Efekt:
   - **napisy dla finalnej wersji bez ponownej transkrypcji** (i z poprawkami słownikowymi już naniesionymi),
   - **rozdziały YouTube** zgodne z finalnym montażem,
   - dane do pętli uczenia (różnica rough cut vs final).

   Przypadki trudne (zmiany prędkości, compound/nested clips, multicam) obsługujemy stopniowo. Fallback: transkrypcja audio renderu.
6. **Napisy, 3 tryby wyjścia** (wybór w stylu klienta):
   - **Ścieżka napisów Resolve** (SRT/import): edytowalne natywnie, ograniczona stylizacja. Dobre do YouTube i CC.
   - **Natywne Text+ / szablon Fusion** ★: Hub instaluje w Resolve własny szablon napisów (makro Fusion z parametrami stylu) i wstawia instancje na ścieżkę wideo z tekstem i animacją słowo po słowie. W pełni edytowalne w Resolve. Wydajność zmierzona w Etapie 0: ~67 ms na napis (200 napisów ≈ 15 s), więc grupowanie w bloki nie jest konieczne.
   - **Overlay z kanałem alfa** (ProRes 4444/PNG seq.) renderowany przez Hub: najszybszy i najbardziej efektowny (dowolne animacje), ale edycja tekstu przez Hub, nie w Resolve.
   - Zawsze z **polską typografią**: bez wiszących jednoliterowych spójników na końcu linii („w”, „z”, „i”, „a”, „o”, „u”), łamanie wg sensu frazy, limity znaków per linia i per format.
7. **Reframe 9:16**: statyczne kadry per segment przez właściwości klipu (pan/zoom/crop); dynamiczny tracking przez wygenerowaną kompozycję Fusion z animowanym Transformem.
8. **Beat markers**: bity muzyki jako markery na osi (kolor „beat”).
9. **Feedback klienta → markery** z notatkami (moduł K).
10. **Render orkiestrowany**: import presetów renderu klienta, kolejkowanie wszystkich wersji (master + shorty), monitorowanie postępu, a po zakończeniu automatycznie QC → raport → publikacja (przepis z triggerem `resolve.render.finished`).
11. **Stille z gradowanej osi** jako kandydaci na miniaturę (moduł F).
12. **Natywne funkcje Resolve Studio jako dostawcy możliwości**: to, co API pozwala wywołać (np. natywna transkrypcja klipu, napisy z audio, detekcja cięć, auto-sync audio), trafia do Routera obok naszych implementacji. Przykład: `transcribe@1` ma dostawcę „Resolve (natywnie)” obok Whisper. Wybór per klient zależy od jakości na jego materiale. Plusy natywnych funkcji: wynik od razu w Resolve i bez obciążania naszego budżetu VRAM poza Resolve. Minusy: brak czasów słów do naszych modułów, brak słowników, działają tylko przy otwartym Resolve. Funkcje bez API (np. Magic Mask, Voice Isolation jako efekt) Hub tylko podpowiada w raporcie: „klip X: zalecane Voice Isolation”.
13. **Pakiet zasobów Resolve** w repo (`resolve/`): szablony Text+, makra Fusion, presety renderu, skrypty menu („StudioFlow → Wyślij zaznaczenie do Hub”, „Zastosuj oczekujące zmiany”, „Odczytaj markery-komendy”). Instalowane i aktualizowane przez Hub.

### 4.6 Ograniczenia API i jak je obchodzimy

| Ograniczenie | Obejście |
|---|---|
| Brak (lub bardzo ograniczona) obsługa keyframe'ów przez API (transformacje, głośność) | Statyczne wartości per segment (cięcie w punktach zmiany); animacje przez generowane kompozycje Fusion; automatyka audio jako wyrenderowany stem (ducking) |
| Zewnętrzne skryptowanie wyłączone w preferencjach lub Resolve zamknięty | Onboarding sprawdza ustawienie; komendy czekają w kolejce do połączenia; tryb B/C jako awaryjne |
| Resolve i Hub dzielą 8 GB VRAM | Harmonogram świadomy zasobów (§2.6), zwalnianie modeli przy aktywności Resolve, fallback CPU/chmura |
| Wywołania blokujące, zawieszanie przy oknach modalnych | Osobny proces Bridge, timeouty, watchdog, komunikaty w UI |
| Różnice między wersjami Resolve | Negocjacja możliwości przy połączeniu, testy kontraktowe na mocku API + ręczne e2e na realnym Resolve |
| Wstawianie wielu tytułów Fusion może być wolne | Grupowanie napisów w bloki, tryb overlay jako alternatywa, pomiar w Etapie 0 |
| Interpreter w Resolve wymaga zgodnego Pythona | Instalator Hub konfiguruje środowisko mostu; most w trybie B korzysta tylko z biblioteki standardowej |

---

## 5. UX/UI klasy Pro (filar 4)

### 5.1 Układ

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│ ◉ StudioFlow  [Klient: Kanał X ▾] [Projekt: Odc. 42 ▾]  Ctrl+K  │ Resolve ● Studio │
├──────────────┬──────────────────────────────────────────────────┬────────────────┤
│ ▣ Inbox (3)  │ Intake · Transkrypt · Rough Cut · Shorts ·        │ Inspektor      │
│ ▣ Projekty   │ Napisy · Audio · Publish · Deliver               │                │
│ ▣ Przepisy   │                                                  │ właściwości    │
│ ▣ Archiwum   │ ┌──────────────┐ ┌─────────────────────────────┐ │ zaznaczenia,   │
│ ▣ API/Modele │ │ podgląd wideo│ │ transkrypt / lista / siatka │ │ ustawienia     │
│              │ └──────────────┘ └─────────────────────────────┘ │ wtyczki,       │
│              │ ┌──────────────────────────────────────────────┐ │ koszt (chmura) │
│              │ │ przebieg audio + markery + zakresy           │ │                │
│              │ └──────────────────────────────────────────────┘ │                │
├──────────────┴──────────────────────────────────────────────────┴────────────────┤
│ ▶ Transkrypcja Odc42_camA 62% · ETA 3:12 │ ⏸ Demucs (tryb Montuję) │ GPU 41% 7/12GB │
└──────────────────────────────────────────────────────────────────────────────────┘
```

- **Inbox / Triage**: jedno miejsce na wszystko, co czeka na decyzję człowieka (kandydaci na shorty, propozycje B-roll, korekty słownikowe, raporty QC). Przegląd z klawiatury: `A` akceptuj, `X` odrzuć, `E` edytuj, `←/→` poprzedni/następny, `[`/`]` przesuń początek/koniec o słowo, `Space` odtwórz w pętli.
- **Dok zadań** zawsze widoczny (zwijany): postęp, ETA, zasoby (GPU/VRAM/CPU), pauza/anuluj/priorytet, klik → log. Do tego powiadomienia systemowe i tray.
- **Paleta komend `Ctrl+K`**: każda akcja (także z wtyczek) jest dostępna z klawiatury z wyszukiwaniem rozmytym. Ostatnie i kontekstowe akcje na górze.
- **Drag & drop wszędzie**: URL lub folder upuszczony gdziekolwiek oznacza ingest do aktywnego projektu. Upuszczony na klienta: pytanie o przepis.
- **Zero zbędnych kliknięć**: brak modali tam, gdzie wystarczy inline. Domyślne wartości z profilu klienta. „Ostatnio użyte” pamiętane per klient. Akcje masowe na zaznaczeniu.

### 5.2 Odtwarzacz i podglądy

- Lekkie **web-proxy** (H.264, gęsty GOP dla szybkiego przewijania) generowane przy ingest, odtwarzane natywnie w WebView2.
- Klawisze jak w NLE: `J/K/L`, `I/O`, `←/→` klatka, `Shift+←/→` sekunda. Timecode zawsze w fps materiału (z obsługą drop-frame).
- Paski przebiegu audio z prekomputowanych peaków, filmstrip ze sprite'ów miniatur, markery i zakresy jak w Resolve (spójny model mentalny).

### 5.3 Design system: głęboki tryb ciemny

| Token | Wartość | Użycie |
|---|---|---|
| `bg-0` | `#0B0C0E` | tło aplikacji |
| `bg-1` | `#111316` | panele |
| `bg-2` | `#171A1E` | karty, pola |
| `bg-3` | `#1F2329` | hover / uniesione |
| `border` | `#2A2F36` | podziały 1 px |
| `text-hi / mid / lo` | `#E8EAED / #A3A9B3 / #6B7280` | hierarchia tekstu |
| `accent` | `#2EC5FF` (Studio Cyan) | akcja główna, fokus, playhead |
| `ai` | `#A78BFA` (fiolet) | **wszystko zaproponowane przez AI i jeszcze niezatwierdzone** |
| `ok / warn / err` | `#3CCB7F / #F5B740 / #F0525C` | statusy, QC |

- Typografia: **Inter** (UI, 13 px bazowo, gęsto), **JetBrains Mono** z cyframi tabelarycznymi dla timecode'ów i liczb.
- Neutralne szarości bez nasycenia (nie zakłócają oceny kolorów materiału), jeden akcent, ostre i subtelne krawędzie, minimalne cienie, animacje ≤ 120 ms (tylko funkcjonalne).
- Dostępność: kontrast WCAG AA dla tekstu, pełna obsługa klawiaturą, widoczny fokus.

### 5.4 Budżety wydajności

| Metryka | Cel |
|---|---|
| Start aplikacji do interaktywnego UI | < 2 s (rdzeń może jeszcze dogrzewać workery w tle) |
| Reakcja na interakcję | < 100 ms (optimistic UI) |
| Transkrypt 2 h (~20k słów) | płynne przewijanie (wirtualizacja), wyszukiwanie < 50 ms (FTS5) |
| Aktualizacje postępu | ~10 Hz, bez zalewania UI |
| Ponowne uruchomienie przepisu na tym samym materiale | sekundy (cache) |

---

## 6. Bezpieczeństwo, niezawodność, obserwowalność

- Rdzeń nasłuchuje **tylko na 127.0.0.1**, z losowym tokenem sesji przekazywanym przez Tauri, i zablokowanym CORS. Opcjonalny tryb LAN (np. podgląd postępu z laptopa/telefonu) to świadome włączenie z parowaniem.
- Sekrety w Windows Credential Manager. Wtyczka dostaje tylko te, które zadeklarowała. Redakcja sekretów w logach.
- Wywołania procesów zawsze jako lista argumentów (brak interpolacji powłoki). Ścieżki od użytkownika walidowane.
- Oryginały w `00_INGEST` są **tylko do odczytu** dla całego systemu. Każda operacja tworzy nowy artefakt.
- Backup bazy (rotacja dzienna) i eksport/import profili klientów (przeniesienie na nowy komputer).
- Logi strukturalne per job, widoczne w UI, plus paczka diagnostyczna bez sekretów.

---

## 7. Roadmap

Rozmiary etapów: S (dni), M (1–2 tygodnie), L (kilka tygodni) przy pracy jednej osoby z Claude Code. Każdy etap kończy się **działającą, używalną wersją**, którą brat może realnie testować.

### Etap 0 — Rozpoznanie i spike'i ryzyk (S) — w większości zrobione ✅

Wyniki z 2026-12-06: [`docs/spikes.md`](docs/spikes.md). Potwierdzone: tryb A działa (Python 3.12), Text+ przez API jest szybkie, OTIO zachowuje klipy i markery, Quick Sync dekoduje tylko HEVC 4:2:2, Opus nie działa w Resolve, a Resolve zajmuje do 7,1 GB VRAM.

**Pakiet uzupełniający (Etap 0b)**: **pominięty** decyzją [ADR 0001](docs/adr/0001-pierwsza-wersja-vod-do-rolki.md). Poniższe punkty obsługujemy defensywnie w kodzie i sprawdzamy przy pierwszym użyciu u brata:

1. Whisper turbo vs large-v3 (pierwszy test przerwał się bez logu) oraz CPU `int8` jako tryb „Montuję”.
2. `LinkProxyMedia` z proxy zachowującym timecode i obrót źródła.
3. Lokalizacja dokumentacji API w v21 → tabela możliwości: natywna transkrypcja/auto-caption (czy da się ją wywołać i **odczytać** tekst z czasami), Smart Reframe, ścieżka napisów, szablony.
4. Wstawianie napisów na ścieżkę napisów (`ImportIntoTimeline` lub natywne), bo SRT przez `AppendToTimeline` nie działa.
5. **OGraf HTML Templates i Fusion Templates**: czy Resolve 21 renderuje animowane grafiki HTML i czy da się je wstawiać/parametryzować przez API.
6. Makro Fusion z animacją słowo po słowie: wstawienie 200 instancji i edycja w Resolve.
7. Zapis czatu na żywo z livestreamu (yt-dlp `live_chat`): rozmiar, czas pobrania, dopasowanie opóźnienia.
8. **Rozmowa z bratem o grafikach** (§9): 2–3 przykładowe rolki każdego klienta i nagranie ekranu z tworzenia jednej rolki od zera.

### Etap 1 — Fundament (M–L)

> **Zmiana (ADR 0001):** Etap 1 to minimalny fundament + **przepływ „VOD → rolka”**: link z YouTube + zakres → format klienta (twarz u góry, wykres na dole) → transkrypcja → animowane napisy → render MP4 albo timeline w Resolve. Pozostałe punkty tego etapu dochodzą kolejno.


- Monorepo, narzędzia (uv, pnpm, ruff, pyright, biome, pytest, vitest), CI lokalne (pre-commit).
- Tauri + React: szkielet layoutu, design system (tokeny, komponenty bazowe), paleta `Ctrl+K`, dok zadań.
- Rdzeń: FastAPI, SQLite + migracje, Event Bus + WebSocket, **Job Engine** (DAG, postęp, anulowanie, trwałość, zasoby).
- **Plugin host**: manifest, rejestr możliwości, runtime'y `python-inproc` i `python-isolated` (uv), `exec`, hot reload, SDK v1 z testowym harness'em (`sf plugin test`).
- **Centrum API v1**: keyring, test połączenia, lista dostawców.
- **Resolve Bridge v1 (tryb A — zewnętrzne API Studio)**: onboarding ustawienia „External scripting: Local”, status połączenia, negocjacja możliwości, `project.ensure`, `bin.ensure`, `media.import`, `media.link_proxy`.
- Pierwsze wtyczki: `media.probe`, `media.doctor` (VFR→CFR, transkod, reguły dekodowania NVDEC/QSV wg zmierzonej macierzy z §2.6, obrót z metadanych), `media.proxy` (NVENC/QSV/CPU, jawny `-pix_fmt`, zachowany timecode i obrót), `ingest.ytdlp` (wideo w najlepszej jakości, **audio zawsze AAC**; metadane źródła: rozdziały, napisy autora, „Most replayed”, komentarze z timestampami, **zapis czatu livestreamu**), `ingest.sony_card`, `ingest.folder`.
- **Menedżer miejsca na dysku**: wolne miejsce na każdym wolumenie, limity cache/proxy, ostrzeżenia i sprzątanie odtwarzalnych plików (u brata dysk z materiałem ma 7 GB wolnego).
  > **Zrobione (2026-12-06):**
  > - limit cache w ustawieniach (domyślnie 15 GB);
  > - sprzątanie LRU co 3 h i po każdym renderze, przy < 50 GB wolnego do połowy limitu, przy < 10 GB całości;
  > - pliki używane przez rolki i trwające joby są chronione;
  > - media wysyłane do Resolve są kopiowane do `<folder rolek>\<klient>\Resolve\<timeline>\`, więc sprzątanie nigdy nie psuje timeline'u;
  > - widok „Miejsce zajmowane przez Hub” w ustawieniach.
- Projekty tworzone przez Hub dostają fps z materiału/profilu klienta (domyślne 24 fps w Resolve brata ≠ 25 fps z aparatu).
- Profile klientów v1 (nazewnictwo, foldery, szablon projektu).
- **DoD (wartość dla brata)**: *wklejam link z YouTube albo wkładam kartę z ZV-E10 II → materiał pobrany, zdiagnozowany, naprawiony (CFR), z proxy, poukładany w folderach i w binach Resolve z podpiętymi proxy.* Joby z postępem na żywo.

### Etap 2 — Transkrypt-kręgosłup (M)

- Wtyczka `transcribe` (faster-whisper + wyrównanie PL), opcjonalna diaryzacja, dostawca chmurowy jako fallback.
- Router dostawców v1 (polityki, fallback, kosztorys).
- Edytor transkryptu z odtwarzaczem, wyszukiwanie FTS, słownik klienta + korekta LLM z diffem.
- Warstwa LLM v1: Ollama + Claude (structured outputs), szablony promptów.
- Eksport SRT z polską typografią, import na ścieżkę napisów w Resolve.
- **DoD**: transkrypt z czasami słów dla każdego materiału automatycznie, napisy CC do Resolve jednym kliknięciem.

### Etap 3 — Fabryka rolek: formaty, animowane napisy, grafiki (L) — największy ból brata

> **Status (2026-12-07):** **grafiki v2, faza 1** wg [ADR 0004](docs/adr/0004-grafiki-v2-motion.md):
> - jeden silnik animacji w TS dla podglądu i renderu (Edge bez okna, wtyczka `sf.motion`);
> - 11 szablonów (karta ceny, duża liczba, wykres na żywo, strzałka, linia poziomu, tytuł, akcent słowa…);
> - pakiet marki klienta;
> - plan grafik z transkryptu z miejscami zależnymi od układu.
>
> - **napisy kinetyczne** w tym samym silniku ([ADR 0005](docs/adr/0005-napisy-kinetyczne.md)): wyglądy klasyczny, kinetyczny, redakcyjny i czysty; słowa kluczowe; style klientów (Marek, Klein, MaxData) jednym kliknięciem.
>
> - szablony **ranking** i **tier lista** (logo leci na pozycję), ranking wykrywany z wypowiedzi.
>
> Dalej: wycinanie postaci, rozmieszczenie ze śledzeniem twarzy, reżyser AI, edytor osi czasu.
>
> **Wcześniej (2026-12-06):** zrobione **grafiki v1** wg [ADR 0002](docs/adr/0002-grafiki-v1.md):
> - biblioteka grafik (Iconify, logo coinów z CoinGecko, pliki i linki);
> - animowany wykres coina;
> - propozycje logo i ikon z transkryptu, bez LLM;
> - presety animacji z podglądem 1:1;
> - grafiki jako klipy alfa w MP4 i w Resolve.
>
> Zostaje:
> - makra Text+/Fusion dla napisów i grafik;
> - OGraf;
> - propozycje przez LLM;
> - intro/outro i muzyka w formacie;
> - „nagrywanie” formatu z rolki;
> - panel w Resolve.

- OTIO + **Timeline Compiler** → timeline'y w Resolve (pozycjonowanie co do klatki potwierdzone w Etapie 0).
- **Szablony formatów per klient** (moduł M): szablon osi 9:16, styl napisów, zestaw grafik, intro/outro, preset renderu. „Nagrywanie” formatu z istniejącej rolki.
- **Animowane napisy**: makra Text+/Fusion per klient, wstawiane przez API z czasami słów; podgląd stref bezpiecznych; polska typografia; PL i EN.
- **Biblioteka grafik** z wyszukiwaniem PL/EN + **propozycje grafik z transkryptu** (LLM, fiolet do akceptacji) + presety animacji. Grafiki trafiają na oś jako edytowalne klipy Fusion (albo OGraf, jeśli spike 0b to potwierdzi).
- Układy 9:16 (twarz / split / kamerka + gra / rozmyte tło) dla materiału poziomego; materiał z aparatu brata jest już pionowy.
- **Tryb ekspresowy**: render prostych rolek bez Resolve (FFmpeg + NVENC/QSV) z tym samym stylem napisów i grafik.
- Panel Workflow Integration w Resolve v1: propozycje grafik i napisów do akceptacji bez wychodzenia z Resolve.
- **DoD**: wybieram klienta i format, wrzucam 2–3-minutowy klip z aparatu albo fragment streamu → w Resolve powstaje rolka 9:16 z animowanymi napisami w stylu klienta i zaproponowanymi grafikami. Poprawiam tylko to, co chcę, i renderuję.

### Etap 4 — Clip Radar dla livestreamów i masowa kolejka (M–L)

> **Zrobione wcześniej, v1 (2026-12-06, [ADR 0003](docs/adr/0003-clip-radar-autopilot-llm.md)):**
> - Clip Radar: link lub plik → napisy YouTube (albo Whisper), czat livestreamu, heatmap, głośność → kandydaci na granicach zdań → ocena LLM ze schematem (zdania po numerach) → lista momentów z oceną, tytułem, hookiem i uzasadnieniem; akceptuj/odrzuć/przywróć;
> - warstwa `llm.structured@1` z trzema dostawcami: Gemini (darmowy limit, domyślny), Claude (płatny), Ollama (lokalnie, offline), plus „Bez AI”; klucze w `keyring`, kosztorys przed płatnym krokiem, miesięczny budżet, rejestr użycia;
> - Autopilot: momenty od progu oceny → rolki → grafiki zatwierdzone automatycznie → MP4 albo Resolve; płatna ocena sama tylko do limitu zł na radar.
> - (2026-12-07) bez napisów YouTube transkrypcja tylko fragmentów wskazanych przez sygnały; opcja „Gemini ogląda film” (link YouTube, `llm.video@1`); AI jest krokiem opcjonalnym (bez klucza lub przy limicie momenty z samych sygnałów).
>
> Zostaje: uczenie gustu klienta, sygnał crypto (CoinGecko), masowa kolejka nocna, Hook Surgery, markery-komendy.

- Clip Radar: sygnały lokalne + **czat livestreamu** + sygnały widowni z YouTube + LLM ze schematem; widok Triage.
  - Każdy kandydat ma **ocenę potencjału (0–100) z uzasadnieniem** („mocny hook w pierwszych 2 s”, „skok czatu ×4”, „konkretna teza o BTC”), proponowany tytuł i tekst hooka na ekran.
  - Granice fragmentu zawsze na granicach zdań, długość wg formatu klienta (np. 20–45 s).
- ★ **Autopilot („pełny automat”)**: link → Hub sam wybiera N najlepszych momentów i dla każdego robi **gotową rolkę** w formacie klienta.
  - Każda rolka ma kadry, napisy, grafiki z propozycji (w trybie autopilota zatwierdzane automatycznie) i tekst hooka; render MP4 albo timeline w Resolve.
  - Sterowanie: liczba rolek, minimalna ocena, budżet na link.
  - Wynik ląduje w Inbox jako „do obejrzenia”. Brat tylko odrzuca słabe albo poprawia drobiazgi, bo każda rolka z autopilota to zwykła rolka w edytorze.
  - Tryb ręczny zostaje bez zmian: autopilot to tylko inny punkt startu tego samego przepływu.
- ★ **Uczenie się gustu klienta**: decyzje z Triage (akceptuj/odrzuć/poprawione granice) i, gdy brat poda, wyniki opublikowanych rolek (wyświetlenia, utrzymanie widza) wracają jako przykłady do promptu Clip Radar dla danego klienta. Z czasem ranking odpowiada temu, co u tego klienta faktycznie działa.
- ★ **Sygnały branży crypto**: moment, w którym klient komentuje coin z dużym ruchem ceny w danym dniu (CoinGecko), dostaje premię, a do rolki automatycznie trafia wykres tego coina.
- **Masowa kolejka** (wiele linków/streamów → nocne przetwarzanie → poranny Triage) i pierwsze przepisy YAML.
- Hook Surgery (struktury nieliniowe jako OTIO).
- Markery-komendy v1 (`!short`, `!caption`, `!grafika`).
- Wybrany kandydat od razu przechodzi przez format z Etapu 3.
- **DoD**: wieczorem wklejam linki do streamów → rano w Triage czekają kandydaci na rolki, a zaakceptowane lądują w Resolve jako gotowe rolki w formacie klienta albo renderują się ekspresowo. W trybie autopilota rano czekają **gotowe rolki** do obejrzenia.

### Etap 5 — Rough Cut Engine (M)

- Detekcja ciszy, wypełniaczy (VAD vs słowa), dubli (podobieństwo zdań).
- Montaż tekstem w edytorze transkryptu.
- Timeline w Resolve z recenzowalnymi cięciami (ścieżka/markery) przez Timeline Compiler z Etapu 3.
- Rough cut także jako krok przed shortami (wycięcie ciszy/wypełniaczy wewnątrz wybranego fragmentu).
- **DoD**: surowe nagranie gadającej głowy (np. z ZV-E10 II) → recenzowalny rough cut w Resolve w kilka minut, bez dotykania materiału ręcznie.

> **Status (2026-12-07):** [ADR 0006](docs/adr/0006-surowka-do-rolki.md). Zrobione:
> - wtyczka `sf.roughcut` (`roughcut.plan@1`), czyli cięcie pauz, wypełniaczy i dubli z czasów słów, bez AI;
> - cięcia w rolce (`media.cuts`, OTIO z osobnym klipem na każdą część, render ekspresowy i Resolve);
> - mapowanie czasu napisów i grafik;
> - przycisk „Wytnij pauzy i duble” w edytorze;
> - punch-in (zoom co drugiej części) na cięciach;
> - przegląd wyciętych fragmentów i przywracanie ich kliknięciem;
> - kilka ujęć z karty w jednej rolce (łączenie bez ponownego kodowania).
>
> - korekta S-Log3 → Rec.709 (własny LUT: podgląd, MP4, LUT na klipach w Resolve) i głośność −14 LUFS w MP4 (dwa przejścia `loudnorm`), ustawiane w formacie klienta.
>
> Dalej: głośność w Resolve (stem audio), ręczne wycinanie zaznaczonych słów. Kolejność dalszych prac: [`docs/plan-ulepszen.md`](docs/plan-ulepszen.md).
>
> **Wymaganie użytkownika (2026-12-07): „surówka z dysku → gotowa rolka”.** Przykład: brat dostaje od Marka nagrania z aparatu (dysk/karta) i trzeba je profesjonalnie pociąć i zmontować. Cel: automat, a gdzie się nie da, automat robi większość i brat tylko zatwierdza.
>
> Proponowany przepływ (ten sam dokument OTIO i edytor rolki co VOD → rolka):
> 1. **Wczytanie**: pliki z dysku lub karty, wiele ujęć naraz; obrót z metadanych, proxy; dekodowanie 4:2:2 na CPU wg §2.6.
> 2. **Transkrypcja** z czasami słów (Whisper, kolejka nocna lub tryb bezczynny GPU).
> 3. **Automatyczny rough cut** (bez AI):
>    - wycięcie ciszy i wypełniaczy („yyy”, „eee”, „znaczy”);
>    - **dubli**: z podobnych zdań zostaje ostatnie, zwykle najlepsze;
>    - przerwy skrócone do 150–250 ms (jump cut).
> 4. **Struktura i wybór rolek** (LLM ze schematem, opcjonalnie):
>    - z jednego nagrania kilka rolek pod długość formatu;
>    - **hook na początek** (Hook Surgery);
>    - tytuł i tekst hooka;
>    - fiolet do akceptacji.
> 5. **Oprawa w stylu klienta**:
>    - **punch-in** (100% ↔ 112–120%) na cięciach, żeby ukryć jump cuty;
>    - napisy kinetyczne i grafiki z planu ([ADR 0005](docs/adr/0005-napisy-kinetyczne.md), [ADR 0004](docs/adr/0004-grafiki-v2-motion.md));
>    - muzyka z duckingiem, głośność −14 LUFS;
>    - S-Log3 → Rec.709: LUT w Resolve, w trybie ekspresowym LUT w FFmpeg.
> 6. **Przegląd przez brata**:
>    - montaż tekstem: wycięte słowa przekreślone, klik przywraca;
>    - niepewne cięcia jako markery w Resolve;
>    - wynik w Resolve jako osobne, edytowalne klipy albo ekspresowy MP4.
>
> Automat w pełni: czyszczenie, cięcia, zoomy, napisy, grafiki, głośność. Półautomat (propozycja + akceptacja): wybór historii i hooka, przebitki. Ręcznie: twórcze przebitki i motion design jak u MaxData.

### Etap 6 — Publish Kit, Deliver & QC, Audio Lab (M–L)

- Edit-aware remap (odczyt finalnej osi) → rozdziały, napisy finalne.
- Publish Kit (tytuły, opisy, tagi, Brand Voice) i miniatury ze stilli z gradowanej osi.
- Render orkiestrowany + QC po renderze + raport. **Dostawa na Google Drive** (link do folderu klienta) zamiast ręcznego WeTransfer.
- Audio Doctor, LUFS, separacja głosu, beat markers, ducking stem.
- Feedback → markery.
- **DoD**: od zakończenia montażu do paczki dostawczej (rendery, QC, opis, rozdziały, miniatury-kandydaci) jednym przepisem.

### Etap 7 — Footage Brain i B-roll (L)

- Embeddingi tekstu i obrazu, indeks archiwum (w trybie nocnym), wyszukiwanie semantyczne.
- „Wyślij do Resolve” jako subclip; asystent B-roll (archiwum + stocki jako wtyczki), marker `!broll`.
- **DoD**: zapytanie w języku naturalnym znajduje ujęcie w całym archiwum, a jedno kliknięcie wstawia je do projektu.

### Etap 8 — Automatyzacja i ekosystem (M–L, ciągły)

- Wizualny edytor przepisów, watch folders i triggery, tryb nocny z podsumowaniem porannym.
- Pętla uczenia (Taste Profile): kalibracja parametrów i few-shot per klient.
- Reframe dynamiczny (Fusion z keyframe'ami).
- Wysyłka: YouTube (szkice), Frame.io (komentarze → markery). (Google Drive już w Etapie 6, bo brat tak dostarcza.)
- **Hub jako serwer MCP**: asystent AI może sterować Hubem („zrób shortsy z odcinka 42 dla klienta X”). Konsumowanie serwerów MCP jako wtyczek `http`.
- Dokumentacja SDK + generator szablonu wtyczki (`sf plugin new`).

---

## 8. Struktura repozytorium (docelowa)

```
StudioFlow-Hub/
├─ ARCHITEKTURA.md            ten dokument
├─ CLAUDE.md                  zasady projektu dla pracy z Claude Code
├─ docs/
│  ├─ adr/                    decyzje architektoniczne (0001-...)
│  ├─ spikes.md               wyniki Etapu 0
│  └─ plugin-sdk.md
├─ apps/
│  └─ desktop/                Tauri 2 (src-tauri/) + React UI (src/)
├─ core/                      pakiet Python `studioflow_core`
│  ├─ api/                    FastAPI: REST + WS
│  ├─ jobs/                   Job Engine, scheduler zasobów
│  ├─ plugins/                host wtyczek, rejestr, router dostawców, runtime'y
│  ├─ media/                  pomocniki FFmpeg/ffprobe/OTIO (wspólne)
│  ├─ db/                     modele, migracje (Alembic)
│  ├─ secrets/                keyring, redakcja
│  └─ events/                 Event Bus
├─ sdk/
│  └─ python/                 pakiet `studioflow_sdk` (stabilny kontrakt dla wtyczek)
├─ plugins/                   wbudowane wtyczki (każda: plugin.toml + kod + testy)
│  ├─ media-probe/  media-doctor/  media-proxy/  ingest-ytdlp/
│  ├─ transcribe-whisper/  roughcut/  shorts/  captions/ ...
│  └─ resolve-bridge/         Bridge jako wtyczka z możliwościami resolve.*
├─ resolve/                   zasoby instalowane do Resolve
│  ├─ scripts/                most trybu B, skrypty menu
│  ├─ fusion/                 szablony Text+, makra, kompozycje bazowe
│  └─ presets/                presety renderu
├─ recipes/                   wbudowane przepisy YAML
├─ prompts/                   wersjonowane szablony promptów LLM
├─ spikes/                    kod jednorazowy z Etapu 0 (nieprodukcyjny)
└─ tests/
   ├─ fixtures/media/         krótkie klipy testowe (VFR, PL mowa, wiele kamer…)
   └─ e2e/
```

---

## 9. Ryzyka i otwarte pytania

### Ryzyka

| Ryzyko | Wpływ | Mitygacja |
|---|---|---|
| ~~Resolve Free~~ | — | Zamknięte: brat ma **Studio** (tryb A podstawowy) |
| **8 GB VRAM współdzielone z Resolve** (pomiar: Resolve do 7,1 GB) | Wysoki | Przy montażu zero GPU dla Hub; CPU (duży zapas), chmura, tryb nocny; jeden ciężki model naraz, kwantyzacja int8 (§2.6) |
| Materiał H.264 4:2:2 10-bit z ZV-E10 II (pomiar: **ani NVDEC, ani Quick Sync** go nie dekodują) | Niski–średni | CPU dekoduje 4K płynnie na prostych osiach; proxy przy złożonych; rekomendacja zmiany na XAVC HS (HEVC 4:2:2 → Quick Sync działa) |
| **Brak miejsca na dyskach** (materiał: 7 GB wolne, systemowy: 85 GB) | Wysoki | Menedżer miejsca w Etapie 1, cache/proxy z limitami, rekomendacja zakupu dysku |
| Grafiki: licencje zasobów i jakość propozycji AI | Średni | Tylko zestawy na wolnych licencjach + zasoby klienta; propozycje zawsze do akceptacji; LLM wybiera z biblioteki, a nie „wymyśla” grafiki |
| Zapis czatu livestreamu niedostępny lub przesunięty w czasie | Niski | Clip Radar działa także na samych sygnałach z audio/transkryptu; kalibracja opóźnienia |
| Zmiany w YouTube psujące pobieranie lub sygnały (np. „Most replayed”) | Średni | yt-dlp z osobnym kanałem aktualizacji; Clip Radar działa także bez sygnałów widowni |
| Jakość ASR dla polskiego na jego materiale (szum, slang, nazwy) | Średni | Słowniki klienta, korekta LLM, wybór dostawcy, pomiar w Etapie 0 |
| Zmiany w API Resolve między wersjami | Średni | Negocjacja możliwości, testy kontraktowe, OTIO jako warstwa pośrednia |
| Rozrost zakresu | Wysoki | Etapy z DoD opartym o wartość dla brata; wszystko poza rdzeniem jako wtyczki |
| Konflikty zależności AI | Wysoki | Izolowane venvy per wtyczka (uv) |
| Zmiany w serwisach źródłowych (pobieranie) | Niski | yt-dlp jako osobno aktualizowana wtyczka |

### Pytania do brata

Odpowiedzi z ankiety Etapu 0 są w [`docs/spikes.md`](docs/spikes.md) (sprzęt, aparat, klienci, platformy, budżet, języki ✅). Zostały pytania doprecyzowujące:

1. **Grafiki**: jakie konkretnie (ikonki, strzałki, podkreślenia, logotypy, zrzuty ekranu, memy)? Skąd je teraz bierze i ile czasu zajmuje to na jednej rolce? Czy klienci mają własne zestawy (logo, kolory, fonty)?
2. **Animacja napisów**: co robi po auto-caption w Resolve (zmiana stylu, animacja wejścia, podświetlanie słowa, kolorowanie słów kluczowych)? Czy robi to makrami/szablonami Fusion, czy ręcznie?
3. **Przykłady**: 2–3 gotowe rolki każdego klienta + nagranie ekranu z robienia jednej rolki od zera (najlepsze źródło priorytetów).
4. **Livestreamy**: czyje (klientów?), na YouTube czy też Twitch/Kick? Jak teraz szuka momentów: ogląda całość, przewija, ktoś mu wskazuje?
5. **Aparat**: czy może przełączyć na **XAVC HS 4K (H.265) 4:2:2 10-bit**? (Quick Sync go dekoduje, a XAVC S nie, a pliki będą mniejsze.)
6. **Dyski**: dysk z materiałem (D:) ma 7 GB wolnego. Czy planuje nowy dysk? Rekomendacja: wewnętrzny NVMe 2 TB na materiał bieżący i cache, a zewnętrzne dyski na archiwum.
7. Czy rolki od różnych klientów mają osobne projekty w Resolve, czy jeden projekt na klienta z wieloma osiami?
