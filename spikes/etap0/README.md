# Testy stanowiska — StudioFlow Hub (Etap 0)

Cześć! Te testy sprawdzają Twój komputer i DaVinci Resolve, żebyśmy budowali aplikację pod Twój prawdziwy sprzęt i sposób pracy. Wystarczy dwuklik, a resztą zajmie się skrypt.

## Co zrobić

1. **Rozpakuj cały folder** (np. na Pulpit albo do `D:\`). Nie uruchamiaj z wnętrza ZIP-a.
2. Dwuklik **`1_TESTY_GLOWNE.bat`** i odpowiadaj na pytania w oknie (T = tak, N = nie, Enter = domyślnie).
   - Czas: 15–30 minut, plus 15–40 minut, jeśli włączysz opcjonalny test transkrypcji.
   - Przyda się: **jeden oryginalny plik z karty ZV-E10 II** i **link do typowego filmu z YouTube**, z którego robisz shorty.
3. Kiedy masz chwilę na zwykły montaż: dwuklik **`2_MONITOR_MONTAZU.bat`** i przez ok. 20 minut pracuj normalnie w Resolve. Skrypt mierzy, ile pamięci karty, RAM-u i procesora zużywa Resolve.
4. Na **Pulpicie** pojawią się pliki `StudioFlow_Etap0_Testy_....zip` i `StudioFlow_Etap0_Monitor_....zip`. **Odeślij je.**

Jeśli Windows pokaże niebieskie okno „System Windows ochronił ten komputer”, kliknij **Więcej informacji → Uruchom mimo to**. Tak wygląda każdy skrypt pobrany z internetu.

## Przed testem Resolve (krok 8)

- Zapisz pracę (Ctrl+S). Najlepiej otwórz nowy, pusty projekt.
- W Resolve: **DaVinci Resolve → Preferences → System → General → „External scripting using” → Local**. Zapisz i zrestartuj Resolve.
- Test tworzy **osobny projekt** `StudioFlow_Test_Etap0_...`. Twoje projekty nie są zmieniane. Po wszystkim możesz go usunąć w Project Managerze.
- W trakcie testu skrypt otworzy 2–3 krótkie timeline'y i zapyta, czy odtwarzają się płynnie. Przed oceną wyłącz proxy (Playback → Use Proxy Media, bez zaznaczenia).

## Co sprawdzają testy

| Krok | Co | Po co |
|---|---|---|
| 1–2 | Procesor, RAM, karty graficzne, dyski | Czy działa grafika Intel (Quick Sync) i ile mamy zasobów |
| 3 | Instalacja Resolve 21 + dokumentacja API | Jakie funkcje Resolve da się sterować z aplikacji |
| 5 | Kodeki i dekodowanie sprzętowe | Czy pliki 4:2:2 10-bit z aparatu wymagają proxy |
| 6 | Twój plik z ZV-E10 II | Ustawienia nagrywania i szybkość proxy |
| 7 | Twój link z YouTube | Formaty, „najczęściej odtwarzane” fragmenty, komentarze z czasami |
| 8 | Połączenie z Resolve przez API | Import, timeline, markery, napisy, eksport, render, płynność |
| 9 | Transkrypcja po polsku (opcjonalnie) | Jakość, szybkość i zużycie pamięci karty |
| 10 | Kilka pytań o Twoją pracę | Żeby aplikacja robiła to, co Ci naprawdę zabiera czas |

## Co trafia do pliku z wynikami, a co nie

- **Trafia:** parametry sprzętu, wyniki pomiarów, logi, dokumentacja API Resolve, parametry Twojego pliku z aparatu (bez samego nagrania), podsumowanie filmu z YouTube, transkrypt z testu 9 (jeśli go uruchomisz) i odpowiedzi na pytania.
- **Nie trafia:** Twoje nagrania, nazwy Twoich projektów, nazwa użytkownika i komputera (są automatycznie zamieniane na `<UZYTKOWNIK>` / `<KOMPUTER>`).

## Co skrypt pobiera i gdzie

Nic nie jest instalowane w systemie. Wszystko trafia do folderu `_robocze` obok skryptów i **można go po wszystkim po prostu usunąć**:

- FFmpeg, yt-dlp, Deno, uv + Python (~250 MB),
- w opcjonalnym teście transkrypcji: biblioteki CUDA i modele Whisper (~5–6 GB).

## Gdy coś pójdzie nie tak

Test nie przerywa się przy błędzie, tylko przechodzi dalej. Błędy zapisuje do `bledy.log`, który też trafia do ZIP-a, więc i tak odeślij wyniki.
