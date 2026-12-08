"""Graphics plan from the transcript (deterministic, free): which template, when and where.

Rules of a good reel instead of "an icon for every keyword":
- the strongest moments get graphics: spoken numbers (big number), a coin with its price
  (price card), the first mention of a coin (coin badge), warnings and moves (word stamp);
- rhythm: at least ``MIN_GAP_MS`` between graphics, about one per 5 s, nothing in the last second;
- place by layout: cards beside the head in the face panel, numbers and stamps over the
  chart panel, never in the caption band or under the platform buttons (right column, bottom).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from keywords import Coin, coin_matcher, norm

MIN_GAP_MS = 3000
TAIL_MS = 1200
SECONDS_PER_GRAPHIC = 5
COIN_REPEAT_MS = 12000
MAX_STAMPS = 2

# Camera (ADR 0007): punch-ins on the accents, a slow push while the hook is on screen.
PUNCH_ZOOM = 1.18
PUSH_ZOOM = 1.07
HOOK_MS = 2400
CAMERA_GAP_MS = 4000  # between the starts of two moves
CAMERA_REST_MS = 1500  # still picture between two moves
SECONDS_PER_MOVE = 7

DURATION = {"price_card": 3200, "big_number": 2100, "coin_badge": 2300, "word_stamp": 1500}
PRIORITY = {"price_card": 3, "big_number": 3, "coin_badge": 2, "word_stamp": 1}

# Spoken stems (diacritics removed) -> stamp colour and icon. Other topics get no graphic:
# a stamp is only worth it for a warning or a clear move.
STAMPS: list[tuple[tuple[str, ...], str, str]] = [
    (("uwag", "ostrzez", "warning", "ryzyk", "risk", "niebezpiecz", "scam", "oszust"), "down", "warn"),
    (("wzrost", "wzrosl", "wzrosn", "rosnie", "rosna", "pompa", "pompuj", "pump", "hossa", "ath"), "up", "up"),
    (("spad", "spadl", "dump", "bessa", "krach", "crash", "przecen"), "down", "down"),
]  # fmt: skip

_NUM = re.compile(
    r"^(?P<sign>[+\-−]?)(?P<cur>[$€]?)(?P<int>\d{1,3}(?:[  ]\d{3})+|\d+)(?:[.,](?P<frac>\d+))?(?P<unit>k|K|%|x|X)?$"
)
UNIT_WORDS: list[tuple[tuple[str, ...], str]] = [
    (("tysiac", "tysiace", "tysiecy", "tys", "k", "kilo"), "k"),
    (("milion", "miliony", "milionow", "mln"), " mln"),
    (("miliard", "miliardy", "miliardow", "mld"), " mld"),
    (("procent", "procenty", "procentow", "proc"), "%"),
    (("razy", "x"), "x"),
]
CURRENCY_WORDS = {
    "dolar": "$", "dolary": "$", "dolarow": "$", "dolarach": "$", "usd": "$", "baksow": "$",
    "euro": "€", "zlotych": " zł", "zloty": " zł", "zlote": " zł", "zl": " zł", "pln": " zł",
}  # fmt: skip


@dataclass
class Spoken:
    value_text: str  # as shown on screen: "82k", "40%", "3x", "1,5 mln"
    price_text: str  # for a price card: "82 000 $"
    at_ms: int
    end_ms: int
    is_money: bool
    words: str


def _unit(word: str) -> str | None:
    w = norm(word)
    for forms, unit in UNIT_WORDS:
        if w in forms:
            return unit
    return None


def _group(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def spoken_numbers(words: list[dict[str, Any]]) -> list[Spoken]:
    """Numbers worth a graphic: with a unit (k, %, x, mln, currency) or at least 1000."""
    out: list[Spoken] = []
    i = 0
    while i < len(words):
        raw = words[i]["text"].strip(" ,.;:!?\"'()")
        m = _NUM.match(raw)
        if not m:
            i += 1
            continue
        j = i + 1
        unit = (m.group("unit") or "").lower()
        unit = {"k": "k", "%": "%", "x": "x"}.get(unit, "")
        cur = {"$": "$", "€": "€"}.get(m.group("cur"), "")
        if not unit and j < len(words) and (u := _unit(words[j]["text"])):
            unit, j = u, j + 1
        if j < len(words) and (c := CURRENCY_WORDS.get(norm(words[j]["text"]))):
            cur, j = c, j + 1
        int_part = int(re.sub(r"\D", "", m.group("int")))
        frac = m.group("frac") or ""
        value = float(f"{int_part}.{frac}") if frac else float(int_part)
        if not unit and not cur and (value < 1000 or 1900 <= value <= 2100):
            i += 1
            continue
        num = f"{int_part}{',' + frac if frac else ''}"
        value_text = f"{num}{unit}" if unit else f"{_group(int_part)}{',' + frac if frac else ''}"
        sign = "-" if m.group("sign") in ("-", "−") else "+" if m.group("sign") == "+" else ""
        if cur == "$":
            value_text = f"${value_text}" if unit != "%" else value_text
        elif cur:
            value_text = f"{value_text}{cur if cur.startswith(' ') else ' ' + cur}"
        value_text = sign + value_text
        full = value * {"k": 1000, " mln": 1e6, " mld": 1e9}.get(unit, 1)
        is_money = bool(cur) or unit in ("k", " mln", " mld") or full >= 1000
        price_text = ""
        if is_money and unit not in ("%", "x"):
            sym = (cur or "$").strip()
            price_text = f"{_group(round(full))} {sym}" if full >= 100 else f"{num} {sym}"
        out.append(
            Spoken(value_text, price_text, int(words[i]["start_ms"]), int(words[j - 1]["end_ms"]), is_money,
                   " ".join(w["text"] for w in words[i:j]))
        )  # fmt: skip
        i = j
    return out


def stamp_for(word: str) -> tuple[str, str] | None:
    w = norm(word)
    if len(w) < 3:
        return None
    for stems, color, icon in STAMPS:
        if any(w.startswith(s) for s in stems):
            return color, icon
    return None


@dataclass
class Slots:
    """Places for graphics on the 9:16 frame (fractions), from the reel's layout."""

    card: tuple[float, float]
    number: tuple[float, float]
    stamp: tuple[float, float]
    extra: dict[str, Any] = field(default_factory=dict)


def slots(layout: dict[str, Any]) -> Slots:
    kind = layout.get("layout", "face_chart")
    caption_y = float(layout.get("caption_y", 0.40))
    # Half the height of the caption block (kinetic captions with key-word lines are taller).
    caption_half = float(layout.get("caption_half", 0.05))
    if kind == "face_chart":
        split = float(layout.get("split", 0.42))
        face_top = layout.get("order", "face_top") == "face_top"
        f0, f1 = (0.0, split) if face_top else (split, 1.0)
        c0, c1 = (split, 1.0) if face_top else (0.0, split)
        card = (0.26, f0 + 0.30 * (f1 - f0))
        number = (0.46, c0 + 0.24 * (c1 - c0))
        stamp = (0.46, c0 + 0.16 * (c1 - c0))
    else:
        card, number, stamp = (0.26, 0.14), (0.46, 0.62), (0.46, 0.64)

    def away_from_captions(p: tuple[float, float], half_h: float) -> tuple[float, float]:
        x, y = p
        if abs(y - caption_y) < half_h + caption_half:
            y = caption_y + (half_h + caption_half + 0.01) * (1 if y >= caption_y else -1)
        return x, min(max(y, half_h + 0.02), 0.78 - half_h)

    return Slots(away_from_captions(card, 0.06), away_from_captions(number, 0.07), away_from_captions(stamp, 0.05))


# -- ranking ("Aster, numer 9") -------------------------------------------------------------

RANK_WORDS = {"numer", "numerem", "numerze", "miejsce", "miejscu", "miejsca", "pozycja", "pozycji", "pozycję", "top"}
CARDINALS = {"jeden": 1, "dwa": 2, "trzy": 3, "cztery": 4, "pięć": 5, "sześć": 6, "siedem": 7, "osiem": 8,
             "dziewięć": 9, "dziesięć": 10}  # fmt: skip
ORDINALS = (("pierwsz", 1), ("drug", 2), ("trzec", 3), ("czwart", 4), ("piąt", 5), ("szóst", 6), ("siódm", 7),
            ("ósm", 8), ("dziewiąt", 9), ("dziesiąt", 10))  # fmt: skip
MIN_RANKS = 3


def rank_of(word: str) -> int | None:
    w = re.sub(r"[^\wąćęłńóśźż]", "", word.lower())
    if w.isdigit():
        n = int(w)
        return n if 1 <= n <= 10 else None
    if w in CARDINALS:
        return CARDINALS[w]
    for stem, n in ORDINALS:
        if w.startswith(stem):
            return n
    return None


def ranking_plan(
    words: list[dict[str, Any]], mentions: list[tuple[int, Coin, str]], length_ms: int | None
) -> dict[str, Any] | None:
    """A ranking video ("Aster, numer 9 … Toncoin, miejsce 8"): one list over the reel, each coin
    popping in when it is named and flying onto its place. None when fewer than 3 places."""
    cues: list[tuple[int, int]] = []
    for i, w in enumerate(words):
        if re.sub(r"[^\wąćęłńóśźż]", "", w["text"].lower()) not in RANK_WORDS:
            continue
        near = [words[j] for j in (i + 1, i + 2, i - 1) if 0 <= j < len(words)]
        for x in near:
            if (r := rank_of(x["text"])) is not None:
                cues.append((int(w["start_ms"]), r))
                break
    entries: dict[int, tuple[int, Coin]] = {}
    for at, r in cues:
        near = [(abs(m_at - at), m_at, c) for m_at, c, _ in mentions if -5000 <= m_at - at <= 2500]
        if not near:
            continue
        _, m_at, coin = min(near, key=lambda x: x[0])
        entries[r] = (min(m_at, at), coin)
    if len(entries) < MIN_RANKS:
        return None
    first = min(at for at, _ in entries.values())
    start = max(0, first - 1500)
    end = length_ms - 150 if length_ms else max(at for at, _ in entries.values()) + 4000
    places = 10 if max(entries) <= 10 else max(entries)
    lines = [
        f"{r} {coin.name} @{(at - start) / 1000:.1f}"
        for r, (at, coin) in sorted(entries.items(), key=lambda e: e[1][0])
    ]
    return {
        "template": "ranking",
        "params": {"title": "RANKING KRYPTOWALUT", "entries": "\n".join(lines), "places": places, "side": "left",
                   "suffix": "?", "pop_y": 0.6, "logos": ""},
        "start_ms": start,
        "end_ms": end,
        "x": 0.5,
        "y": 0.5,
        "w": 1.0,
        "rotation": 0,
        "anim_in": "fade",
        "anim_out": "fade",
        "note": f"Ranking: {len(entries)} pozycji",
        "word": "",
        "at_ms": first,
        "logo_coins": {
            coin.name.upper(): {"id": coin.id, "symbol": coin.symbol, "name": coin.name, "image": coin.image}
            for _, coin in entries.values()
        },
    }  # fmt: skip


@dataclass
class Plan:
    template: str
    at_ms: int
    params: dict[str, Any]
    note: str
    coin: Coin | None = None
    word: str = ""


def plan(
    words: list[dict[str, Any]],
    coins: list[Coin],
    layout: dict[str, Any],
    length_ms: int | None,
    *,
    stamps: bool = True,
) -> list[dict[str, Any]]:
    """Proposals ``{template, params, start_ms, end_ms, x, y, w, ...}`` ordered by time."""
    match = coin_matcher(coins)
    candidates: list[Plan] = []
    mentions: list[tuple[int, Coin, str]] = []
    for w in words:
        c = match(w["text"])
        if c:
            mentions.append((int(w["start_ms"]), c, w["text"]))
    rank = ranking_plan(words, mentions, length_ms)
    if rank is not None:
        # The list shows every coin of the ranking: no separate badges for them.
        listed = {c["id"] for c in rank["logo_coins"].values()}
        mentions = [m for m in mentions if m[1].id not in listed]
    numbers = spoken_numbers(words)
    for n in numbers:
        # The coin said just before the number (or right after it: "82 tysiące za bitcoina").
        before = [c for at, c, _ in mentions if n.at_ms - 6000 <= at <= n.at_ms]
        after = [c for at, c, _ in mentions if n.at_ms < at <= n.at_ms + 1500]
        coin = before[-1] if before else after[0] if after else None
        if coin and n.price_text:
            candidates.append(
                Plan("price_card", n.at_ms, {"symbol": coin.symbol.upper(), "name": coin.name, "price": n.price_text,
                                             "change": "", "change_label": ""},
                     f"„{n.words}” – {coin.name}", coin, n.words)
            )  # fmt: skip
        else:
            label = coin.name if coin else ""
            candidates.append(
                Plan("big_number", n.at_ms, {"value": n.value_text, "label": label}, f"„{n.words}”", None, n.words)
            )
    last_coin: dict[str, int] = {}
    for at, c, word in mentions:
        if at - last_coin.get(c.id, -COIN_REPEAT_MS * 10) < COIN_REPEAT_MS:
            continue
        last_coin[c.id] = at
        candidates.append(
            Plan("coin_badge", at, {"symbol": c.symbol.upper(), "name": c.name}, f"„{word}” – {c.name}", c, word)
        )
    if stamps:
        for w in words:
            if s := stamp_for(w["text"]):
                text = re.sub(r"[^\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", "", w["text"]).upper()
                if 3 <= len(text) <= 12:
                    candidates.append(
                        Plan("word_stamp", int(w["start_ms"]), {"text": text, "color": s[0], "icon": s[1],
                                                               "shape": "stamp"}, f"„{w['text']}”", None, w["text"])
                    )  # fmt: skip

    limit = max(2, (length_ms or 30000) // 1000 // SECONDS_PER_GRAPHIC)
    chosen: list[Plan] = []
    n_stamps = 0
    for p in sorted(candidates, key=lambda p: (-PRIORITY[p.template], p.at_ms)):
        if length_ms is not None and p.at_ms > length_ms - TAIL_MS:
            continue
        if any(abs(p.at_ms - q.at_ms) < MIN_GAP_MS for q in chosen):
            continue
        if p.template == "word_stamp":
            if n_stamps >= MAX_STAMPS:
                continue
            n_stamps += 1
        chosen.append(p)
        if len(chosen) >= limit:
            break

    sl = slots(layout)
    out = []
    for p in sorted(chosen, key=lambda p: p.at_ms):
        start = max(0, p.at_ms - 120)
        end = start + DURATION[p.template]
        if length_ms is not None:
            end = min(end, length_ms - 150)
        if end - start < 600:
            continue
        x, y = {"price_card": sl.card, "coin_badge": sl.card, "big_number": sl.number, "word_stamp": sl.stamp}[
            p.template
        ]
        item: dict[str, Any] = {
            "template": p.template,
            "params": p.params,
            "start_ms": start,
            "end_ms": end,
            "x": round(x, 4),
            "y": round(y, 4),
            "w": {"price_card": 0.52, "coin_badge": 0.34, "big_number": 0.58, "word_stamp": 0.46}[p.template],
            "rotation": {"price_card": -2, "word_stamp": -5}.get(p.template, 0),
            "anim_in": {"price_card": "slide_right", "coin_badge": "pop", "big_number": "zoom_blur",
                        "word_stamp": "stamp"}[p.template],
            "anim_out": {"price_card": "slide_left", "coin_badge": "pop", "big_number": "pop",
                         "word_stamp": "fade"}[p.template],
            "note": p.note,
            "word": p.word,
            "at_ms": p.at_ms,
        }  # fmt: skip
        if p.coin is not None:
            item["coin"] = {"id": p.coin.id, "symbol": p.coin.symbol, "name": p.coin.name, "image": p.coin.image}
        out.append(item)
    if rank is not None:
        out.insert(0, rank)
    return out


def camera_plan(
    words: list[dict[str, Any]], items: list[dict[str, Any]], length_ms: int | None
) -> list[dict[str, Any]]:
    """Camera moves on the speaker (reel time): a slow push during the hook, then punch-ins
    that land on the strongest words: spoken numbers, warnings and moves, the moments the
    graphics plan picked. About one move per ``SECONDS_PER_MOVE`` s, a still picture between them."""
    length = length_ms if length_ms is not None else max((int(w["end_ms"]) for w in words), default=0)
    if length < 4000:
        return []
    accents: list[tuple[int, int, int, str]] = []  # (priority, at, word end, why)
    for n in spoken_numbers(words):
        accents.append((3, n.at_ms, n.end_ms, f"„{n.words}”"))
    for w in words:
        if stamp_for(w["text"]):
            accents.append((2, int(w["start_ms"]), int(w["end_ms"]), f"„{w['text']}”"))
    for it in items:
        if "at_ms" in it:
            accents.append((1, int(it["at_ms"]), int(it["at_ms"]) + 600, it.get("note") or it["template"]))
    moves: list[dict[str, Any]] = []
    if length >= 6000:
        moves.append({"start_ms": 0, "end_ms": HOOK_MS, "zoom": PUSH_ZOOM, "ease_in_ms": HOOK_MS - 400,
                      "ease_out_ms": 400, "target": "speaker", "note": "Najazd na start (hook)"})  # fmt: skip
    limit = len(moves) + max(1, length // 1000 // SECONDS_PER_MOVE)
    for _prio, at, end, why in sorted(accents, key=lambda a: (-a[0], a[1])):
        start = max(0, at - 260)  # fully in when the word starts
        stop = min(max(end + 700, start + 1400), start + 2600, length - 300)
        if stop - start < 900 or start > length - 1500:
            continue
        clash = any(
            abs(start - m["start_ms"]) < CAMERA_GAP_MS
            or (start < m["end_ms"] + CAMERA_REST_MS and m["start_ms"] < stop + CAMERA_REST_MS)
            for m in moves
        )
        if clash:
            continue
        moves.append({"start_ms": start, "end_ms": stop, "zoom": PUNCH_ZOOM, "ease_in_ms": 260, "ease_out_ms": 420,
                      "target": "speaker", "note": f"Zbliżenie na {why}"})  # fmt: skip
        if len(moves) >= limit:
            break
    return sorted(moves, key=lambda m: m["start_ms"])
