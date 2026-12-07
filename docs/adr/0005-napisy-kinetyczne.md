# ADR 0005: Napisy kinetyczne w silniku grafik i style klientów

- Status: **zaakceptowana** (2026-12-07; kierunek uzgodniony z użytkownikiem po analizie rolek klientów)
- Data: 2026-12-07
- Powiązane: [ADR 0004](0004-grafiki-v2-motion.md) (silnik motion)

## Kontekst

Brat ma trzech klientów: Klein, MaxData i Marek. Ich rolki (pliki wzorcowe w katalogu repo, poza gitem) mają wspólne cechy profesjonalnych napisów:

- **Hierarchia**: drobne słowa wstępu i duża fraza kluczowa w innym kroju i kolorze (Marek: „nie patrzeć na” + pomarańczowa kursywa „aplikację giełdową”; MaxData: biały tekst + turkusowe wersaliki „KURKIEM Z ROPĄ”);
- słowa wchodzą **po kolei**, w rytmie mowy, a linie słów kluczowych są przesunięte schodkowo;
- każdy klient ma własny krój: szeryf, grubą kursywę albo czysty bezszeryfowy.

Napisy v1 miały jeden styl (wersaliki, obrys, podświetlone bieżące słowo). Rysowały je dwa niezależne kody: ASS przez FFmpeg w renderze i osobna funkcja w podglądzie. Podgląd tylko przybliżał wynik.

## Decyzja

1. **Napisy rysuje silnik grafik** (`apps/desktop/src/motion/captions.ts`), ten sam w podglądzie i w renderze.
   - Render: rdzeń dodaje do grafik jedną warstwę `template: "captions"` (id `captions`, cała długość rolki, parametry: fragmenty i styl).
   - `sf.motion` renderuje ją jak każdą grafikę, a OTIO stawia ją na najwyższej ścieżce. Tak trafia do MP4 i do Resolve.
   - ASS, `captions.overlay@1` i wypalanie ASS w `reel.render@1` są usunięte. `captions.layout@1` (podział na fragmenty z polską typografią) zostaje.
2. **Wygląd** (`CaptionStyle.preset`):
   - `classic`: wygląd v1;
   - `kinetic`: Montserrat 500 + 900 kursywa w kolorze akcentu, linie kluczowe schodkowo, wejście „rise”;
   - `editorial`: Playfair Display, fraza kluczowa w dużej kursywie;
   - `clean`: Inter + Montserrat 900 w wersalikach, słowa „osiadają” z drobnym rozrzutem.
3. **Słowa kluczowe** (`Word.emph`, `CaptionStyle.emphasis` = auto / manual / off):
   - w edytorze słowo w `*gwiazdkach*` jest kluczowe;
   - bez gwiazdek działa deterministyczna heurystyka: liczby, długie słowa treści, koniec frazy (polski akcent informacyjny), para sąsiednich słów razem.
   - Bez LLM: zero kosztu, identycznie w podglądzie i renderze. LLM może później podpowiadać `emph` przez ten sam mechanizm.
4. **Style klientów jednym kliknięciem** (`apps/desktop/src/motion/looks.ts`):
   - Marek, Marek-szeryf, Klein, MaxData;
   - każdy ustawia styl napisów i pakiet marki grafik naraz, po czym dzieli napisy od nowa;
   - zapisuje się w formacie klienta.
   Wiernie odtwarzamy ich styl, bo to klienci brata.
5. Plan grafik (`graphics.suggest@2`) dostaje `caption_half`, czyli wysokość bloku napisów, i trzyma się od niego z dala.

## Konsekwencje

- Jedno źródło wyglądu napisów. Zmiana stylu wymaga przebudowy UI (`pnpm run build`), tak jak przy grafikach.
- Render napisów to klatki całej rolki w Edge. Pomiar na rolce 52 s: kinetyczny ok. 110 s całego renderu (było 62 s z ASS), redakcyjny ok. 140 s. Do optymalizacji: pomijanie klatek bez zmian działa już teraz, dalej można renderować tylko odcinki z napisami.
- Napisy w Resolve to nadal przezroczysta warstwa wideo, nie edytowalny tekst. Makra Text+ zostają w planie Etapu 3.

## Dalej (z analizy rolek klientów)

1. ~~Szablon „Ranking / Tier lista”~~: zrobione (2026-12-07).
   - Szablony `ranking` i `tier_list` (`motion/templates/lists.ts`) na całą klatkę, pozycje w polu tekstowym `9 Aster @1.2`.
   - Logo z biblioteki przez ukryty parametr `logos` (etykieta → id zasobu); rdzeń dokłada pliki jako `extra_files`.
   - `graphics.suggest@2` (wtyczka 2.1.0) wykrywa ranking z wypowiedzi: słowo „numer/miejsce/pozycja” + liczba albo liczebnik plus coin w pobliżu, min. 3 pozycje.
2. Wycinanie postaci (CPU): tekst za osobą i grafiki omijające twarz (faza 2 ADR 0004).
3. Karta wideo z neonową ramką (MaxData) i propozycje przebitek.
