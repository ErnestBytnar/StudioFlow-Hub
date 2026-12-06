# Etap 0 — wyniki spike'ów

Testy stanowiska: [`spikes/etap0/`](../spikes/etap0/README.md). Brat uruchamia `1_TESTY_GLOWNE.bat` i `2_MONITOR_MONTAZU.bat` i odsyła dwa pliki ZIP. Wyniki z jego komputera wpisujemy niżej.

## Wnioski z przygotowania testów (2026-12-06, maszyna deweloperska)

Te obserwacje wpływają na architekturę jeszcze przed wynikami z komputera brata:

1. **FFmpeg a sterownik NVIDIA.** Nocny build FFmpeg (BtbN master) wymaga do NVENC sterownika NVIDIA **≥ 610**, a stabilny 8.1 **≥ 570**. Przy starszym sterowniku NVENC zwraca tylko `Invalid argument`, a wymaganą wersję widać dopiero w logu `-v verbose`.
   → Hub musi dołączać **stabilny** build FFmpeg i przy onboardingu porównywać wersję sterownika z wymaganiem NVENC, z czytelnym komunikatem „zaktualizuj sterownik”.
2. **FFmpeg po cichu wraca do dekodowania programowego.** Przy `-hwaccel d3d11va` i nieobsługiwanym profilu (np. 4:2:2 10-bit) FFmpeg kończy z kodem 0, ale dekoduje na CPU.
   → Media Doctor ocenia dekodowanie sprzętowe wyłącznie po **formacie klatek na wyjściu** (`cuda` / `qsv` / `d3d11`), nigdy po kodzie wyjścia.
3. **yt-dlp + YouTube**: pobieranie metadanych, komentarzy, wykresu „Most replayed” i fragmentów (`--download-sections`) w formatach H.264/AAC, AV1/AAC, AV1/Opus, VP9/Opus działa przy yt-dlp z Deno w PATH.
   → Wtyczka `ingest.ytdlp` dostarcza Deno razem z yt-dlp i aktualizuje oba osobnym kanałem.
4. **Import API Resolve**: oficjalny `DaVinciResolveScript.py` bywa niezgodny z nowszym Pythonem. Test próbuje kolejno Pythona 3.12 → 3.11 → 3.10 → 3.13 (przez `uv`) i alternatywnie ładuje `fusionscript.dll` bezpośrednio.
   → Wersja Pythona dla Resolve Bridge zostanie ustalona z wyników brata.

## Wyniki z komputera brata

Źródło: `StudioFlow_Etap0_Testy_20261206_1655.zip` i `StudioFlow_Etap0_Monitor_20261206_1716.zip` (2026-12-06). Surowe pliki nie trafiają do repo (zawierają dane klienta), są w `.gitignore`.

### Stanowisko (potwierdzone pomiarem)

| Element | Wynik |
|---|---|
| CPU | **Intel Core i7-14700** (bez K), 20 rdzeni / 28 wątków. Grafika **Intel UHD 770 widoczna i aktywna** |
| RAM | 32 GB (2×16 GB DDR4-3200) |
| GPU | RTX 4060 8 GB, sterownik **610.88** (wystarcza dla każdego buildu FFmpeg z NVENC) |
| Resolve | **Studio 21.1.0.17**, baza Disk, 84 projekty w bieżącym folderze; brak własnych presetów renderu (same domyślne) |
| Dyski | 1× NVMe 1 TB (C:, **85 GB wolne**); materiał na **zewnętrznym USB SSD ADATA SE880 1 TB (D:, 7 GB wolne!)**; USB HDD 1 TB (E:, 54 GB wolne); czytnik kart |
| Aparat (plik z karty) | XAVC S 4K: **H.264 High 4:2:2 10-bit**, 25p, ~150 Mbit/s, PCM 16-bit stereo, timecode w strumieniu danych, **obrót 90° (nagrywa w pionie)**; profil S-Log3 wg ankiety (nieoznaczony w strumieniu, metadane XML nie zostały skopiowane z karty) |

### Wyniki spike'ów

| # | Pytanie | Wynik | Wniosek |
|---|---|---|---|
| 1 | Połączenie z Resolve 21 (tryb A) | ✅ Python **3.12** + oficjalny `DaVinciResolveScript`, `scriptapp` 3,5 ms; proste wywołania ~0,1 ms | Bridge na Pythonie 3.12; API wystarczająco szybkie na „gadatliwy” Bridge |
| 2 | Dokumentacja API v21 | ⚠️ `Developer/Scripting/README.txt` **nie istnieje** w v21 (folder jest, moduł działa). Są nowe foldery: `OGraf HTML Templates`, `Fusion Templates`, `Fusion Fuse` | Znaleźć nową lokalizację dokumentacji; sprawdzić, czym jest wsparcie **OGraf (szablony grafiki HTML)** – potencjalnie kluczowe dla grafik |
| 3 | Dekodowanie 4:2:2 10-bit | **H.264 4:2:2: nie dekoduje sprzętowo nic** (ani NVIDIA, ani Intel). **HEVC 4:2:2: Intel QSV TAK.** CPU dekoduje 4K H.264 4:2:2 w 3,4× czasu rzeczywistego; odtwarzanie w Resolve oceniono jako płynne | Rekomendacja dla brata: **XAVC HS (H.265) 4:2:2 10-bit** zamiast XAVC S → dekodowanie przez Quick Sync i mniejsze pliki. Na razie proxy niekonieczne przy prostych timeline'ach |
| 4 | Formaty YouTube w Resolve | Wideo H.264, AV1, VP9 importuje się i odtwarza płynnie. **Dźwięk Opus (MKV/WebM) – 0 kanałów audio w Resolve** | Ingest z YouTube: zawsze audio **AAC** (format `ba[acodec^=mp4a]`) albo transkod Opus → AAC/PCM; wideo może być najlepsze (AV1/VP9 do 1440p) |
| 5 | Roundtrip timeline | OTIO: klipy ✅, markery ✅, napisy ❌. FCPXML 1.8/1.9 i FCP7 XML: klipy ✅, **markery ❌**, napisy ❌. FCPXML 1.10 eksportuje się jako **pakiet (folder)** | **OTIO** potwierdzone jako format wymiany; napisy zawsze przez API, nie przez pliki |
| 6 | Text+ przez API | ✅ 30/30 wstawionych i z ustawionym tekstem, **~67 ms na napis** (wstawienie 39 ms + tekst 28 ms) | Natywne animowane napisy przez Text+/szablon Fusion są realne (200 napisów ≈ 15 s) |
| 7 | Whisper | ❌ Brak wyników. Środowisko działa (ctranslate2 4.9.2 widzi RTX 4060, `int8_float16` dostępne), ale proces zakończył się przy pierwszej konfiguracji, zanim zapisał jakikolwiek wynik. Wyjątek Pythona zostałby zapisany, więc to najpewniej twardy crash natywny (ładowanie modelu/CUDA, np. DLL cuDNN). stderr nie był przechwytywany | Powtórzyć z przechwyceniem stderr i kodu wyjścia, każda konfiguracja w osobnym procesie (pakiet uzupełniający) |
| 8 | VRAM Resolve przy montażu (16,5 min) | Resolve zajmuje **4,4–7,1 GB** (mediana 4,9). Wolne: mediana **3,3 GB**, najgorsze 10% czasu **1,1–1,5 GB**. Resolve RAM do **10 GB**, wolny RAM min. 7,4 GB. CPU średnio 14%, max 74%. Dekoder NVIDIA prawie nieużywany, Quick Sync nieużywany | Budżet GPU dla Hub w trybie „Montuję” praktycznie **zero** – AI na GPU tylko przy wolnym Resolve / w nocy, inaczej CPU lub chmura. CPU i RAM mają duży zapas |
| 9 | Kodowanie (1080p30, kl./s) | NVENC H.264 **366**, HEVC 353, AV1 349; QSV H.264 146, HEVC 98, AV1 – brak; x264 veryfast 417. **Proxy NVENC z pliku 4:2:2 nie powstało** (h264_nvenc nie przyjmuje 4:2:2 10-bit bez jawnej konwersji `-pix_fmt yuv420p`); proxy CPU: 3,2× czasu rzeczywistego | Wtyczka proxy zawsze wymusza `-pix_fmt` zgodny z enkoderem |
| 10 | Panel Workflow Integration | Dostępny w Studio 21: pluginy Electron (sandbox + context isolation od 19.0.2), API JavaScript z Promise, przykłady i skrypty JS w instalacji | Panel w Resolve wykonalny; budować wg `SamplePlugin` (sandbox) |

### Inne ustalenia z testu API

- **Polskie znaki** w markerach, metadanych i eksporcie OTIO przechodzą poprawnie (ą ć ę ł ń ó ś ź ż).
- `AppendToTimeline` z `trackIndex` + `recordFrame` umieszcza klip **dokładnie** we wskazanej klatce i na wskazanej ścieżce, więc B-roll i grafiki mogą być pozycjonowane precyzyjnie.
- Właściwości transformacji klipu (Pan/Tilt/Zoom/Crop/Rotation/Anchor/Opacity/CompositeMode/DynamicZoom…) działają przez `SetProperty`. Dostępne klucze: 32.
- Markery z `customData` (zapis, odczyt, wyszukiwanie, aktualizacja) działają, więc protokół markerów-komend jest wykonalny.
- `SetThirdPartyMetadata` działa, czyli możemy zapisywać ID StudioFlow w klipach.
- **`LinkProxyMedia` zwróciło `false`.** Najpewniej proxy nie miało timecode'u źródła (04:44:26:22) i obrotu. Do powtórzenia z proxy zachowującym timecode.
- **SRT przez `AppendToTimeline` nie trafia na ścieżkę napisów** (zwraca element, ścieżka pusta). Napisy trzeba wstawiać inaczej (do zbadania: `ImportIntoTimeline`, natywne `CreateSubtitlesFromAudio`, Text+).
- Render przez API z kodekiem **H264_NVIDIA** działa (50 klatek w 0,7 s), ale **`SetRenderSettings` trwało 8,3 s**, więc wywołań renderu trzeba wykonywać jak najmniej.
- Domyślny fps nowego projektu u brata to **24**, a materiał ma 25 fps. Projekty tworzone przez Hub muszą ustawiać fps z materiału lub profilu klienta.

### Ankieta (skrót)

- Shorty z **livestreamów** (np. 2 h 42 min, PL, z zapisem czatu na żywo) oraz z **własnych klipów z aparatu (2–3 min, pion, 4K S-Log3)**.
- **3 klientów** o podobnych wymaganiach: formaty pionowe, rolki, napisy, drobne grafiki (ikonki). **20–30 shortów tygodniowo**, do tego 2–3 dłuższe filmy miesięcznie (vlogi, edukacyjne, kursy).
- **Najbardziej męczy: szukanie grafik, tworzenie grafik, animacja napisów, animacja grafik.**
- Napisy słowo po słowie, bez emoji, robione wbudowanym auto-caption w Resolve.
- Platformy: YT Shorts, TikTok, Reels. Dostarczanie: WeTransfer / Google Drive.
- Budżet na płatne AI: **100 zł/mies.** Języki: **polski i angielski**.
- „Głównie montuję rolki w tym samym stylu, dużo formatów się powtarza.”

### Do powtórzenia / doprecyzowania (pakiet uzupełniający)

1. Whisper (z logowaniem błędów).
2. `LinkProxyMedia` z proxy zachowującym timecode i obrót.
3. Lokalizacja dokumentacji API w v21 + zawartość `OGraf HTML Templates` i `Fusion Templates`.
4. Wstawianie napisów na ścieżkę napisów przez API, odczyt napisów z auto-caption Resolve (tekst + czasy).
5. Pytania do brata o grafiki i animację napisów (co konkretnie zajmuje czas, przykładowe rolki każdego klienta).

### Odpowiedzi brata po wynikach (2026-12-06)

- Może nagrywać w **H.265 (XAVC HS)**.
- Kupuje dodatkowy dysk 1 TB.
- Grafiki bierze z internetu. Branża klientów to **crypto** (wykresy, logotypy).
- Typowa rolka: **VOD z YouTube → wycięta twarz klienta + jego wykres pod spodem + animowane napisy i animacje**. Czasem nagrania ekranu z platformy giełdy.
- Decyzja: Etap 0b pominięty, od razu pierwsza wersja „VOD → rolka” ([ADR 0001](adr/0001-pierwsza-wersja-vod-do-rolki.md)).
