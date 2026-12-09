# CLAUDE.md — StudioFlow Hub

Lokalna platforma (Windows) dla montażysty pracującego w **DaVinci Resolve**. Hub robi całą „kuchnię” wokół montażu (ingest, transkrypcja, rough cut, shortsy, napisy, audio, opisy, render/QC) i oddaje wyniki do Resolve w formie natywnej i edytowalnej.

**Pełna koncepcja i architektura: [`ARCHITEKTURA.md`](ARCHITEKTURA.md). Czytaj ją przed każdą większą zmianą.**

## Stanowisko docelowe (zmierzone w Etapie 0, 2026-12-06)

Szczegóły i liczby: `docs/spikes.md`, ARCHITEKTURA.md §0.1 i §2.6.

- **DaVinci Resolve Studio 21.1**. Tryb A (zewnętrzne API) działa z **Pythonem 3.12** przez `DaVinciResolveScript`. Dokumentacji API nie ma już w `Developer/Scripting/README.txt`, więc nie zakładaj metod z pamięci: sprawdzaj w tabeli możliwości z Etapu 0.
  - Potwierdzone w v21: import, `AppendToTimeline` z `trackIndex`/`recordFrame` (co do klatki), markery z `customData`, `SetThirdPartyMetadata`, `SetProperty` (Pan/Tilt/Zoom/Crop…), Text+ przez `InsertFusionTitleIntoTimeline` (~67 ms/napis), render H264_NVIDIA, eksport/import OTIO (klipy i markery).
  - **Nie działa / uwaga**: SRT przez `AppendToTimeline` nie trafia na ścieżkę napisów; FCPXML/FCP7 gubią markery; `LinkProxyMedia` wymaga zgodnego timecode'u (do potwierdzenia); `SetRenderSettings` trwa ~8 s; domyślny fps projektu brata to 24, a materiał ma 25 (ustawiaj fps jawnie).
- **RTX 4060 8 GB, sterownik 610.88**. **Resolve zajmuje przy montażu 4,4–7,1 GB VRAM**, więc:
  - w trybie „Montuję” Hub **nie używa GPU do AI** (CPU, chmura albo kolejka nocna); model na GPU tylko przy bezczynnym/zamkniętym Resolve i potwierdzonym wolnym VRAM (NVML); najwyżej jeden ciężki model naraz, kwantyzowany (`int8_float16`), Whisper `large-v3-turbo`;
  - każda wtyczka GPU deklaruje realne `gpu_vram_gb` i ma `cpu_fallback`; LLM do treści twórczych w chmurze;
  - NVENC (~350 kl./s 1080p) do proxy/podglądów/trybu ekspresowego; **NVENC nie przyjmuje 4:2:2: zawsze jawny `-pix_fmt`**.
- **Intel i7-14700 (bez K), 20 rdzeni / 28 wątków, Intel UHD 770 (Quick Sync) aktywna, 32 GB RAM**. Resolve zużywa do 10 GB RAM, więc Hub przy montażu ok. 4 GB. Macierz dekodowania:
  - H.264 4:2:2 10-bit (XAVC S): **tylko CPU** (4K: 3,4× RT);
  - HEVC 4:2:2 10-bit (XAVC HS): Quick Sync;
  - 4:2:0, AV1, VP9: NVDEC i QSV.
- **Dyski są pełne** (materiał na USB SSD: 7 GB wolnego; C: 85 GB). Każdy zapis cache/proxy przechodzi przez menedżer miejsca z limitami.
- **Sony ZV-E10 II**: XAVC S 4K H.264 4:2:2 10-bit, 25p, ~150 Mbit/s, S-Log3, **nagrywa w pionie (obrót 90° w metadanych)**, timecode w pliku.
- **YouTube → Resolve**: wideo AV1/VP9/H.264 działa, **audio Opus nie działa** (pobieraj AAC albo transkoduj). Livestreamy: pobieraj zapis czatu (`live_chat`) jako sygnał.
- **Profil pracy**:
  - 3 klientów o podobnym stylu, 20–30 rolek 9:16 tygodniowo z livestreamów i własnych klipów 2–3 min, PL i EN, budżet AI 100 zł/mies.;
  - **największy ból: szukanie/tworzenie grafik i animacja napisów oraz grafik**; formaty się powtarzają;
  - priorytet roadmapy: Etap 3 „Fabryka rolek” (formaty, animowane napisy, grafiki), potem Clip Radar dla livestreamów.
  - Klipowanie tylko materiałów, do których klient ma prawa.

## Status

- Klienci brata: Klein, MaxData, Marek (ich style wolno odtwarzać wiernie, ADR 0005).
- W toku: **surówka z dysku → rolka** ([ADR 0006](docs/adr/0006-surowka-do-rolki.md)). Są `sf.roughcut` (`roughcut.plan@1`) i cięcia w rolce (`media.cuts`). Czas źródło ↔ rolka liczą tylko `services/timemap.py` (rdzeń) i `lib/timemap.ts` (UI); inne miejsca kodu nie mogą robić tego samodzielnie. Kolor S-Log3 → Rec.709 liczą tylko `plugins/reel/color.py` (LUT dla MP4 i Resolve) i `lib/color.ts` (podgląd), ze wspólnymi wektorami testowymi. Kolejność dalszych prac: `docs/plan-ulepszen.md`.
- Render: grafiki i napisy to osobne kroki `motion.render@1` (`graphics`, `captions`) z osobnym cache.
- Aktualny etap: **Etap 1 w wersji z ADR 0001: fundament + przepływ „VOD → rolka”** (Etap 0b pominięty), plus **grafiki v1 z Etapu 3** wg [ADR 0002](docs/adr/0002-grafiki-v1.md): biblioteka, wykresy coinów, propozycje z transkryptu, animacje, oraz **grafiki v2 (faza 1: silnik motion, 11 szablonów, pakiet marki, plan grafik)** wg [ADR 0004](docs/adr/0004-grafiki-v2-motion.md), oraz **Clip Radar + Autopilot v1 z Etapu 4** wg [ADR 0003](docs/adr/0003-clip-radar-autopilot-llm.md): sygnały (czat, głos, heatmap) + LLM `llm.structured@1` z trzema dostawcami (Gemini darmowy limit – domyślny, Claude płatny, Ollama lokalnie) albo „Bez AI”. Ranking dwuetapowy (ADR 0003 uzupełnienie 3): krótka lista `moments.shortlist@1`, potem Gemini-sędzia (`llm.video@1` z `clips`) ogląda tylko ją; gust klienta z wcześniejszych decyzji w promptach; zajęte darmowe AI ponawia rdzeń w tle (`scan.ai_retry`, `RadarService.retry_due`), nie job. UI na razie w przeglądarce, Tauri przy pakowaniu.
- Testy stanowiska brata: `spikes/etap0/` (README dla brata). Weryfikacja na tej maszynie:
  `powershell -ExecutionPolicy Bypass -File spikes/etap0/scripts/run_main.ps1 -SelfTest` (kroki 1–3)
  albo `-Only <krok> -AutoYes` (np. `ffmpeg_sprzet`, `youtube`, `aparat -CameraFile <plik>`).
  Pliki `.ps1` muszą mieć **UTF-8 z BOM i CRLF** (Windows PowerShell 5.1).
- Wyniki i wnioski Etapu 0: `docs/spikes.md`. Surowe ZIP-y z wynikami brata nie trafiają do repo (dane klienta).
- Uruchomienie: `StudioFlow.bat` (instaluje uv, buduje UI, startuje rdzeń na `127.0.0.1:8765` i otwiera przeglądarkę). Dane: `%LOCALAPPDATA%\StudioFlow` (baza, artefakty, narzędzia, venvy wtyczek), gotowe rolki: `~/Videos/StudioFlow/<klient>/`.
- Rdzeń (`core/`): `uv run python -m studioflow_core [--no-browser]`, testy `uv run pytest -q`, lint `uv run ruff check .. && uv run ruff format --check .. && uv run pyright`.
- Wtyczki (`plugins/<x>/`): `uv run pytest -q` (każda ma własny venv; SDK jako ścieżka `../../sdk/python`).
- UI (`apps/desktop/`, pnpm przez PowerShell): `pnpm run build`, `pnpm test`, `pnpm lint`; po zmianie API rdzenia `pnpm run gen:api` (typy z OpenAPI, nie pisać ręcznie). Dev: `pnpm dev` (proxy `/api` → 8765).
- Przepisy efektów (wygląd rolki jednym kliknięciem, ADR 0007): `effects/*.yaml`, format w `effects/README.md`. Rdzeń tylko je wczytuje; interpretuje je reżyser (`plugins/graphics/director.py`, `style_of`), losowanie wariantów z ziarnem w `plugins/graphics/variety.py`.
- Zmiany rolki z asystenta i AI idą jako `ReelOps@1` (`schemas.py`) przez zestawy zmian (`services/changes.py`: propozycja, zatwierdź, odrzuć, cofnij ze stanem sprzed). Parser poleceń „Bez AI” jest w UI (`lib/assist/parse.ts`). Katalog szablonów dla walidacji i promptu powstaje przy buildzie UI (`dist/motion-catalog.json` z `motion/catalog.ts`); po zmianie szablonu skopiuj go do `core/tests/fixtures/motion-catalog.json` (pilnuje tego test UI).
- Przepisy jobów: `recipes/*.yaml` (`reel-prepare`, `reel-render`, `reel-resolve`, `reel-relayout`, `reel-suggest`, `reel-assist`, `asset-import`, `asset-chart`, `radar-scan`, `radar-rank`, `ai-test`). Referencja `$a|$b` bierze pierwszą niepustą wartość. Krok z `optional: true` może się nie udać bez przerywania joba (wynik `{"error": ...}`). Wspólny dokument rolki (OTIO) w `studioflow_sdk.reel_otio`.
- Grafiki rysuje **jeden silnik** w TS: `apps/desktop/src/motion/` ([ADR 0004](docs/adr/0004-grafiki-v2-motion.md)). Ten sam kod daje podgląd w edytorze i render: wtyczka `sf.motion` otwiera `apps/desktop/dist/motion.html` w Edge bez okna (Playwright). Po zmianie szablonu lub presetu zbuduj UI (`pnpm run build`), bo render korzysta z buildu. Szablon = kod rysujący + `ParamSpec` (z niego powstaje inspektor) + teksty w `i18n/pl.ts` (`motion.*`). Plan grafik bez AI: `plugins/graphics/director.py` (`graphics.suggest@2`).
- Napisy też rysuje silnik (`apps/desktop/src/motion/captions.ts`, [ADR 0005](docs/adr/0005-napisy-kinetyczne.md)): rdzeń dodaje do grafik warstwę `template: "captions"` (id `captions`, najwyższa ścieżka). ASS nie ma. Style klientów jednym kliknięciem: `motion/looks.ts`. Słowo kluczowe: `Word.emph` (w edytorze `*gwiazdki*`).
- Przejścia i efekty obrazu (ADR 0007 §3, E9): warstwa `fx` w rolce; krzywe tylko w `reel_otio.fx_frames/fx_values/fx_exprs` i `lib/fx.ts` (wspólne wektory). W OTIO lista w metadanych timeline'u, w MP4 wypalone pod grafikami, w Resolve markery (bez wstawiania efektów). Przesunięcie obrazu pod podziałem ekranu (`slide`) nie jest zapisywane: wylicza je rdzeń przy renderze (`split_slide` w `services/reels.py`) i UI dla podglądu (`splitSlide` w `lib/fx.ts`).
- Klipy wideo w grafikach (ADR 0007 §8, E10): zasób `kind: video` (kopia H.264 z `media.clip@1`), w silniku `AssetSource.video(id, ms)`: w podglądzie `<video>`, w renderze klatki JPEG wyciągnięte przez `sf.motion` (`clip_spans`). Szablony `video_card`, `broll` i `split` dodaje się z biblioteki (`FROM_LIBRARY`). Przebitki: wtyczka `sf.stock` (`broll.search@1`/`broll.fetch@1`, Pexels i Pixabay, klucze `pexels_api_key`/`pixabay_api_key`; warunki API w ADR 0007 §13 E11). Propozycje przebitek: słownik `plugins/graphics/broll_topics.py` (pole `broll`, parametr `query`; bez klipu nie idą do renderu). Wycinanie tła: `sf.cutout` (`image.cutout@1`, BiRefNet-lite ONNX na CPU, model w `SF_MODELS_DIR`).
- Notowania do analizy technicznej: wtyczka `sf.market` (`market.ohlc@1`: Binance, zapas CoinGecko), szablon `chart_ta`, wskaźniki tylko w `motion/ta.ts`. Wykres kończy się na czasie nagrania (`media.recorded_at` z yt-dlp albo `creation_time` aparatu), nie na dziś. Propozycje reżysera z polem `market` rdzeń uzupełnia świecami sam (`asset-market` z `attach`). Fear & Greed z dnia nagrania pobiera wtyczka propozycji (`plugins/graphics/sentiment.py`, szablon `fear_greed`). Schematy poglądowe (MACD, RSI, dywergencje, golden cross, formacje) na przykładowych świecach: szablon `ta_scene`, generator `motion/scenes.ts` (zdarzenie odczytywane ze wskaźników, test na wariantach); słowa → scena w reżyserze (`scene_of`) i parserze (`sceneIn`).
- HTTP z wtyczek: `truststore` (magazyn certyfikatów Windows), bo pakiet certyfikatów Pythona bywa nieaktualny.
- Proces potomny z wtyczki: zawsze `stdin=subprocess.DEVNULL` (dziedziczony pipe stdin workera blokuje start procesu na Windows). Worker SDK sam przekierowuje swoje stdin na NUL i czyta potok hosta z duplikatu deskryptora: nie zmieniaj tego, bo wątek blokujący na stdin zawiesza ładowanie DLL (numpy, CUDA).
- Sekrety wtyczek: deklaracja `[secrets] names = [...]` w `plugin.toml`, wtyczka czyta `studioflow_sdk.llm.secret(name)`; host wstrzykuje tylko zadeklarowane jako `SF_SECRET_<NAZWA>`. Koszty i budżet AI: `core/studioflow_core/services/ai.py` (cennik modeli tam, płatny krok wymaga `confirm_cost`).

## Język

- Dokumentacja, UI (teksty dla użytkownika), opisy w ARCHITEKTURA.md i ADR: **po polsku**.
- Kod, identyfikatory, nazwy plików, komentarze w kodzie, commity, nazwy gałęzi: **po angielsku**.
- Teksty UI przez warstwę i18n (bez hardkodowania), domyślny locale `pl`.

## Stos (nie zmieniać bez ADR)

- Powłoka: **Tauri 2** · UI: **React + TypeScript + Vite**, Tailwind, Radix/shadcn, TanStack Query/Virtual, Zustand.
- Rdzeń: **Python 3.12 + FastAPI (asyncio) + Pydantic v2**, SQLite (WAL) + SQLAlchemy 2 + Alembic, FTS5, sqlite-vec.
- Media: FFmpeg/ffprobe (dołączone), PyAV, OpenTimelineIO, yt-dlp (osobno aktualizowany).
- Pakiety: **uv** (Python, także venvy wtyczek), **pnpm** (JS). Lint/format: ruff, pyright, biome. Testy: pytest, vitest.

## Niezmienniki architektury

1. **Rdzeń nie zawiera logiki AI/mediów, tylko orkiestrację.** Każda funkcja (także wbudowana) to wtyczka w `plugins/`.
2. **Funkcje i przepisy wołają możliwości (capabilities, np. `transcribe@1`), nigdy konkretnej wtyczki/dostawcy.** Wyboru dokonuje Provider Router.
3. **Rdzeń nigdy nie importuje kodu wtyczek.** Komunikacja przez SDK (`studioflow_sdk`) i JSON-RPC. Ciężkie zależności (torch, CUDA) tylko w izolowanych venvach wtyczek, **nigdy w środowisku rdzenia**.
4. **Każda operacja dłuższa niż ~200 ms to job** z postępem, anulowaniem i logiem. Nigdy nie blokuj pętli asyncio (CPU/IO blokujące → worker/proces/`to_thread`).
5. **Artefakty są niezmienne i typowane** (`Transcript@1` itd.), z kluczem cache = hash(fingerprint wejść + id wtyczki + wersja + parametry). Zmiana wyniku wymaga podbicia wersji wtyczki lub schematu.
6. **Oryginały (`00_INGEST`) są tylko do odczytu.** Każda operacja tworzy nowy plik/artefakt.
7. **Przez pipe idą tylko ścieżki do plików, nie dane binarne.**
8. **Kontrakt SDK i typy artefaktów są wersjonowane.** Zmiana łamiąca oznacza nową wersję główną i ADR.

## DaVinci Resolve

- Wszystkie wywołania API Resolve **tylko przez Resolve Bridge** (osobny proces, wtyczka `resolve.*`). Nigdy z rdzenia ani z innych wtyczek.
- Każda komenda Bridge ma timeout i jest **idempotentna**. Obiekty tworzone przez Hub oznaczamy ID StudioFlow (markery: `customData = "sf:<id>"`, klipy: metadane).
- Nie zakładaj dostępności metody API. Sprawdzaj w tabeli możliwości z negocjacji (wersja Resolve). Ścieżka podstawowa to tryb A (zewnętrzne API Studio); tryby awaryjne to B (most w Resolve) i C (pliki).
- Wewnętrzny model timeline'u to **OTIO**. Do Resolve trafia przez Timeline Compiler (API → import FCPXML/OTIO → pliki). Tryb ekspresowy (render shortów bez Resolve przez FFmpeg) korzysta z **tego samego** dokumentu OTIO i stylu napisów. Żadnej osobnej logiki montażowej.
- Nie dubluj funkcji, które Resolve robi natywnie dobrze. Raczej wystaw je jako dostawcę możliwości.

## Czas, media, ścieżki

- **Nigdy float dla timecode'u/czasu montażowego.** Używaj `opentime.RationalTime`/`TimeRange` (lub ułamków) z jawnym fps. Obsługuj 23.976/29.97/59.94 i drop-frame.
- Czas słów z ASR (sekundy float) konwertuj na rational na granicy wtyczki.
- FFmpeg/procesy: **zawsze lista argumentów**, nigdy string przez shell. Postęp przez `-progress pipe:1`.
- Ścieżki: `pathlib`, pełny Unicode, długie ścieżki Windows. Testy muszą obejmować nazwy z polskimi znakami (`Łódź_ąęśćż.mov`) i spacjami.
- Polska typografia w napisach: brak jednoliterowych spójników/przyimków na końcu linii.

## Sekrety i bezpieczeństwo

- Klucze API **wyłącznie** przez `keyring` (Windows Credential Manager). Nigdy w SQLite, plikach konfiguracyjnych, logach, paczkach diagnostycznych, testach ani commitach.
- Wtyczka dostaje tylko sekrety zadeklarowane w swoim `plugin.toml`.
- Rdzeń nasłuchuje tylko na `127.0.0.1` z tokenem sesji.

## LLM

- Każde zadanie LLM ma **schemat JSON wyniku** (Pydantic), walidowany zawsze, także przy dostawcach z natywnymi structured outputs.
- Prompty jako wersjonowane szablony w `prompts/`, nie w stringach w kodzie. Stały kontekst (profil klienta, transkrypt) na początku promptu, pod prompt caching.
- Domyślnie model najwyższej klasy danego dostawcy (Claude: `claude-opus-5-5`). Tańszy model to wybór użytkownika w ustawieniach, nie decyzja w kodzie.
- Przed uruchomieniem płatnego kroku pokaż kosztorys. Szanuj budżety i politykę `offline`.

## UI/UX

- Ciemny motyw wg tokenów z ARCHITEKTURA.md §5.3. Treści zaproponowane przez AI i niezatwierdzone **zawsze w kolorze `ai` (fiolet)**.
- Każda akcja musi być dostępna z palety `Ctrl+K` i z klawiatury. Bez modali tam, gdzie wystarczy inline.
- Długie listy (transkrypt, archiwum) zawsze wirtualizowane. Interakcja < 100 ms (optimistic UI).
- Typy API generowane z OpenAPI rdzenia. Nie pisz ich ręcznie.

## Sposób pracy

- Przed implementacją większego modułu sprawdź roadmapę (ARCHITEKTURA.md §7) i jego DoD. Nie wychodź poza bieżący etap bez uzgodnienia.
- Decyzja zmieniająca architekturę lub stos to nowy ADR w `docs/adr/NNNN-tytul.md` plus aktualizacja ARCHITEKTURA.md.
- Nowa zależność w środowisku **rdzenia** wymaga uzasadnienia (rdzeń ma być lekki). W wtyczkach dowolnie, w ich venvach.
- Testy: wtyczki przez harness SDK na krótkich fixture'ach z `tests/fixtures/media/`, Bridge na mocku API Resolve (CI) plus ręczne e2e na realnym Resolve, Timeline Compiler przez snapshoty OTIO.
- Kod w `spikes/` jest jednorazowy. Nie importujemy go do produkcji.
- Każda zmiana, którą brat musi znać (ustawienie, krok, test do odesłania), trafia od razu do `docs/dla-brata.md`.
- Commity tylko na prośbę użytkownika. Główna gałąź: `main`.
