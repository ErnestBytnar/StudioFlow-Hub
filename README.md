# StudioFlow Hub

**Lokalne centrum dowodzenia dla montażysty pracującego w DaVinci Resolve.** Hub robi całą „kuchnię” wokół montażu krótkich form 9:16: pobieranie i ingest, transkrypcję, wstępny montaż, szukanie najlepszych momentów w livestreamach, animowane napisy i grafiki, render i QC. Wynik trafia do Resolve jako natywny, edytowalny timeline.

![Platforma](https://img.shields.io/badge/platforma-Windows%2010%2F11-0078D6?logo=windows)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-asyncio-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=black)
![DaVinci Resolve](https://img.shields.io/badge/DaVinci%20Resolve-Studio%2021-233A51)
![Status](https://img.shields.io/badge/status-w%20rozwoju-orange)

---

## Spis treści

- [Co potrafi](#co-potrafi)
- [Jak to działa](#jak-to-działa)
- [Szybki start](#szybki-start)
- [Struktura repozytorium](#struktura-repozytorium)
- [Wtyczki](#wtyczki)
- [Praca nad kodem](#praca-nad-kodem)
- [Dokumentacja](#dokumentacja)
- [Bezpieczeństwo i prywatność](#bezpieczeństwo-i-prywatność)

## Co potrafi

**Rolki 9:16 z VOD, livestreamu albo surówki z aparatu**
- Pobieranie z YouTube (yt-dlp, dźwięk AAC zgodny z Resolve) i z plików lokalnych, także kilku plików z aparatu naraz.
- Transkrypcja lokalnie (faster-whisper `large-v3-turbo`), z pracą na CPU, gdy Resolve zajmuje kartę graficzną.
- Automatyczny wstępny montaż: cięcie ciszy, wypełniaczy („yyy”) i dubli, punch-in na fragmentach.
- Kolor S-Log3 → Rec.709 (własny LUT z opublikowanych wzorów) i głośność −14 LUFS.

**Clip Radar i autopilot**
- Szukanie najlepszych momentów w długich nagraniach: czat livestreamu, głos, heatmapa YouTube i LLM.
- Ranking dwuetapowy: krótka lista, potem Gemini ogląda tylko wybrane fragmenty i ocenia je jak sędzia.
- Dostawcy AI do wyboru: Gemini (darmowy limit, domyślny), Claude, Ollama (lokalnie) albo tryb „Bez AI”. Zajęte darmowe AI jest ponawiane w tle.

**Grafiki, napisy i efekty**
- Jeden silnik animacji w TypeScript (Canvas) dla podglądu w edytorze i dla renderu: ponad 20 szablonów (karty cen, duże liczby, rankingi, linie poziomów, licznik, piktogramy, karta wideo, podział ekranu…).
- Kinetyczne napisy ze stylami klientów jednym kliknięciem, wyróżnianie słów kluczowych, dekoracje słów.
- Analiza techniczna: świece z dnia i minuty nagrania (Binance, CoinGecko), MACD, RSI, poziomy, Fear & Greed, a także schematy poglądowe (przecięcia MACD, dywergencje RSI, golden cross, formacje).
- Przepisy efektów jednym kliknięciem (Analiza techniczna, Breaking news, Hype, Ekspert, Explainer, Ranking) z losowaniem wariantów.
- Kamera (płynne zbliżenia na akcentach), przejścia na cięciach (whip, zoom, błysk, glitch, wstrząs), przebitki ze stocków (Pexels, Pixabay) i wycinanie tła.

**Asystent montażu**
- Polecenia zwykłym zdaniem („dodaj linię wsparcia na 64k od 0:12”, „narysuj kółko wokół ceny”).
- Parser „Bez AI” działa natychmiast, trudniejsze polecenia idą do LLM.
- Każda zmiana przychodzi jako fioletowa propozycja: zatwierdź `A`, odrzuć `X`, cofnij `Ctrl+Z`.

**DaVinci Resolve**
- Timeline zbudowany przez zewnętrzne API Resolve Studio: klipy co do klatki, grafiki i napisy jako osobne warstwy, markery z notatkami (cięcia, hook, grafiki, niesprawdzone napisy), LUT w pierwszym węźle.
- Tryb ekspresowy: gotowe MP4 bez Resolve, z tego samego dokumentu OTIO.

## Jak to działa

```mermaid
flowchart LR
    UI["UI<br/>React + TypeScript"] -- "HTTP / WebSocket<br/>127.0.0.1 + token" --> Core
    subgraph Core["Rdzeń (Python, FastAPI)"]
        Jobs["Joby i przepisy<br/>recipes/*.yaml"]
        Router["Provider Router<br/>capability → wtyczka"]
        DB[("SQLite WAL<br/>+ artefakty")]
    end
    Router -- "JSON-RPC<br/>(tylko ścieżki plików)" --> Plugins["Wtyczki<br/>izolowane venvy uv"]
    Plugins --> Resolve["Resolve Bridge<br/>DaVinci Resolve Studio"]
    Plugins --> Motion["sf.motion<br/>silnik animacji w Edge"]
```

Najważniejsze zasady (pełna lista w [CLAUDE.md](CLAUDE.md) i [ARCHITEKTURA.md](ARCHITEKTURA.md)):

1. **Rdzeń tylko orkiestruje.** Cała logika AI i mediów żyje we wtyczkach (`plugins/`), każda we własnym venvie. Rdzeń nigdy nie importuje ich kodu.
2. **Przepisy wołają możliwości** (`transcribe@1`, `llm.structured@1`…), a nie konkretną wtyczkę. Dostawcę wybiera Provider Router.
3. **Każda dłuższa operacja to job** z postępem, anulowaniem i logiem. Artefakty są niezmienne, typowane i cache'owane po hashu wejść.
4. **OTIO to wewnętrzny model timeline'u.** Z tego samego dokumentu powstaje timeline w Resolve i ekspresowe MP4.
5. **Resolve wyłącznie przez Resolve Bridge**: osobny proces, idempotentne komendy z timeoutem, obiekty oznaczone `sf:<id>`.
6. **GPU dla AI tylko „na przerwach” Resolve**, czyli przy bezczynnym lub zamkniętym Resolve. Przy montażu modele liczą na CPU, w chmurze albo w kolejce nocnej.

## Szybki start

Wymagania:
- Windows 10/11 x64;
- DaVinci Resolve Studio 21 (do eksportu na timeline; ekspresowe MP4 działa bez niego);
- Microsoft Edge (render grafik);
- Node.js LTS (budowa UI; pnpm skrypt startowy doinstaluje sam).

```bat
StudioFlow.bat
```

Skrypt instaluje `uv`, buduje UI, uruchamia rdzeń na `http://127.0.0.1:8765` i otwiera przeglądarkę.
- Dane aplikacji: `%LOCALAPPDATA%\StudioFlow` (baza, artefakty, narzędzia, venvy wtyczek).
- Gotowe rolki: `~/Videos/StudioFlow/<klient>/`.

Klucze API (Gemini, Claude, Pexels, Pixabay) wpisuje się w ustawieniach Huba. Trafiają wyłącznie do Menedżera poświadczeń Windows.

Instrukcja dla montażysty krok po kroku: [docs/dla-brata.md](docs/dla-brata.md).

## Struktura repozytorium

| Katalog | Zawartość |
|---|---|
| `core/` | Rdzeń: FastAPI, joby, Provider Router, baza, usługi (rolki, radar, zestawy zmian, mapa czasu) |
| `apps/desktop/` | UI w React + TypeScript: edytor rolki, radar, biblioteka; silnik animacji `src/motion/` |
| `plugins/` | Wtyczki z możliwościami, każda z `plugin.toml`, własnym venvem i testami |
| `sdk/python/` | `studioflow_sdk`: kontrakt wtyczek, worker JSON-RPC, wspólny dokument rolki OTIO |
| `recipes/` | Przepisy jobów (YAML): kroki, warunki, referencje między krokami |
| `effects/` | Przepisy efektów: wygląd rolki jednym kliknięciem ([format](effects/README.md)) |
| `prompts/` | Wersjonowane prompty LLM ze schematami wyniku |
| `docs/` | ADR-y, plan ulepszeń, wyniki pomiarów, instrukcja dla montażysty |
| `spikes/` | Jednorazowe testy stanowiska (Etap 0); kod nie trafia do produkcji |
| `scripts/` | Skrypt startowy |

## Wtyczki

| Wtyczka | Możliwości | Co robi |
|---|---|---|
| `sf.ingest.ytdlp` | `ingest.source@1`, `ingest.scan@1` | YouTube (yt-dlp) i pliki lokalne, zapis czatu livestreamu |
| `sf.media` | `media.probe@1`, `media.frame@1`, `media.clip@1` | Analiza plików, klatki podglądu, klipy H.264 do grafik |
| `sf.transcribe.whisper` | `transcribe@1` | Transkrypcja faster-whisper (GPU z awaryjnym CPU) |
| `sf.roughcut` | `roughcut.plan@1` | Cisza, wypełniacze i duble |
| `sf.reel` | `captions.layout@1`, `reel.compose@1`, `reel.render@1` | Układ napisów, kompozycja i render rolki 9:16 |
| `sf.motion` | `motion.render@1` | Render grafik i napisów tym samym silnikiem co podgląd (Edge bez okna) |
| `sf.graphics` | `graphics.import@1`, `chart.crypto@1`, `graphics.suggest@2` | Biblioteka grafik, wykresy coinów, reżyser grafik z transkryptu |
| `sf.market` | `market.ohlc@1` | Świece z czasu nagrania (Binance, zapas CoinGecko) |
| `sf.stock` | `broll.search@1`, `broll.fetch@1` | Przebitki z Pexels i Pixabay |
| `sf.cutout` | `image.cutout@1` | Wycinanie tła (BiRefNet-lite ONNX na CPU) |
| `sf.radar` | `moments.*@1` | Clip Radar: sygnały, krótka lista, ranking |
| `sf.llm.gemini` | `llm.structured@1`, `llm.video@1` | Gemini, darmowy limit, także ocena fragmentów wideo |
| `sf.llm.claude` | `llm.structured@1` | Claude (płatny, z kosztorysem przed uruchomieniem) |
| `sf.llm.ollama` | `llm.structured@1` | Lokalny model, offline |
| `sf.resolve.bridge` | `resolve.status@1`, `resolve.build_reel@1` | Budowa timeline'u w DaVinci Resolve Studio |

## Praca nad kodem

Stos: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite · React, TypeScript, Vite, Tailwind, TanStack, Zustand · FFmpeg, PyAV, OpenTimelineIO, yt-dlp · uv, pnpm · ruff, pyright, biome · pytest, vitest.

```powershell
# Rdzeń
cd core
uv run python -m studioflow_core --no-browser
uv run pytest -q
uv run ruff check .. ; uv run ruff format --check .. ; uv run pyright

# Wtyczka (każda ma własny venv)
cd plugins/graphics
uv run pytest -q

# UI
cd apps/desktop
pnpm install
pnpm dev          # proxy /api -> 127.0.0.1:8765
pnpm test
pnpm lint
pnpm run build    # potrzebne też do renderu grafik
pnpm run gen:api  # typy API z OpenAPI rdzenia (nie pisać ręcznie)
```

Konwencje:
- Kod, komentarze i commity są po angielsku; dokumentacja i teksty UI po polsku (przez i18n).
- Decyzja zmieniająca architekturę lub stos wymaga nowego ADR w `docs/adr/`.
- Czas montażowy liczymy wyłącznie jako `RationalTime` z jawnym fps, nigdy jako float.
- Po zmianie szablonu grafiki: `pnpm run build`, potem skopiuj `dist/motion-catalog.json` do `core/tests/fixtures/`.

## Dokumentacja

- [ARCHITEKTURA.md](ARCHITEKTURA.md): koncepcja produktu, architektura, roadmapa.
- [docs/adr/](docs/adr/): decyzje architektoniczne:
  - [0001 Pierwsza wersja: VOD → rolka](docs/adr/0001-pierwsza-wersja-vod-do-rolki.md)
  - [0002 Grafiki v1](docs/adr/0002-grafiki-v1.md)
  - [0003 Clip Radar, autopilot i LLM](docs/adr/0003-clip-radar-autopilot-llm.md)
  - [0004 Grafiki v2: silnik motion](docs/adr/0004-grafiki-v2-motion.md)
  - [0005 Napisy kinetyczne](docs/adr/0005-napisy-kinetyczne.md)
  - [0006 Surówka z dysku → rolka](docs/adr/0006-surowka-do-rolki.md)
  - [0007 Asystent montażu i efekty](docs/adr/0007-asystent-i-efekty.md)
- [docs/plan-ulepszen.md](docs/plan-ulepszen.md): ranking ulepszeń i kolejność sesji.
- [docs/spikes.md](docs/spikes.md): pomiary stanowiska docelowego (Etap 0).
- [docs/dla-brata.md](docs/dla-brata.md): instrukcja dla montażysty i lista rzeczy do sprawdzenia.

## Bezpieczeństwo i prywatność

- Rdzeń nasłuchuje tylko na `127.0.0.1` i wymaga tokenu sesji.
- Klucze API przechowuje wyłącznie Menedżer poświadczeń Windows (`keyring`), nigdy pliki, baza, logi ani repozytorium. Wtyczka dostaje tylko sekrety zadeklarowane w swoim `plugin.toml`.
- Płatne kroki AI pokazują kosztorys przed uruchomieniem i pilnują miesięcznego budżetu.
- Materiały klientów, surowe wyniki pomiarów i filmy referencyjne nie trafiają do repozytorium (`.gitignore`).
- Klipujemy tylko materiały, do których klient ma prawa.

---

© 2026 Ernest Bytnar. Repozytorium prywatne, wszelkie prawa zastrzeżone.
