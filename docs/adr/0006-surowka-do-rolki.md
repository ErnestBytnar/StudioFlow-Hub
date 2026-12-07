# ADR 0006: Surówka z dysku → rolka (Rough Cut Engine v1)

- Status: **zaakceptowana** (2026-12-07; wymaganie użytkownika, plan w ARCHITEKTURA.md §7, Etap 5)
- Data: 2026-12-07
- Powiązane: [ADR 0001](0001-etap1-vod-do-rolki.md), [ADR 0004](0004-grafiki-v2-motion.md), [ADR 0005](0005-napisy-kinetyczne.md)

## Kontekst

Brat dostaje od klientów surowe nagrania z aparatu (np. Marek: gadająca głowa, kilka ujęć, duble, pauzy, „yyy”). Trzeba je pociąć i zmontować profesjonalnie. Użytkownik chce automatu, a tam, gdzie się nie da, automatu, który robi większość, a brat tylko zatwierdza.

## Decyzja

1. **Cięcie bez AI z czasów słów** (wtyczka `sf.roughcut`, `roughcut.plan@1`, CPU, bez sieci):
   - **pauzy** dłuższe niż `max_pause_ms` (220 ms) są cięte do tej długości (jump cut). Fragment zaczyna się i kończy 70 ms od słowa;
   - **wypełniacze**: słowa „yyy/eee/hmm/em…”, jeśli Whisper je zapisze. Zwykle ich nie zapisuje, ale wtedy leżą w pauzie między słowami, którą pkt 1 i tak wycina;
   - **duble**: zdanie powtórzone w ciągu 3 kolejnych zdań (fałszywy start albo drugie podejście, ten sam początek, podobieństwo słów ≥ 0,6) wypada, a zostaje późniejsze;
   - wynik: `keep` (zakresy źródła w ms, po kolei) i `removed` z powodem (`silence|filler|retake`) i tekstem, do przeglądu przez brata.
2. **Ta sama rolka, ten sam edytor.** Surówka to kolejny punkt startu rolki (jak VOD z YouTube). Plan cięć trafia do rolki, a reszta przepływu (styl klienta, napisy, grafiki, MP4/Resolve) się nie zmienia.
3. **Kolejne kroki integracji:**
   1. ~~Cięcia w rolce~~ (zrobione 2026-12-07):
      - `media.cuts`: zachowane zakresy źródła w ms, wyrównane do klatek, wewnątrz `in_ms..out_ms`. `media.cut_removed`: co wycięto i dlaczego;
      - API: `POST/DELETE /api/reels/{id}/roughcut`, przepis `reel-roughcut`;
      - compose: `segments` → OTIO z jednym klipem na część na każdej ścieżce. Bridge wstawia każdą część osobno;
      - render ekspresowy czyta źródło raz (`select` po numerach klatek), dźwięk to `atrim` + 4 ms fade + `concat`, żeby cięcia nie klikały.
   2. ~~Mapowanie czasu~~ (zrobione 2026-12-07):
      - jedno mapowanie: `core/.../services/timemap.py`, a w UI `lib/timemap.ts`;
      - początki części w rolce liczone z pełnych klatek, tak samo jak w OTIO;
      - napisy i grafiki przemapowane przy cięciu (ręczne poprawki zostają);
      - plan grafik i przeliczenie napisów dostają transkrypt w czasie rolki (wycięte słowa pominięte);
      - podgląd przeskakuje wycięte fragmenty (sprawdzane co klatkę animacji).
   3. ~~Punch-in na cięciach~~ (zrobione 2026-12-07):
      - `ReelSpec.cut_zoom` (domyślnie 1,15; 1 = bez) daje co drugiej części mniejszy kadr warstw `face`/`main`, wyśrodkowany poziomo i zakotwiczony na 40% wysokości (oczy, nie broda). Wykres się nie przybliża;
      - kadr jest zapisany w metadanych każdego klipu OTIO (`zoom_crop`, `piece_zoom` w `reel_otio`, lustro w UI: `zoomCrop`, `pieceZoom`);
      - render ekspresowy: `split` + drugi crop nakładany `overlay` z `enable` na czas przybliżonych części;
      - Resolve: Zoom/Pan klipu w Inspektorze, z kadru danej części.
   4. ~~Przegląd w edytorze~~ (zrobione 2026-12-07):
      - lista wyciętych fragmentów (duble, wypełniacze, pauzy ≥ 1 s), wirtualizowana, w kolorze AI i przekreślona;
      - klik przewija podgląd; „Przywróć” (`POST /api/reels/{id}/roughcut/restore`) dokłada zakres do `cuts`, przemapowuje napisy i grafiki i przelicza napisy tylko w przywróconym zakresie (`relayout` z `merge_range`), więc ręczne poprawki gdzie indziej zostają;
      - do zrobienia: niepewne cięcia jako markery w Resolve, ręczne wycięcie zaznaczonych słów.
   5. Wiele plików naraz: zrobione 2026-12-07 w wersji „łączenie”.
      - Źródło `kind: "files"` (`paths` po kolei). `ingest.source@1` łączy pliki demuxerem concat FFmpeg **bez ponownego kodowania**: sprawdza zgodność kodeka, rozmiaru, kl./s, formatu pikseli, obrotu i dźwięku, obrót z ZV-E10 II jest zachowany, a oryginały zostają nietknięte.
      - Dalej rolka to jedno źródło, więc transkrypcja, cięcie, podgląd i Resolve działają bez zmian.
      - Koszt: miejsce na dysku równe sumie plików. W Resolve oś wskazuje na połączony plik, a nie na oryginały.
      - Natywne wiele źródeł w OTIO (każde ujęcie jako osobny klip oryginału) to możliwy krok później, jeśli brat będzie tego potrzebował.
      - Zostaje: muzyka z duckingiem.
   6. ~~Kolor S-Log3 i głośność~~ (zrobione 2026-12-07, poza głośnością w Resolve):
      - `ReelSpec.color` (`input`: `rec709`/`slog3`, `exposure` ±2 EV) i `ReelSpec.audio` (`loudness` w LUFS, domyślnie −14, `None` = bez zmian; `voice`: górnoprzepustowy 80 Hz + lekka kompresja). Oba są częścią formatu klienta;
      - jedna konwersja S-Log3/S-Gamut3.Cine → Rec.709 z opublikowanych wzorów Sony (własny LUT, bez licencji): `plugins/reel/color.py` pisze `.cube` 33³ w compose i zapisuje go w metadanych OTIO (`color.lut`); lustro do podglądu `lib/color.ts`, wspólne wektory testowe;
      - krzywa: wzmocnienie 1,4 i miękkie ramię Reinharda z bielą 8,0 (szarość 18% → 44% Rec.709), bez twardego obcinania świateł. To neutralna baza, „look” klienta zostaje w Resolve;
      - render ekspresowy: `lut3d` (tetraedrycznie) po kadrowaniu i skalowaniu każdej warstwy (4× mniej pikseli niż na 4K); głośność w dwóch przejściach `loudnorm` (pomiar → `linear=true`, −1 dBTP);
      - Resolve: most kopiuje `.cube` obok mediów i daje `SetLUT(1, …)` na każdym klipie kamery; gdy wersja Resolve tego nie przyjmie, ostrzeżenie ze ścieżką pliku. Dźwięk w Resolve na razie bez normalizacji (stem audio później);
      - pomiar na PC deweloperskim (libx264, rolka 18,6 s z 4 części, źródło 4K H.264 4:2:2 10-bit): render 12,9 s → 20,2 s z LUT-em i głośnością.
   7. ~~Cięcie z formatu~~ (zrobione 2026-12-07): `ReelSpec.auto_cut` = `off` / `pauses` (pauzy i wypełniacze, dla streamów: celowe powtórzenia to nie duble) / `all` (także duble). Uruchamiane zaraz po przygotowaniu (`roughcut.plan@1` z `retakes`), a autopilot kontynuuje po cięciu, więc grafiki są planowane na pociętej rolce.
   8. ~~Markery w Resolve~~ (zrobione 2026-12-08): rdzeń (`resolve_markers`) zamienia wycięte fragmenty (`cut_removed`, przez `timemap.seam`), grafiki i niesprawdzone napisy na markery w czasie rolki. Trafiają do dokumentu OTIO (`tracks.markers`, kolor Resolve w metadanych SF), a most stawia je z `customData = "sf:<rolka>:<marker>"`, jeden na klatkę.
   9. Opcjonalnie LLM (`llm.structured@1`): podział długiego nagrania na kilka rolek i hook na początek; propozycje do akceptacji.

## Konsekwencje

- Cięcie bez AI jest darmowe, powtarzalne i testowalne. Jakość zależy od czasów słów z Whispera (`large-v3-turbo`, wyrównanie słów). Dla materiału z aparatu transkrypcja całości to kolejka nocna albo bezczynny GPU (ARCHITEKTURA §2.6).
- Test na płynnej wypowiedzi ze streamu (51,6 s): wycięte 3 pauzy (1,2 s), zero fałszywych dubli.
- Rolka z cięciami ma czas rolki różny od czasu źródła. Mapowanie czasu musi być jedno i wspólne dla podglądu, renderu i Resolve (pkt 3.2).
