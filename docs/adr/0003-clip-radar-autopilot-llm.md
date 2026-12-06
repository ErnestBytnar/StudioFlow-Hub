# ADR 0003: Clip Radar, Autopilot i warstwa LLM z trzema dostawcami (w tym darmowymi)

- Status: przyjęta
- Data: 2026-12-06

## Kontekst

Użytkownik poprosił o opcję, w której AI samo wybiera najlepsze, „wiralowe” momenty z długiego nagrania (VOD, zapis livestreamu). Rolki mają powstawać w pełni automatycznie, a tryb ręczny ma zostać. Druga prośba: obok płatnego modelu w chmurze ma być **darmowa opcja**, żeby dało się to przetestować bez kosztów.

Clip Radar i Autopilot były zaplanowane na Etap 4 (ARCHITEKTURA §7). Ta decyzja przesuwa ich pierwszą wersję przed resztę Etapu 3. Uzgodnione z użytkownikiem 2026-12-06.

## Decyzja

1. **Clip Radar to dwa przepisy jobów.** Ciężka analiza i płatny krok AI są rozdzielone, żeby przed płaceniem dało się pokazać kosztorys.
   - `radar-scan`: `ingest.scan@1` → `transcribe@1` (tylko gdy brak napisów) → `moments.signals@1`.
     - `ingest.scan@1` (wtyczka `sf.ingest.ytdlp`) pobiera metadane, napisy autora lub automatyczne (`<lang>-orig` w json3), zapis czatu (`live_chat`), wykres „najczęściej odtwarzane” (heatmap), rozdziały i sam dźwięk w AAC.
     - Z czatu zapisujemy tylko czas, tekst i flagę płatnej wiadomości, **bez autorów**. Znaczniki napisów automatycznych (`[muzyka]`, `>>`) są usuwane.
   - `radar-rank`: `llm.structured@1` (gdy wybrano AI) → `moments.finalize@1`.
2. **Sygnały lokalne (wtyczka `sf.radar`, numpy) zawsze liczą kandydatów:**
   - głośność mowy (RMS z FFmpeg, z-score względem otoczenia);
   - fala czatu (z opóźnieniem 12 s, emotki i „XD”, płatne wiadomości ×3);
   - heatmap YouTube;
   - mocne słowa i liczby.

   Wagi: czat 0,40, heatmap 0,30, głos 0,25, słowa 0,15. Każdy kandydat ma tagi („czat ×4,3”, „mocniejszy głos”). Granice zawsze leżą na granicach zdań, a długość mieści się w min.–maks. formatu.
3. **LLM wskazuje numery zdań, nie czasy** (`s{id} [h:mm:ss] tekst`). Dzięki temu model nie może „zmyślić” timecode'u, a granice zawsze trafiają w zdania.
   - Wynik ma schemat JSON (Pydantic), walidowany zawsze.
   - Prompt jest wersjonowanym szablonem `prompts/radar-moments@1.md`. Stały kontekst (transkrypt) stoi na początku, pod prompt caching.
   - Ocena końcowa to 0,75·AI + 0,25·sygnały. Bez AI liczą się same sygnały (wtedy brak tytułów i hooków).
4. **Warstwa LLM `llm.structured@1` ma trzy wymienne wtyczki.** Wyboru dokonuje Router (`Ustawienia → AI`), a przepisy nie znają dostawcy.
   - `sf.llm.claude`: płatna, najlepsza jakość. Model `claude-opus-5-5` przez oficjalne SDK `anthropic`, ze streamingiem i structured outputs (`output_config.format`).
   - `sf.llm.gemini`: **domyślna** (decyzja użytkownika 2026-12-06: brat ma móc zacząć za darmo), darmowy limit w chmurze, Interactions API przez `urllib` + `truststore`. Domyślny model `gemini-4-hydrogen`. **W darmowym planie Google może wykorzystywać przesłane treści do ulepszania usług.** UI pokazuje to ostrzeżenie przy wyborze dostawcy.
   - `sf.llm.ollama`: darmowa, lokalna, offline. Domyślny model polski Bielik 11B (Q4_K_M). Gdy działa Resolve, wtyczka liczy na CPU (`num_gpu: 0`), zgodnie z zasadą „Montuję”. W tym trybie radar wysyła tylko fragmenty wokół kandydatów (tryb `shortlist`), bo mały kontekst i CPU nie uniosą całego 2-godzinnego transkryptu.
   - Opcja „Bez AI” działa za darmo i offline, na samych sygnałach.
5. **Klucze API przechowuje `keyring`** (Windows Credential Manager, usługa „StudioFlow Hub”). UI tylko je zapisuje, nigdy ich nie odczytuje.
   - Host wtyczek usuwa z dziedziczonego środowiska zmienne `ANTHROPIC_*`, `GEMINI_*`, `GOOGLE_API*`, `OPENAI_*` i `SF_SECRET_*`.
   - Każdej wtyczce wstrzykuje tylko sekrety zadeklarowane w jej `plugin.toml` (`SF_SECRET_<NAZWA>`).
6. **Pieniądze:**
   - Kosztorys liczony jest przed płatnym krokiem: tokeny ≈ znaki/3,2, plus zapas 4000 tokenów na myślenie modelu Opus 5.5 (płatne jak wyjście).
   - Ceny modeli Claude są w `services/ai.py`. Nieznany model blokuje płatny krok.
   - Płatny krok wymaga potwierdzenia (HTTP 409 bez `confirm_cost`).
   - Miesięczny budżet w zł (domyślnie 100) jest twardy (HTTP 402). Użycie zapisuje się w tabeli `ai_usage`; trafienia z cache nie kosztują i nie są liczone.
   - Autopilot sam uruchamia płatną ocenę tylko do `ai_autorun_max_pln` (domyślnie 2 zł za radar). Droższą czeka na kliknięcie.
7. **Autopilot to inny punkt startu tego samego przepływu.** Nie ma osobnej logiki montażowej.
   - Momenty z oceną od progu zamieniają się w zwykłe rolki (`reel.source.autopilot`).
   - Łańcuch: przygotowanie → propozycje grafik (automatycznie zatwierdzone) → render ekspresowy albo wysyłka do Resolve.
   - Etap autopilota rolka trzyma w `outputs.autopilot.stage`. Każdą rolkę z autopilota da się potem normalnie edytować.

## Konsekwencje

- Zweryfikowane na prawdziwym 65-minutowym polskim livestreamie (2026-12-06), w trybie „Bez AI”:
  - radar trwał 48 s (napisy YouTube, 1802 wiadomości czatu, 711 zdań);
  - autopilot zrobił z najlepszego momentu MP4 z grafiką w 168 s.
- Prawdziwe wywołania Claude, Gemini i Ollamy są niesprawdzone (brak kluczy i Ollamy na tej maszynie). Pokrywają je testy na zamockowanych odpowiedziach.
- Sygnały bez AI wybierają momenty żywe, ale nie rozumieją treści: na teście najwyżej poszła reklama czytana na streamie. Prawdziwą selekcję daje dopiero LLM.
- Przy tej pracy znaleziono i naprawiono błąd SDK. Wątek czytający stdin workera blokował na Windows ładowanie bibliotek natywnych (numpy/OpenBLAS) i krok wisiał bez końca. Teraz worker czyta potok przez duplikat deskryptora, a standardowe wejście procesu wskazuje na NUL.
- Na później (Etap 4): uczenie się gustu klienta z decyzji akceptuj/odrzuć, premia za coiny z dużym ruchem ceny, masowa kolejka nocna.
