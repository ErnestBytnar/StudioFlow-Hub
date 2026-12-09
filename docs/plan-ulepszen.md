# Plan ulepszeń: StudioFlow Hub jako główne narzędzie brata

- Data: 2026-12-07, uzupełnienie 2026-12-08 (§7: asystent i efekty, [ADR 0007](adr/0007-asystent-i-efekty.md))
- Tryb: analiza i plan. Kod bez zmian.
- Podstawa:
  - ARCHITEKTURA §2.6, §4, §5, §7; ADR 0001–0006;
  - `docs/dla-brata.md`, `docs/spikes.md`;
  - kod: `ReelEditor`, `PreviewCanvas`, `GraphicsPanel`, `services/reels.py`, `services/radar.py`, `recipes/`, wtyczki `reel`, `ingest-ytdlp`, `resolve-bridge`, `transcribe-whisper`;
  - pomiar trzech rolek referencyjnych z katalogu głównego repo.

## 0. Legenda i założenia

- **[Z] zmierzone**: pomiar, test albo fakt odczytany z kodu (z miejscem, skąd pochodzi).
- **[S] szacowane**: ocena bez pomiaru, do potwierdzenia u brata.
- **Brakuje pomiaru najważniejszej liczby**: ile brat dziś pracuje nad jedną rolką bez Huba.
  - Nie mamy nagrania ekranu (pytanie 3 z ARCHITEKTURA §9).
  - Dlatego „zysk” niżej to minuty, które zostają bratu **po obecnej wersji Huba**, a nie oszczędność względem pracy bez Huba.
- Założenia [S] do przeliczeń:
  - 25 rolek tygodniowo;
  - ok. 15 z livestreamów (scenariusz a) i ok. 10 z aparatu (scenariusze b i c);
  - po ok. 1/3 rolek na każdego klienta.
- Koszt: **S** to 1 sesja, **M** to 2–4 sesje, **L** to ponad 4 sesje (jedna osoba z Claude Code).

## 1. Scenariusze krok po kroku

### a) Livestream Kleina z YouTube (2 h) → 5 rolek (Radar + Autopilot)

| Krok | Kliknięcia | Czekanie | Ręczne poprawki |
|---|---|---|---|
| Radar: link, format, liczba 5, długość, autopilot, cel (MP4/Resolve), próg, „Szukaj” | ok. 9 [S] | – | – |
| Skan z napisami YouTube | – | 48 s na 65 min [Z: ADR 0003] → ok. 1,5–2 min na 2 h [S] | – |
| Skan bez napisów (zaraz po streamie) | – | całość na CPU: 40 min na 84 min [Z]; same okna kandydatów: ok. 15–20 min [S] | – |
| Ocena AI (Gemini) | 0 | ok. 1 min [S]; prawdziwe wywołanie nigdy niesprawdzone [Z: ADR 0003] | – |
| Autopilot: 5 × (pobranie fragmentu, Whisper, napisy, grafiki, render) | 0 | 168 s na rolkę na PC deweloperskim [Z]; 2 workery, ASR po kolei [Z: `jobs/engine.py`] → 8–12 min [S] | – |
| Przegląd każdej rolki: otwarcie, 2 odtworzenia, nazwy coinów w napisach, granice, grafiki | 15–25 na rolkę [S] | ponowny render 1–2 min [S] | 6–8 min na rolkę [S] |

Tarcie znalezione w kodzie:

1. **Hook z radaru nie trafia na rolkę.**
   - Autopilot przekazuje `hook` do rolki (`radar.py:260`), ale `reels.py` go nie używa [Z].
   - Brat dokłada „Tytuł na start” ręcznie.
2. **Fragment pobierany jest co do sekundy** (`--download-sections *start-end`, `ingest_plugin.py`) [Z].
   - Lepszy start 2 s wcześniej oznacza nową rolkę: ponowne pobranie i transkrypcję.
3. **Autopilot nie tnie pauz ani „yyy”** wewnątrz momentu [Z: `_autopilot_continue`].
   - Rolki ze streamu są wolniejsze niż wzorce.
4. **Każdą z 5 rolek otwiera się osobno z listy.**
   - W edytorze jedynym skrótem jest Spacja [Z: `ReelEditor.tsx:245`].
   - Nie ma J/K/L, I/O, A/X ani przejścia do następnej rolki.
5. Każda rolka osobno ładuje model Whispera, chociaż radar mógł już przetranskrybować te okna [Z: `reel-prepare.yaml`].

**Razem [S]**: ok. 35–50 min aktywnej pracy i 15–30 min czekania na 5 rolek.

### b) Surówka Marka z aparatu (S-Log3, pion, duble, kilka plików) → 2 rolki

| Krok | Kliknięcia | Czekanie | Ręczne poprawki |
|---|---|---|---|
| Kopiowanie z karty (poza Hubem) | Eksplorator | 2–3 min na 3–5 GB [S] | – |
| Nowa rolka: „Plik z dysku”, wklejenie ścieżek (Shift+PPM → „Kopiuj jako ścieżkę”) | ok. 6 [S] | – | – |
| Łączenie plików (bez kodowania) i transkrypcja na CPU | – | łączenie 0,5–1 min [S]; Whisper ok. 0,5× czasu nagrania [Z: 40 min na 84 min] | – |
| „Wytnij pauzy i duble”, przegląd, przywrócenie 2–5 fragmentów | 5–10 [S] | sekundy | 2–4 min [S]; wykrywanie dubli niesprawdzone na prawdziwej surówce [Z] |
| Druga rolka z tego samego nagrania: znowu wklejenie ścieżek i zakres | ok. 8 [S] | nowa transkrypcja innego zakresu [S] | – |
| Styl Marka, zatwierdzenie napisów, „Zaproponuj” grafiki | 5–10 | – | 2–3 min [S] |
| **Kolor**: Hub nie ma korekcji S-Log3 [Z: brak LUT w kodzie], więc MP4 wychodzi szary | – | – | rolka musi iść do Resolve |
| Resolve: LUT i korekta na 10–30 klipach po cięciach, normalizacja dźwięku, render | – | render 1–2 min [S] | 4–7 min [S] |

**Razem na rolkę [S]**: 15–20 min aktywnej pracy i 6–8 min czekania. Tryb ekspresowy jest dla Marka bezużyteczny, dopóki nie ma koloru.

### c) Klip MaxData 2–3 min → rolka z grafikami → poprawki w Resolve

| Krok | Kliknięcia | Czekanie | Ręczne poprawki |
|---|---|---|---|
| Nowa rolka z pliku, format MaxData | ok. 5 | transkrypcja ok. 1,5 min [S] | – |
| Styl MaxData, poprawa i zatwierdzenie napisów | 3–5 | – | 2–3 min [S] |
| „Zaproponuj” grafiki | 1 | sekundy | Reguły reżysera są pod crypto: coiny, ceny, liczby [Z: `director.py`]. Przy temacie makro/geopolityka (jak we wzorcu: Trump, Iran, ropa) proponuje mało [S] |
| Przebitki, wycinanki, stocki, mapy, karty wideo | – | – | **20–40 min [S], wszystko poza Hubem** |
| Wysyłka do Resolve | 1 | ok. 1 min [S] | – |
| Literówka w napisie zauważona w Resolve | – | – | Napisy to jedna warstwa wideo z alfą [Z]. Poprawka w Hubie i ponowna wysyłka tworzą **nowy** timeline [Z: dla-brata §5], więc pracę z Resolve trzeba przenieść: 2–5 min [S] |

**Razem na rolkę [S]**: 30–50 min, z czego Hub oszczędza głównie napisy i część grafik.

## 2. Porównanie z rolkami referencyjnymi

Pliki to fragmenty z portfolio (prawdopodobnie przekodowane przez hosting), więc głośność to tylko wskazówka.

| Cecha | Marek | Klein | MaxData |
|---|---|---|---|
| Plik | 20,2 s, 1080×1920, 30 kl./s [Z] | 15,6 s, 1080×1920, 30 kl./s [Z] | 14,8 s, 1080×1920, 30 kl./s [Z] |
| Twarde cięcia (scene > 0,3) | 3 przejścia na 20 s (1,7–2,0 s; 8,4 s; 12,5 s) [Z] | 0 [Z] | 1 przejście (9,3 s) [Z] |
| Rytm | przybliżenia i zmiany ujęć między cięciami [Z: klatki] | ruch logo i nagłówków | prawie każda sekunda to nowa grafika [Z: klatki] |
| Głośność zintegrowana | −23,3 LUFS [Z] | −30,7 LUFS [Z] | −22,4 LUFS [Z] |
| Napisy | szeryf czerwony + kinetyczny biały/pomarańczowy ✅ (looks) | nagłówek + podpis szeryfowy ✅ | biały + turkusowe wersaliki ✅ |
| Grafiki | tier lista ✅, logo produktu (TradingView) ◐ | ranking z lecącymi logo ✅ | ikony ludzi ◐, karta wideo z neonową ramką ❌ (w planie) |
| Przebitki | okładka książki nad głową ❌, stock pełnoekranowy ❌ | brak | wycinanki zdjęć ❌, flaga/mapa ❌, obiekty 3D ❌, stock (statek) ❌ |
| Kolor | gradowany, ciepła skóra, głęboka czerń ❌ (S-Log3 bez korekcji) | naturalny | gotowe obrazy |
| Pokrycie przez Hub [S] | 60–70% | ok. 90% | 25–35% |

Wnioski:

1. Rytm wzorców nie bierze się z gęstych cięć, tylko z ciągłego ruchu: grafik, przebitek i przybliżeń.
   - Klein: zero cięć.
   - Marek i MaxData: 1–3 przejścia na 15–20 s.
2. **Największa luka to przebitki i wycinanki** (MaxData, częściowo Marek). To jest dokładnie „szukanie i tworzenie grafik” z ankiety.
3. Kolor (Marek) i głośność to braki techniczne, przez które rolka z Huba nie jest „gotowa do oddania” bez Resolve.

## 3. Ulepszenia w grupach

Format: problem z przykładem · rozwiązanie · zysk tygodniowo · koszt · ryzyko · czy ADR.

### A. Tarcie w pracy

**A1. Hook z radaru na ekranie**
- Problem: AI pisze hook („Nikt wam tego nie powie”), a rolka go nie pokazuje [Z: `reels.py` nie czyta `hook`]. Brat dodaje „Tytuł na start” ręcznie.
- Rozwiązanie: szablon `hook_title` na 0–2,5 s z tekstem hooka.
  - W autopilocie zatwierdzony od razu.
  - Przy „Zrób rolkę” jako fioletowa propozycja.
- Zysk: ok. 15 min [S]. Koszt: S. Ryzyko: niskie. ADR: nie.

**A2. Zapas ±10 s przy pobieraniu fragmentu**
- Problem: rozszerzenie momentu o 2 s wymaga nowej rolki, czyli ok. 3–4 min czekania [S], bo pobierany jest dokładnie zakres [Z].
- Rozwiązanie: pobierać i transkrybować z zapasem. `in/out` ustawione na moment, a przycinanie i rozszerzanie w zapasie działa od ręki.
- Zysk: 10–20 min [S]. Koszt: S. Ryzyko: niskie (klucze cache). ADR: nie.

**A3. Przegląd rolek z klawiatury (Triage)**
- Problem: 5 rolek z autopilota otwiera się po kolei z listy; jedyny skrót to Spacja [Z].
- Rozwiązanie: widok „Przegląd” odtwarzający rolkę za rolką, ze skrótami:
  - `A` gotowa, `X` odrzuć, `E` edytuj;
  - `I`/`O` i `[`/`]` granice, `J`/`K`/`L`.
  - Plus skróty NLE w edytorze (ARCHITEKTURA §5.1, §5.2).
- Zysk: 20–30 min [S]. Koszt: M. Ryzyko: niskie. ADR: nie.

**A4. Wybór plików i karty bez wklejania ścieżek**
- Problem: UI w przeglądarce nie zna ścieżek, więc brat kopiuje je z Eksploratora [Z: pole tekstowe].
- Rozwiązanie: przeglądarka dysków w Hubie (rdzeń listuje foldery) oraz „Karta/folder”: klipy z aparatu pogrupowane w sesje po czasie nagrania. W Tauri dochodzi natywne okno.
- Zysk: ok. 10 min [S]. Koszt: S (folder) / M (sesje z karty). Ryzyko: niskie. ADR: nie.

**A5. Jedno nagranie → kilka rolek**
- Problem: druga rolka z tej samej surówki to ponowne ścieżki, zakres i transkrypcja [S].
- Rozwiązanie:
  - „Podziel na rolki”: zaznaczasz zakresy w transkrypcie albo LLM proponuje podział pod długość formatu;
  - rolki dzielą źródło i transkrypt;
  - do tego „Duplikuj rolkę”.
- Zysk: 15–20 min [S]. Koszt: M. Ryzyko: niskie. ADR: nie (rozszerzenie ADR 0006, pkt 4).

**A6. Cofnij/ponów (Ctrl+Z)**
- Problem: klik w styl klienta kasuje ręczne poprawki napisów [Z: ostrzeżenie w dla-brata §2], a cofania nie ma [Z].
- Rozwiązanie: stos zmian rolki (spec, napisy, grafiki, cięcia) w UI.
- Zysk: 5–10 min i mniej nerwów [S]. Koszt: M. Ryzyko: niskie. ADR: nie.

**A7. Wycinanie zaznaczonych słów (montaż tekstem)**
- Problem: zły fragment w środku surówki da się wyciąć tylko w Resolve [Z: Hub ma tylko automat i przywracanie].
- Rozwiązanie: zaznaczenie słów w napisach → „Wytnij” (te same `media.cuts`).
- Zysk: 10–15 min [S]. Koszt: S–M. Ryzyko: niskie. ADR: nie (ADR 0006 „Dalej”).

### B. Jakość montażu

**Q1. Kolor S-Log3 → Rec.709**
- Problem: ZV-E10 II nagrywa S-Log3 [Z: ankieta], a Hub nie ma żadnej korekcji [Z]. MP4 jest szary; w Resolve trzeba gradować 10–30 klipów po cięciach. Wzorzec Marka ma ciepły, kontrastowy obraz [Z: klatki].
- Rozwiązanie:
  - w formacie ustawienie „Materiał: S-Log3” (stream go nie oznacza [Z: spikes]);
  - własny plik `.cube` wyliczony z opublikowanych wzorów S-Log3/S-Gamut3.Cine (bez problemu z licencją LUT-ów Sony);
  - tryb ekspresowy: `lut3d` w FFmpeg przed kadrowaniem; podgląd w Hubie z tym samym LUT;
  - Resolve: `SetLUT` lub `SetCDL` na każdym klipie (do sprawdzenia w tabeli możliwości v21), awaryjnie tylko podpowiedź;
  - opcjonalnie lekki „look” klienta (kontrast, nasycenie).
- Zysk: ok. 30 min [S] i ekspresowe rolki Marka bez Resolve. Koszt: M. Ryzyko: średnie (API LUT w v21 niesprawdzone, wierność koloru). ADR: nie (ADR 0006, pkt 5).

**Q2. Głośność −14 LUFS i czysty głos**
- Problem: render nie rusza dźwięku (`-c:a aac` bez filtrów) [Z]. Wzorce mierzą −22…−31 LUFS [Z], więc docelowy poziom klientów jest do potwierdzenia. Rolki ze streamów i z aparatu mają różny poziom.
- Rozwiązanie:
  - dwuprzebiegowy `loudnorm` (pomiar w cache) do −14 LUFS i −1 dBTP w MP4;
  - dla aparatu filtr górnoprzepustowy 80 Hz i lekka kompresja;
  - w Resolve znormalizowany stem audio na A1 (ARCHITEKTURA §4.6).
  - Poziom docelowy w formacie klienta.
- Zysk: 25–35 min [S]. Koszt: S (MP4) / M (stem w Resolve). Ryzyko: niskie. ADR: nie.

**Q3. Cięcie pauz w autopilocie i rolkach z VOD**
- Problem: momenty ze streamu zostają z pauzami i „yyy” [Z].
- Rozwiązanie: opcja formatu „Tnij pauzy automatycznie” (np. 300 ms, wypełniacze, bez dubli dla streamów) uruchamiana po przygotowaniu, z punch-inem.
- Zysk: ok. 15 min [S], krótsze i żywsze rolki. Koszt: S. Ryzyko: niskie (czasy słów z Whispera). ADR: nie.

**Q4. Hook na początek (Hook Surgery v1)**
- Problem: rolka zaczyna się od pierwszego zdania momentu. Wzorce zaczynają od tezy („Tier lista rzeczy, które kupują bogaci”) [Z: klatki].
- Rozwiązanie: LLM wskazuje zdanie-hook (numer zdania, jak w radarze), a cięcie stawia je na początku.
  - Wymaga kolejności części innej niż w źródle.
  - Render ekspresowy (`select` trzyma kolejność źródła [Z]) trzeba zmienić na `trim` + `concat`.
- Zysk: 15–25 min [S] i retencja widza. Koszt: M–L. Ryzyko: średnie. ADR: **tak** (nieliniowy OTIO, kontrakt `media.cuts`).

**Q5. Przebitki: stocki, wycinanki, logo marek, flagi**
- Problem: MaxData to prawie same grafiki [Z: klatki], Marek ma okładkę książki, stock i logo TradingView [Z]. Hub ma tylko ikony, logo i wykresy coinów [Z: ADR 0002].
- Rozwiązanie etapami:
  1. Wyszukiwarka stocków wideo i zdjęć (Pexels/Pixabay, darmowa licencja komercyjna; warunki sprawdzić przed dodaniem; klucz w `keyring`). Szablon „Przebitka” (pełny ekran / górna połowa / karta z neonową ramką).
  2. Wycinanie tła ze zdjęcia na CPU (model ONNX w venvie wtyczki) do biblioteki z alfą.
  3. Logo marek i flagi z Iconify (simple-icons, flagi).
  4. LLM proponuje zapytania do przebitek dla zdań (fiolet).
- Zysk: **60–90 min [S], największy bezwzględnie** (rolki MaxData i Marka). Koszt: L. Ryzyko: średnie (licencje, trafność). ADR: **tak**, pokrywa go [ADR 0007](adr/0007-asystent-i-efekty.md) (§8, §11); w §7 to F11.

**Q6. Grafiki omijające twarz (faza 2 ADR 0004)**
- Problem: w pionowym ujęciu z aparatu twarz się rusza, a grafiki stoją w slotach układu [Z: `director.py`]. Plakietka potrafi wejść na głowę [Z: diagnoza ADR 0004].
- Rozwiązanie: śledzenie twarzy na CPU (kilka kl./s) i solver kolizji (twarz, napisy, UI platform). Napisy zmieniają miejsce, gdy pełnoekranowa grafika (ranking, tier lista) jest aktywna.
- Zysk: 15–25 min [S]. Koszt: M. Ryzyko: średnie (dekodowanie 4K 4:2:2 na CPU). ADR: nie (ADR 0004).

**Q7. Dźwięki akcentów i muzyka z duckingiem**
- Problem: grafiki wchodzą bez dźwięku. Czy klienci chcą muzykę: **do potwierdzenia u brata**.
- Rozwiązanie: biblioteka dźwięków z licencją komercyjną, „whoosh/pop” przy wejściu grafiki, muzyka ściszana pod głosem; w Resolve na osobnej ścieżce.
- Zysk: 10–20 min, jeśli używane [S]. Koszt: M. Ryzyko: niskie (licencje). ADR: nie (ADR 0004 §6).

**Q8. Słownik klienta uczony z poprawek**
- Problem: te same nazwy (Toncoin, Aster, Hyperliquid) brat poprawia w każdej rolce [S]. Słownik `glossary` istnieje, ale uzupełnia się go ręcznie [Z].
- Rozwiązanie: różnica między transkrypcją a poprawionym napisem daje propozycje do słownika klienta (fiolet). Plus coiny z biblioteki jako podpowiedź dla Whispera.
- Zysk: 15–25 min [S]. Koszt: S–M. Ryzyko: niskie. ADR: nie.

### C. Integracja z Resolve

**R1. Aktualizacja timeline'u zamiast nowego**
- Problem: każda zmiana w Hubie to nowy timeline `· SF xxxxxx` [Z]. Praca w Resolve (przebitki, kolor, dźwięk) zostaje na starym.
- Rozwiązanie: komenda mostu „podmień warstwy SF”:
  - szuka timeline'u po `sf:<id>`;
  - wymienia tylko klipy oznaczone metadanymi SF (napisy, grafiki), a ścieżki brata zostawia;
  - kopię zapasową robi przez `DuplicateTimeline` (do sprawdzenia w v21).
  - Zgodne z ARCHITEKTURA §4.3 („ponowne wysłanie aktualizuje”).
- Zysk: 25–40 min [S]. Koszt: M. Ryzyko: średnie (`DeleteClips` w v21 do sprawdzenia). ADR: nie.

**R2. Napisy jako edytowalny Text+**
- Problem: literówki nie da się poprawić w Resolve [Z].
- Rozwiązanie: drugi tryb wyjścia napisów: Text+ na fragment (67 ms na napis [Z: spikes]) w stylu klienta, z prostą animacją. Kinetyczne wyglądy zostają jako warstwa alfa.
- Zysk: 10–20 min [S]. Koszt: M–L. Ryzyko: wysokie (parametryzacja makr Fusion przez API niesprawdzona). ADR: **tak**.

**R3. Markery z informacją** (zrobione 2026-12-08: `resolve_markers` w rdzeniu, markery w dokumencie OTIO, most 1.4.0; „niepewne słowa” = niesprawdzone napisy, bo Whisper nie zapisuje pewności słów)
- Problem: most stawia jeden marker na klatce 0 [Z: `bridge_plugin.py:235`]. W Resolve nie widać, gdzie automat ciął ani które słowa są niepewne.
- Rozwiązanie: markery z `customData`:
  - cięcia z kolorem wg powodu (pauza / wypełniacz / dubel) i tekstem wyciętego fragmentu;
  - hook;
  - słowa o niskiej pewności ASR;
  - nazwy grafik.
- Zysk: ok. 10 min [S]. Koszt: S. Ryzyko: niskie (markery potwierdzone [Z]). ADR: nie.

**R4. Markery-komendy (`!short`, `!caption`, `!broll`)**
- Problem: zakres zaznaczony w Resolve nie wraca do Huba.
- Rozwiązanie: odczyt markerów z ARCHITEKTURA §4.5, pkt 4.
- Zysk: 10–20 min [S]. Koszt: M. Ryzyko: średnie. ADR: nie (Etap 4).

**R5. Render wszystkich, QC i dostawa**
- Problem: każdy timeline renderuje się osobno, a potem idzie ręczna wysyłka (WeTransfer/Drive) [Z: ankieta]. `SetRenderSettings` trwa 8,3 s [Z].
- Rozwiązanie: „Renderuj gotowe” jednym ustawieniem renderu na partię, potem QC i kopia do folderu Google Drive na dysku (synchronizacja Drive, bez API).
  - QC sprawdza: długość, głośność, czarne klatki, niezatwierdzone fiolety.
- Zysk: 20–30 min [S]. Koszt: M. Ryzyko: niskie. ADR: nie (Etap 6).

### D. Wydajność (RTX 4060, Resolve w tle)

**P1. Kolejka nocna i GPU przy zamkniętym Resolve**
- Problem: przy otwartym Resolve Whisper liczy na CPU [Z: `choose_device`]; całość 84 min trwała 40 min [Z].
- Rozwiązanie: ciężkie joby (radar bez napisów, pełna transkrypcja) w kolejce „Noc / gdy Resolve zamknięty”, rano podsumowanie. Na GPU szacunkowo kilka razy szybciej [S].
- Zysk: 30–60 min czekania przeniesione poza pracę [S]. Koszt: M. Ryzyko: niskie. ADR: nie (§2.6).

**P2. Jedno ładowanie Whispera na autopilota**
- Problem: 5 rolek to 5 osobnych transkrypcji po kolei [Z].
- Rozwiązanie: jedna transkrypcja z `ranges` dla wszystkich momentów (wejście już istnieje [Z: ADR 0003]) albo użycie transkryptu z radaru.
- Zysk: 1–3 min czekania na stream [S]. Koszt: S–M. Ryzyko: niskie. ADR: nie.

**P3. Hub nie przycina Resolve**
- Problem: render 4K 4:2:2 dekoduje tylko CPU (3,4× czasu rzeczywistego [Z]) i konkuruje z odtwarzaniem w Resolve. Edge bez okna może brać trochę GPU [S, do sprawdzenia].
- Rozwiązanie: w trybie „Montuję”:
  - procesy Huba z niższym priorytetem i limitem wątków;
  - Edge z `--disable-gpu`;
  - FFmpeg na rdzeniach E (§2.6).
- Zysk: płynniejszy Resolve (niemierzalne w minutach). Koszt: S. Ryzyko: niskie. ADR: nie.

**P4. Kilka plików bez kopiowania**
- Problem: łączenie kopiuje 3–5 GB na nagranie [S: 150 Mbit/s × 3 min ≈ 3,4 GB], a na USB SSD jest 7 GB wolnego [Z].
- Rozwiązanie: część cięcia wskazuje plik źródłowy, więc nie ma sklejonej kopii. Resolve dostaje oryginały z timecode'em (lepiej dla koloru i proxy).
- Zysk: miejsce na dysku i ok. 1 min na nagranie [S]. Koszt: M. Ryzyko: średnie (zmiana kontraktu `timemap`). ADR: **tak** (zmienia ADR 0006, pkt 5).

### E. Nowe funkcje (nie ma ich w planie)

**N1. Tablica tygodnia**
- Problem: 20–30 rolek dla 3 klientów bez widoku „co zostało”.
- Rozwiązanie: per klient: cel tygodnia (np. Klein 8/10) i status rolki (przygotowana → poprawiona → w Resolve → wyrenderowana → wysłana).
- Zysk: ok. 15 min i mniej pominięć [S]. Koszt: S–M. Ryzyko: niskie. ADR: nie.

**N2. Filtr reklam w radarze**
- Problem: bez AI najwyżej poszła czytana reklama [Z: ADR 0003].
- Rozwiązanie: kara w sygnałach za „sponsor”, „kod rabatowy”, „link w opisie”.
- Zysk: ok. 5 min [S]. Koszt: S. Ryzyko: niskie. ADR: nie.

**N3. QC redakcyjne przed oddaniem (checklista klienta)**
- Problem: błędy wychodzą u klienta.
- Rozwiązanie: przed renderem sprawdzane są:
  - hook w 2 s;
  - długość w zakresie formatu;
  - zero niezatwierdzonych fioletów;
  - poziom LUFS;
  - nic w strefach UI platform.
- Zysk: 10–20 min mniej poprawek od klientów [S]. Koszt: S. Ryzyko: niskie. ADR: nie.

**N4. Zakończenie w pętli**
- Problem: rolka kończy się „w powietrzu”.
- Rozwiązanie: ostatnie zdanie dobrane tak, żeby przechodziło w pierwsze (propozycja LLM, fiolet). Pętla podbija czas oglądania.
- Zysk: jakość, nie czas. Koszt: S–M. Ryzyko: niskie. ADR: nie.

**N5. Okładki rolek**
- Problem: okładka do siatki Instagrama robiona osobno [S, do potwierdzenia].
- Rozwiązanie: klatka i tytuł w stylu klienta z silnika motion, eksport PNG.
- Zysk: ok. 2 min na rolkę, jeśli klienci tego chcą [S]. Koszt: S. Ryzyko: niskie. ADR: nie.

**N6. Wersja EN tej samej rolki**
- Problem: brat pracuje po polsku i angielsku [Z: ankieta].
- Rozwiązanie: tłumaczenie napisów przez LLM z zachowaniem czasów i słów kluczowych, druga wersja rolki jednym klikiem.
- Zysk: zależny od klientów [S]. Koszt: S–M. Ryzyko: średnie (jakość tłumaczenia slangu). ADR: nie.

## 4. Ranking top 10 (zysk / koszt)

Wagi kosztu: S = 1, M = 2, L = 4. Jakość (rolka gotowa do oddania) podnosi pozycję przy podobnym stosunku.

| # | ID | Ulepszenie | Zysk/tydz. [S] | Koszt |
|---|---|---|---|---|
| 1 | Q2 | Głośność −14 LUFS i czysty głos | 25–35 min | S (MP4), M (Resolve) |
| 2 | A1 | Hook z radaru na ekranie | ok. 15 min | S |
| 3 | Q3 | Cięcie pauz w autopilocie i rolkach z VOD | ok. 15 min + rytm | S |
| 4 | A2 | Zapas ±10 s przy pobieraniu | 10–20 min | S |
| 5 | Q1 | Kolor S-Log3 → Rec.709 | ok. 30 min + MP4 Marka bez Resolve | M |
| 6 | Q8 | Słownik klienta z poprawek | 15–25 min | S–M |
| 7 | R3 | Markery cięć i niepewnych słów w Resolve | ok. 10 min | S |
| 8 | R1 | Aktualizacja timeline'u bez gubienia pracy | 25–40 min | M |
| 9 | A3 | Przegląd rolek z klawiatury | 20–30 min | M |
| 10 | Q5 | Przebitki: stocki, wycinanki, logo, flagi | 60–90 min (największy) | L |

Tuż za top 10:
- R5 (render, QC i dostawa);
- P1 (kolejka nocna);
- N3 (QC redakcyjne);
- A7 (wycinanie słów);
- Q4 (hook na początek; duża jakość, ale M–L z ADR).

**Suma top 10 [S]**: ok. 3,5–5 h tygodniowo. Liczby są szacunkiem do weryfikacji pomiarem (sekcja 6).

## 5. Kolejność na najbliższe sesje

1. ~~**Sesja 1: dźwięk i kolor** (Q2 w MP4, Q1).~~ Zrobione 2026-12-07 (ADR 0006, pkt 3.6); głośność w Resolve (stem) zostaje.
   - To odłożone wcześniej „zrobimy potem”.
   - Odblokowuje ekspresowe rolki Marka.
2. ~~**Sesja 2: lepszy autopilot** (A1, A2, Q3, N2).~~ Zrobione 2026-12-07 (ADR 0003, uzupełnienie 2; ADR 0006, pkt 3.7).
3. **Sesja 3: Resolve.** ~~R3~~ zrobione 2026-12-08. R1 przeniesione na koniec kolejności z §7 (decyzja użytkownika 2026-12-08). Przed R1 test `DeleteClips`/`DuplicateTimeline` w v21 na mocku i u brata.
4. **Sesja 4: codzienna wygoda** (Q8, A3, A7).
5. **Sesja 5+: przebitki** (Q5): teraz F11 w §7, źródła i licencje w ADR 0007.
6. Dalej: R5 + N3, P1, Q4 (z ADR), Q6, R2 (z ADR), P4 (z ADR).

## 6. Pomiary do zrobienia u brata (zamiana [S] na [Z])

1. Nagranie ekranu jednej rolki od zera, bez Huba: czas bazowy na rolkę.
2. Czas Huba na jego PC dla scenariuszy a i b:
   - NVENC;
   - Whisper CPU przy otwartym Resolve i GPU przy zamkniętym.
3. Duble na 1–2 min prawdziwej surówki Marka.
4. Dostarczane pliki klientów (nie z portfolio): głośność, muzyka, fps.
5. Czy klienci chcą okładek, wersji EN i muzyki (N5, N6, Q7).
6. API Resolve 21: `SetLUT`/`SetCDL`, `DeleteClips`, `DuplicateTimeline`, głośność klipu.

## 7. Efekty „wow” i asystent montażu (ADR 0007)

Uzupełnienie 2026-12-08. Cel: automatyczne rolki **ciekawsze, różnorodne i bogatsze wizualnie**, zaawansowane efekty jednym kliknięciem albo zwykłym zdaniem. Tu liczy się jakość, nie minuty. Projekt techniczny: [ADR 0007](adr/0007-asystent-i-efekty.md).

### 7.1 Fundament (bez niego reszta nie ruszy)

**F0. Język zmian `ReelOps@1` i nowe warstwy rolki** (ADR 0007, §1–3)
- Asystent, wyzwalacze, przepisy, różnorodność i reżyser AI oddają te same operacje. Rdzeń stosuje je jako fioletowy zestaw zmian (zatwierdź `A`, odrzuć `X`, cofnij `Ctrl+Z`).
- Nowe warstwy: kamera, efekty, dźwięki, klatki kluczowe ruchu grafik (`MotionItem.keys`). Wszystko przeliczane przez `timemap` po zmianie cięć.
- Wzorzec „nakładka efektu”: w MP4 efekt w grafie FFmpeg; w Resolve „skok” (podział klipu) albo „płynnie” (krótki wypalony klip nad nietkniętym oryginałem).
- Koszt: M. Ryzyko: średnie (drgania płynnego zoomu w FFmpeg, spike). AI: 0 zł.

### 7.2 Funkcje i ranking

Wynik = Wow × Zasięg ÷ Koszt [S].
- **Wow 1–5**: jak bardzo zmienia odbiór rolki.
- **Zasięg**: 3 = prawie każda rolka, 2 = część klientów lub materiałów.
- **Koszt**: S = 1, S–M = 1,5, M = 2, M–L = 3, L = 4.
- AI/mies. przy domyślnym Gemini; w nawiasie przy Claude Opus 5.5 [S] (ADR 0007, §12).

| # | ID | Funkcja | Dla brata (kliknięcia) | Technicznie | Wow | Zasięg | Koszt | Ryzyko | AI/mies. | Wynik |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | F5 | **Różnorodność z charakterem klienta** | suwak „Spójny ↔ Odważny” w formacie, `R` „Przelosuj” w rolce | palety wariantów z wagami w przepisach i `looks`, losowanie z ziarnem rolki, pamięć 10 ostatnich rolek klienta, reguły klienta | 4 | 3 | S–M | niskie | 0 zł | 8,0 |
| 2 | F4 | **Dźwięki akcentów** (whoosh, pop, tick, uderzenie, narastanie) | ścieżka „Dźwięki” w edytorze, zestaw w formacie | `sf.sfx` syntetyzuje (bez licencji), reguły par z animacjami; MP4 miks przed normalizacją, Resolve klipy na A2 | 4 | 3 | S–M | niskie (gust klientów do potwierdzenia) | 0 zł | 8,0 |
| 3 | F13 | **Reżyser AI** (cały plan rolki wg przepisu) | „Dopracuj z AI” w panelu Efekty | `prompts/reel-director@1.md`, `llm.structured@1` → `ReelOps`; wymaga F3 | 4 | 3 | S–M | średnie | 0 zł (ok. 65 zł) | 8,0 |
| 4 | F1 | **Kamera: płynne zbliżenia na akcentach** (punch-in, najazd, wstrząs) | fioletowe bloki na ścieżce „Kamera”, przeciąganie | `camera` w rolce i OTIO, FFmpeg `scale`(eval=frame)+`crop`, Resolve skok albo nakładka | 5 | 3 | M | średnie | 0 zł | 7,5 |
| 5 | F2 | **Przepisy efektów jednym kliknięciem** (Analiza techniczna, Breaking news, Hype, Ekspert, Explainer, Ranking) | panel „Efekty” z kartami, Ctrl+K „Przepis: …”, przepis domyślny w formacie (autopilot) | `effects/*.yaml` wykonywane przez `graphics.suggest@3` → `ReelOps` | 5 | 3 | M | niskie | 0 zł | 7,5 |
| 6 | F3 | **Asystent montażu** (pole `/` + Ctrl+K) | piszesz „dodaj linię wsparcia na 64k od 0:12” → fioletowy zestaw, kosztorys widoczny przed Enterem | parser „Bez AI” w UI (natychmiast), job `reel-assist`: `sf.assist` + `llm.structured@1` + walidacja; katalog szablonów z buildu | 5 | 3 | M | średnie (trafność LLM) | 0 zł (ok. 30–75 zł przy 150 poleceniach) | 7,5 |
| 7 | F8 | **Nowe szablony i efekty** (licznik, podkreślenia i kółka słów, breaking news, piktogramy, mapa z flagą, ikony AT, Lottie, lot do celu, błysk, glitch) | biblioteka szablonów, inspektor, asystent zna je od razu | `motion/templates/*`, `Word.decor`, `MotionItem.keys`, Natural Earth + flag-icons | 4 | 3 | M | niskie | 0 zł | 6,0 |
| 8 | F10 | **Miernik dynamiki „Puste miejsca”** | pasek nad osią: luki bez zmiany obrazu dłuższe niż próg klienta na pomarańczowo, klik „Wypełnij” | liczony w UI z warstw rolki; „Wypełnij” = reżyser na zakresie | 2 | 3 | S | niskie | 0 zł | 6,0 |
| 9 | F6 | **Analiza techniczna z prawdziwych danych** (świece z dnia i minuty nagrania, poziomy, MACD/RSI, ATH, wolumen, Fear & Greed) | samo w „Zaproponuj” albo w przepisie; notatka ze źródłem danych | `sf.market` (Binance, CoinGecko, alternative.me), szablon `chart_ta`, `motion/ta.ts` z wektorami testowymi, data nagrania z yt-dlp i metadanych pliku | 5 | 2 | M–L | średnie (źródła, ASR skrótów) | 0 zł | 3,3 |
| 10 | F7 | **Zoom tam, gdzie coś się dzieje na ekranie** (kursor, rysowanie, „zobaczcie tu”) | bloki na ścieżce „Kamera”, klik w podglądzie zmienia cel | `sf.vision` `media.activity@1` (5 kl./s, CPU) + słowa wskazujące, YuNet dla twarzy | 5 | 2 | M–L | średnie (trafność) | 0 zł | 3,3 |
| 11 | F9 | **Przejścia na cięciach** (whip, zoom, błysk, glitch) | klik w szew na pasku cięć → rodzaj przejścia | efekt na kilku klatkach po obu stronach szwu, bez zakładki; Resolve nakładka | 3 | 2 | M | średnie | 0 zł | 3,0 |
| 12 | F11 | **Media w silniku i przebitki** (karta wideo z neonową ramką, pełny ekran → karta, split-screen, stock, wycinanki) | wyszukiwarka przebitek w bibliotece, propozycje zapytań | wideo w `AssetSource` (sekwencje klatek), `sf.stock` (Pexels, Pixabay), wycinanie tła; obejmuje Q5 | 5 | 2 | L | średnie (licencje) | 0 zł (ok. 40 zł) | 2,5 |
| 13 | F12 | **Tekst za postacią** (okładka za głową jak u Marka) | w inspektorze grafiki „Za postacią” | `vision.matte@1` (MODNet/MediaPipe, CPU), klip postaci z alfą nad grafikami | 5 | 2 | L | wysokie (jakość maski, czas CPU) | 0 zł | 2,5 |

Uwagi do rankingu:
- F13 ma wysoki wynik, ale korzysta z rur F3 (katalog, prompt, walidacja), więc wchodzi zaraz po asystencie.
- F6 i F7 są najbardziej „wow” dla rolek ze streamów z wykresem, ale droższe; F11 i F12 to największy skok dla MaxData i Marka, ale to L.
- Wszystkie liczby to [S] do sprawdzenia ślepym testem u brata (ADR 0007, „Pomiary”, pkt 6).

### 7.3 Kolejność sesji

Każda sesja kończy się widocznym efektem na rolce.

1. ~~**Sesja E1: fundament i kamera** (F0, F1).~~ **Zrobione 2026-12-08** (ADR 0007 §13): warstwa kamery w rolce i OTIO, płynne zbliżenia na akcentach w MP4 (spike drgań: klatki zgodne ze statycznym kadrem), w Resolve skok na osobnym klipie z markerem, propozycje z reżysera, szablon „Błysk”, sekcja „Kamera” w edytorze. `ReelOps@1` przeniesione do E3, nakładka „płynnie” w Resolve po teście brata, warstwy efektów i dźwięków w swoich sesjach.
2. ~~**Sesja E2: przepisy, różnorodność, puste miejsca** (F2, F5, F10).~~ **Zrobione 2026-12-08** (ADR 0007 §13): sześć przepisów `effects/*.yaml` (linie poziomu z „opór/wsparcie/cel”, błyski, pasek postępu, wezwanie na koniec), „Przelosuj” (`R`), suwak „Spójny ↔ Odważny”, pamięć 10 ostatnich rolek klienta, miernik „Puste miejsca” z „Wypełnij”. Odłożone: poprawki stylu napisów w przepisie, reguły klienta (zakazane szablony, limity) i animowane miniatury kart.
3. ~~**Sesja E3: asystent montażu** (F3, potem F13).~~ **Zrobione 2026-12-08** (ADR 0007 §13): `ReelOps@1` i zestawy zmian (zatwierdź `A`, odrzuć `X`, cofnij `Ctrl+Z`), katalog szablonów z buildu, parser „Bez AI” w UI, job `reel-assist` z kosztorysem, `Ctrl+K` „Asystent: …”, historia i zapisane polecenia, „✨ Dopracuj z AI”. Czeka zbiór 40 poleceń testowych od brata; `cut`, `sfx`, `style` i dane rynkowe w swoich sesjach.
4. **Sesja E4: dźwięki akcentów** (F4). `sf.sfx`, reguły par, miks w MP4, klipy na A2 w Resolve. Przed sesją pytanie do brata, czy klienci chcą dźwięków. **Czeka na odpowiedź brata** (pytanie w dla-brata §8), dlatego E7 poszło przed E4.
5. **Sesje E5–E6: analiza techniczna z prawdziwych danych** (F6). ~~E5: data i godzina nagrania, `sf.market`, `chart_ta` z MACD/RSI i poziomami w cenie.~~ **E5 zrobione 2026-12-08** (ADR 0007 §13). ~~E6: słownik AT, automatyczne pobieranie świec, Fear & Greed.~~ **E6 zrobione 2026-12-09** (ADR 0007 §13). Odłożone: ikony AT, polecenia asystenta „wykres AT”, strefa wsparcia jako pas.
6. ~~**Sesja E7: nowe szablony** (F8).~~ **Zrobione 2026-12-08** (ADR 0007 §13): licznik (bębenek cyfr), piktogramy z „1 na 10” w wypowiedzi, pasek PILNE w przepisie Breaking news, dekoracje słów w napisach (`Word.decor`: kółko, podkreślenie, zakreślacz, emoji), asystent je zna. Odłożone: mapa z flagą, Lottie, lot do celu (`MotionItem.keys`), glitch i wstrząs na obrazie (z E9).
7. **Sesja E8: zoom na to, co dzieje się na ekranie** (F7). `sf.vision` `media.activity@1`, słowa wskazujące, twarz (YuNet). Najpierw pomiar na 3 prawdziwych fragmentach streamów.
8. ~~**Sesja E9: przejścia na cięciach** (F9).~~ **Zrobione 2026-12-09** (ADR 0007 §13): warstwa `fx` (whip, zoom, błysk, glitch, wstrząs) bez zakładki, wypalona w MP4, markery w Resolve; przepisy Hype i Breaking news proponują przejścia na cięciach surówki i wstrząs na liczbach; sekcja „Przejścia i efekty”, skrót `T`. Odłożone: efekty w `ReelOps@1`/asystencie, nakładka „płynnie” w Resolve, dźwięki przejść (E4).
9. **Sesje E10–E12: media w silniku i przebitki** (F11, czyli Q5). Wideo w silniku, `video_card`, split, `sf.stock`, wycinanie tła, propozycje zapytań. Licencje każdego źródła przed włączeniem.
   - **E10 zrobione 2026-12-09** (ADR 0007 §13): klipy w bibliotece (`media.clip@1`), wideo w silniku (podgląd `<video>`, render z klatek), szablony `video_card` i `broll` (pełny ekran → karta).
   - **E11 zrobione 2026-12-09**: `sf.stock` (Pexels, Pixabay; warunki sprawdzone), zakładka „Przebitki”, szablon `split`.
   - **E12 zrobione 2026-12-09**: wycinanie tła (`sf.cutout`, BiRefNet-lite na CPU), obrys naklejki, propozycje przebitek ze słownika tematów z „Znajdź przebitkę”. Sesje E10–E12 zamknięte.
   - **Uzupełnienia 2026-12-09**: efekty (whip, zoom, glitch, wstrząs) w zestawach zmian i poleceniach asystenta, hasła przebitek z asystenta AI, kolejne strony wyników stocku, podział ekranu przesuwający obraz prowadzącego.
10. **Sesje E13–E14: tekst za postacią** (F12). Najpierw pomiar jakości maski i czasu CPU na materiale Marka.
11. **Na końcu: R1, aktualizacja timeline'u w Resolve zamiast nowego** (§3, „C. Integracja z Resolve”). Komenda mostu „podmień warstwy SF”: szuka timeline'u po `sf:<id>`, wymienia tylko klipy Huba (napisy, grafiki, nakładki efektów, dźwięki SF), ścieżki brata zostawia, kopię zapasową robi przez `DuplicateTimeline`. Przed sesją test `DeleteClips`/`DuplicateTimeline` w v21 na mocku i u brata.

Sesja 4 z §5 (Q8 słownik, A3 przegląd z klawiatury, A7 wycinanie słów) czeka. A7 dostaje operację `cut` w `ReelOps` (F0), więc po E3 zrobi się ją także zdaniem („wytnij »no więc«”).
