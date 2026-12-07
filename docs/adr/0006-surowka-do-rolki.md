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
3. **Kolejne kroki integracji** (do zrobienia):
   1. `ReelSpec.cuts`: zakresy `keep`. Compose buduje OTIO z wieloma klipami na ścieżkę (każde cięcie to osobny, edytowalny klip w Resolve), a render ekspresowy skleja odcinki.
   2. **Mapowanie czasu** źródło → rolka po cięciach: napisy i grafiki przesuwają się razem z treścią. Plan grafik i napisy liczą się na czasie rolki.
   3. **Punch-in** na cięciach: naprzemienny zoom 100% / 112–120% na twarz, żeby ukryć skoki obrazu. W Resolve jako Zoom klipu, w ekspresowym jako crop.
   4. **Przegląd w edytorze**: transkrypt z przekreślonymi wyciętymi słowami (fiolet = decyzja automatu); klik przywraca fragment. Niepewne cięcia jako markery w Resolve.
   5. Wiele plików naraz (kolejne ujęcia), obrót z metadanych, LUT S-Log3 → Rec.709, głośność −14 LUFS, muzyka z duckingiem.
   6. Opcjonalnie LLM (`llm.structured@1`): podział długiego nagrania na kilka rolek i hook na początek; propozycje do akceptacji.

## Konsekwencje

- Cięcie bez AI jest darmowe, powtarzalne i testowalne. Jakość zależy od czasów słów z Whispera (`large-v3-turbo`, wyrównanie słów). Dla materiału z aparatu transkrypcja całości to kolejka nocna albo bezczynny GPU (ARCHITEKTURA §2.6).
- Test na płynnej wypowiedzi ze streamu (51,6 s): wycięte 3 pauzy (1,2 s), zero fałszywych dubli.
- Rolka z cięciami ma czas rolki różny od czasu źródła. Mapowanie czasu musi być jedno i wspólne dla podglądu, renderu i Resolve (pkt 3.2).
