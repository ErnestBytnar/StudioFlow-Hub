# ADR 0002: Grafiki w rolkach v1 (biblioteka, wykresy coinów, propozycje, animacje)

- Status: przyjęta
- Data: 2026-12-06

## Kontekst

Ankieta z Etapu 0 wskazała jako największy ból brata szukanie i tworzenie grafik oraz ich animację (moduł M, Etap 3). Klienci są z branży crypto: w rolkach przewijają się logotypy coinów, wykresy kursów i proste ikony („rakieta”, „wzrost”, „uwaga”). Po pierwszej wersji „VOD → rolka” (ADR 0001) użytkownik poprosił o kolejny krok: grafiki z internetu, wykresy crypto i animacje.

## Decyzja

1. **Biblioteka grafik w rdzeniu** (tabela `assets`, pliki w `%LOCALAPPDATA%\StudioFlow\library\<id>\`). Każda grafika to znormalizowany PNG z kanałem alfa i przyciętymi przezroczystymi marginesami, plus miniatura. Wykres ma dwie warstwy: `base` (panel, nagłówek, siatka) i `reveal` (linia i wypełnienie), żeby dało się go „rysować”.
2. **Źródła z internetu bez kluczy i bez kosztów:**
   - Iconify: ikony na otwartych licencjach, kolorowe emoji Noto/Fluent/Twemoji/OpenMoji oraz proste ikony liniowe;
   - CoinGecko (publiczne API): wyszukiwanie coinów, logotypy, notowania do wykresów.

   Wyszukiwanie idzie wprost z przeglądarki (oba serwisy wysyłają CORS), a pobranie i obróbkę robi wtyczka `sf.graphics`. Wysyłamy tylko tekst zapytania, żadnych danych użytkownika. TLS weryfikujemy magazynem certyfikatów Windows (`truststore`), bo pakiet certyfikatów Pythona okazał się nieaktualny.
3. **Propozycje grafik są deterministyczne (bez LLM):**
   - transkrypt rolki jest dopasowywany do listy 150 największych coinów (nazwa, ticker, polska odmiana, aliasy) i do tematów (rakieta, wzrost, spadek, uwaga, pieniądze…);
   - w danym momencie Hub proponuje logo lub ikonę, ze stałym odstępem między propozycjami i limitem 8 na rolkę;
   - propozycje są fioletowe (AI, niezatwierdzone) i **nie trafiają do renderu, dopóki ich nie zatwierdzisz**.

   Propozycje przez LLM dojdą później, z kosztorysem.
4. **Animacje to presety z jedną definicją matematyczną:** wejście brak/pojawienie/wyskok/wjazd z dołu/wjazd z boku/rysowanie, wyjście brak/pojawienie/wyskok. Ta sama funkcja istnieje w Pythonie (`plugins/graphics/anim.py`, render) i w TS (`src/lib/anim.ts`, podgląd), a wspólne wektory testowe pilnują zgodności.
5. **Każda grafika na rolce renderuje się jako osobny klip pełnoklatkowy (1080×1920) ProRes 4444 z alfą** o długości swojego wystąpienia.
   - W OTIO trafia na ścieżki „graphics” (nachodzące na siebie grafiki dostają osobne ścieżki).
   - Tryb ekspresowy nakłada klipy w FFmpeg.
   - Most Resolve wstawia je 1:1 bez żadnej transformacji, więc nie zależymy od niesprawdzonej matematyki `SetProperty`, a brat może każdą grafikę osobno przesunąć w czasie lub usunąć.
   - Koszt: ok. 7 MB/s klipu. 3-sekundowy wykres renderuje się w ok. 5 s i zajmuje ok. 22 MB w cache artefaktów.
6. Domyślne miejsce, rozmiar i animacja nowych grafik (`spec.graphics`) są częścią formatu klienta.

## Konsekwencje

- Brat ma jedną bibliotekę dla wszystkich klientów (z filtrem klienta), wykres coina robi w kilka sekund, a typowe logotypy i ikony pojawiają się same w odpowiednich momentach.
- Grafiki w Resolve są klipami wideo, a nie edytowalnymi Fusion/Text+. Edycja odbywa się w Hubie i ponownym wysłaniu (każda zmiana tworzy nowy timeline). Natywne makra Fusion i szablony OGraf zostają na v2 (moduł M).
- Cache artefaktów rośnie szybciej (klipy ProRes). Sprzątanie cache przez menedżer miejsca jest teraz pilniejsze.
- Logotypy coinów to znaki towarowe projektów: UI przypomina o prawach do grafik, a licencja każdej ikony jest zapisana w bibliotece.
