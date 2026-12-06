# ADR 0001: Pomijamy Etap 0b, pierwsza wersja to przepływ „VOD → rolka”

- Status: przyjęta
- Data: 2026-12-06

## Kontekst

Etap 0 dał wystarczająco dużo faktów (`docs/spikes.md`). Brat doprecyzował sposób pracy:

- rolki robi **głównie z VOD-ów z YouTube** (livestreamy klientów z branży **crypto**): wycina twarz klienta, pod nią daje jego wykres, dodaje animowane napisy i drobne animacje;
- czasem nagrania ekranu z platformy giełdy („co się robi na platformie”);
- grafiki (np. wykresy, logotypy kryptowalut) bierze z internetu;
- **może nagrywać w H.265 (XAVC HS)**, więc materiał z aparatu dekoduje Quick Sync;
- kupuje dodatkowy dysk 1 TB.

Użytkownik prosi o działające narzędzie zamiast kolejnych testów.

## Decyzja

1. **Etap 0b odpada jako osobny etap.** Niezweryfikowane rzeczy obsługujemy defensywnie w kodzie:
   - Whisper uruchamiamy w osobnym procesie; gdy GPU zawiedzie (crash, brak VRAM, Resolve zajmuje kartę), następuje automatyczny fallback na CPU;
   - proxy niepotrzebne przy H.265 + Quick Sync;
   - napisy do Resolve w v1 idą jako **nakładka wideo z kanałem alfa** (ten sam render co tryb ekspresowy). Import i wstawianie klipów są potwierdzone w Etapie 0. Natywne Text+ zostaje jako tryb v2;
   - kadrowanie w Resolve przez `SetProperty` (Zoom/Pan/Tilt/Crop) z jawnie ustawionym `timelineInputResMismatchBehavior`, sprawdzane u brata przy pierwszym użyciu.
2. **Etap 1 zmienia się w „pierwszą wersję użytkową”**: minimalny fundament (rdzeń, joby, host wtyczek, UI) **plus pełny przepływ VOD → rolka** zamiast samego ingestu.
3. **UI na początek działa w przeglądarce** (rdzeń serwuje zbudowany front na `127.0.0.1`). Powłoka Tauri dochodzi przy pakowaniu instalatora. Stos się nie zmienia, zmienia się tylko kolejność.

## Konsekwencje

- Brat dostaje realną korzyść po pierwszej wersji: format klienta (pozycja twarzy i wykresu + styl napisów) ustawia raz, a potem rolka to link + zakres czasu.
- Ryzyka z Etapu 0b (Whisper na GPU, kadrowanie w Resolve) wychodzą w pierwszym użyciu, a nie w teście. Kod musi mieć fallbacki i czytelne komunikaty błędów.
- Biblioteka grafik i wykresy crypto (moduł M) to następny krok po pierwszej wersji.
