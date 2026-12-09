# Przepisy efektów (ADR 0007 §9)

Jeden plik = jeden przepis z panelu „Efekty” w edytorze rolki. Rdzeń tylko je wczytuje i przekazuje reżyserowi (`graphics.suggest@2`, `plugins/graphics/director.py`, `style_of`). Brak pola = styl domowy.

```yaml
id: hype                # = nazwa pliku
name: Hype              # w UI
icon: "🔥"
description: …          # jedno zdanie dla montażysty
order: 3                # kolejność kart
temperature_min: 0.6    # najmniejsza odwaga wariantów (suwak w formacie może dać więcej)
graphics:
  per_graphic_s: 5      # mniej więcej jedna grafika na tyle sekund
  min_gap_ms: 3000      # odstęp między grafikami
  max_stamps: 2         # akcenty słów na rolkę
  templates: [price_card, big_number, coin_badge, word_stamp, ranking, level_line, counter, pictograms,
              chart_ta, fear_greed]
  levels: false         # „opór / wsparcie / cel” + liczba → linia poziomu
  numbers: {big_number: 1}   # liczba bez ceny coina: duża liczba albo licznik (counter), wagi
                             # pictograms = „1 na 10”, „co trzeci” z wypowiedzi (styl domowy też)
                             # chart_ta = świece z minuty nagrania przy rozmowie o AT (rdzeń je pobiera)
                             # fear_greed = zegar indeksu z dnia nagrania, gdy o nim mowa
  broll: {video_card: 3, split: 1}   # przebitki przy tematach z wypowiedzi (giełda, inflacja, złoto…):
                             # propozycje z hasłem do stocku, czekają na klip wybrany przez montażystę
  broll_max: 2          # najwięcej propozycji przebitek na rolkę
variants:               # palety wejść/wyjść/ruchu w trakcie z wagami (najcięższa = styl domowy)
  big_number: {anim_in: {zoom_blur: 4, pop: 2}}
camera:
  hook_push: 1.07       # najazd na hook (0 = bez)
  punch: 1.18           # zbliżenie na akcentach (0 = bez)
  per_move_s: 7
  ease_in_ms: 260
  ease_out_ms: 420
  hold_ms: 700
  target: speaker       # albo chart (w układzie twarz + wykres)
  accents: [numbers, stamps, graphics]
flash: {at: [numbers], max: 2, color: white}   # at: numbers | stamps | graphics (YAML: nie „on”)
fixed: {progress_bar: false, cta: "", breaking: false}  # cta = pasek na końcu z tym tekstem;
                                                        # breaking = pasek PILNE na start (1. zdanie)
fx:                     # przejścia na cięciach surówki i wstrząs (w MP4 wypalone, w Resolve markery)
  transitions: {whip: 2, flash: 1}   # rodzaje z wagami: whip, zoom, flash, glitch (brak = zwykłe cięcia)
  share: 0.5            # część cięć z przejściem (rozłożone równo, min. 2,5 s odstępu)
  shake: [numbers]      # wstrząs obrazu na wypowiedzianych liczbach (najwyżej 2 na rolkę)
```
