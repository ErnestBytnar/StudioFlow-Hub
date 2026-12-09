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

## Uzupełnienie (2026-12-07): szybszy radar, Gemini ogląda film, odporność

Po teście na 84-minutowym filmie bez napisów (transkrypcja całości na CPU trwała ok. 40 min):

1. **Najpierw sygnały, potem transkrypcja tylko kandydatów.** Gdy brak napisów YouTube:
   - nowy krok `moments.regions@1` liczy z głośności, czatu, heatmapy i (opcjonalnie) wskazań Gemini najlepsze okna czasowe;
   - te okna, poszerzone o 10 s z każdej strony i scalone, idą do `transcribe@1` z nowym opcjonalnym wejściem `ranges` (model ładowany raz, transkrybuje tylko te części);
   - jeśli okna pokryłyby ponad 70% nagrania, transkrybowane jest całe;
   - kandydaci nie przechodzą przez nieprzetranskrybowane przerwy.
2. **Gemini ogląda film z linku** (`llm.video@1`, tylko `sf.llm.gemini`):
   - opcja radaru dla publicznych filmów YouTube;
   - Interactions API z blokiem `{"type": "video", "uri": ...}`, film dzielony na części po 45 min (`processing.start_offset/end_offset`), 0,5 kl./s;
   - ponowienie bez `fps`, a potem bez przycinania, gdyby API je odrzuciło;
   - Gemini podaje czasy H:MM:SS; jego wskazania są sygnałem (waga 0,35) i trafiają do promptu oceny;
   - darmowy plan: do 8 h filmów dziennie, tylko publiczne filmy, do Google trafia sam link.
3. **Kroki opcjonalne w przepisach** (`optional: true`): błąd kroku nie przerywa joba, a wynik kroku to `{"error": ...}`.
   - Oglądanie przez Gemini i ocena AI są opcjonalne.
   - Bez klucza, po wyczerpaniu limitu albo przy przeciążeniu radar oddaje momenty z samych sygnałów i mówi dlaczego. Autopilot wtedy nie startuje sam.
4. **Gemini przeciążony (503)**: zmienione 2026-12-07 (wtyczka 1.2.0), bo trzy ponowienia na tym samym modelu przez ok. 70 s zwykle nic nie dawały.
   - Teraz łańcuch darmowych modeli: wybrany → `gemini-3.8-flash` → `gemini-3.6-flash` → `gemini-3.5-flash-lite`.
   - Każdy ma własną pulę mocy i własny dzienny limit, więc na następny model przechodzimy przy 503 (po jednym szybkim ponowieniu), przy 429 (wyczerpany limit modelu) i przy 404 (model wycofany).
   - Gdy wszystkie są zajęte: jedno czekanie 30 s i druga runda, potem czytelny komunikat. Log mówi, który model odpowiedział.
5. Momenty, z których zrobiono już rolki, zostają na liście po ponownej ocenie.

## Uzupełnienie 2 (2026-12-07): hook na ekranie, zapas, reklamy, cięcie w autopilocie

1. Hook momentu trafia do rolki (`ReelCreate.hook`) jako szablon `hook_title` (id `hook`, 0–2,4 s). Autopilot zatwierdza go sam (chyba że grafiki są wyłączone), a „Zrób rolkę” daje fioletową propozycję. Nowe „Zaproponuj” go nie usuwa.
2. Fragment z YouTube jest pobierany i transkrybowany z zapasem 10 s z każdej strony (`ingest.source@1` 1.2.0: `in_ms`/`out_ms` to okno, `trim_in_ms`/`trim_out_ms` to rolka). Poszerzenie zakresu w edytorze dokłada napisy tylko w nowym kawałku (`relayout` z `merge_range`, łącznie z fragmentem przyciętym starą granicą).
3. Sygnały: zdania z reklamą lub kodem rabatowym („sponsor”, „link w opisie”, „kod rabatowy”…) obniżają ocenę okna (×(1 − 1,2 × udział), min. ×0,3) i dają tag „reklama / sponsor?”, który widzi też LLM.
4. Format może mieć `auto_cut` ([ADR 0006](0006-surowka-do-rolki.md)): autopilot czeka na cięcie i dopiero potem planuje grafiki.

## Uzupełnienie 3 (2026-12-09): dwa etapy (Gemini sędzią) i cierpliwe ponawianie, tylko za darmo

Problem: darmowy Gemini przy dużym ruchu prawie stale zwraca 503, a oglądanie całego filmu to wiele długich zapytań. Jednocześnie sam tekst i czat nie wystarczają, żeby trafiać w naprawdę dobre momenty. Decyzja użytkownika: bez płatnych modeli.

1. **Ranking w dwóch etapach** (`radar-rank`):
   - etap 1 bez zmian: LLM czyta cały transkrypt (tekst, tanio), sygnały dają kandydatów;
   - nowa możliwość `moments.shortlist@1` (sf.radar 1.3.0, lokalnie): krótka lista 9–18 kandydatów (wybór AI tekstowego + najlepsze okna sygnałów, bez nakładania się), każdy z ±2 zdaniami kontekstu (najwyżej maks. długość + 30 s);
   - etap 2, „sędzia”: `llm.video@1` z polem `clips` (Gemini 1.3.0) ogląda tylko te fragmenty z linku YouTube, po 4 w jednym zapytaniu, 1 kl./s. Prompt `radar-judge@1`. Ocenia hook, samodzielność, puentę, emocje i obraz (0–10) i całość (0–100), poprawia granice w obrębie kontekstu, pisze tytuł i hook;
   - ocena końcowa ocenionego momentu: 0,65 × sędzia + 0,20 × AI tekstowe + 0,15 × sygnały. Moment ma pole `judge` (oceny cząstkowe); UI pokazuje je na fioletowo;
   - sędzia tylko dla linków YouTube i dostawcy innego niż „Bez AI” (opcja `RadarOptions.judge`, domyślnie włączona). Oglądanie całego filmu (`watch`) zostaje jako opcja, domyślnie wyłączona.
2. **Gust klienta**: rdzeń składa do promptów (tekstowego i sędziego) przykłady momentów tego klienta, które montażysta wcześniej wybrał (zaakceptowane albo z rolką) i odrzucił (po 6, najnowsze).
3. **Cierpliwość wtyczki Gemini**: każda odpowiedź (część filmu, grupa fragmentów) jest zapamiętywana w katalogu roboczym kroku, więc ponowienie nie pyta drugi raz o to, co już przyszło. Grupa odrzucona błędem 400 idzie z mniejszym fps, a potem po jednym fragmencie. 429 jest rozróżniany: limit minutowy (`rate_limit`, ponawiany) i dzienny (`daily_limit`, bez ponawiania tego samego dnia).
4. **Ponawianie w tle przez rdzeń** (nie w jobie, żeby nie zajmować jednego z dwóch workerów):
   - gdy krok AI padnie z `overloaded`/`rate_limit`, radar kończy się momentami z tego, co jest, a rdzeń zapisuje `scan.ai_retry` (czas, próba) i sam uruchamia ocenę ponownie po 3, 5, 10, 15, 30, 30, 60, 60 min; przy `daily_limit` następnego dnia o 9:10 (reset limitu Google);
   - stan jest w bazie, więc przeżywa restart; wątek sprawdza co 20 s; ponawia tylko darmową ocenę;
   - „Spróbuj teraz” i „Nie ponawiaj” (`DELETE /api/radars/{id}/ai-retry`) w UI. Autopilot rusza dopiero po ocenie bez błędów AI.
5. Odrzucone: Groq (darmowy plan obcięty do 10 zapytań/min i 100 dziennie, tylko tekst), Claude (płatny, nie przyjmuje wideo).

## Konsekwencje

- Zweryfikowane na prawdziwym 65-minutowym polskim livestreamie (2026-12-06), w trybie „Bez AI”:
  - radar trwał 48 s (napisy YouTube, 1802 wiadomości czatu, 711 zdań);
  - autopilot zrobił z najlepszego momentu MP4 z grafiką w 168 s.
- Prawdziwe wywołania Claude, Gemini i Ollamy są niesprawdzone (brak kluczy i Ollamy na tej maszynie). Pokrywają je testy na zamockowanych odpowiedziach.
- Sygnały bez AI wybierają momenty żywe, ale nie rozumieją treści: na teście najwyżej poszła reklama czytana na streamie. Prawdziwą selekcję daje dopiero LLM.
- Przy tej pracy znaleziono i naprawiono błąd SDK. Wątek czytający stdin workera blokował na Windows ładowanie bibliotek natywnych (numpy/OpenBLAS) i krok wisiał bez końca. Teraz worker czyta potok przez duplikat deskryptora, a standardowe wejście procesu wskazuje na NUL.
- Na później (Etap 4): uczenie się gustu klienta z decyzji akceptuj/odrzuć, premia za coiny z dużym ruchem ceny, masowa kolejka nocna.
