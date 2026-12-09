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
from itertools import pairwise
from typing import Any

from broll_topics import broll_talks
from keywords import Coin, coin_matcher, norm
from variety import Chooser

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

DURATION = {"price_card": 3200, "big_number": 2100, "coin_badge": 2300, "word_stamp": 1500, "level_line": 3500,
            "counter": 2600, "pictograms": 3600, "chart_ta": 6500, "ta_scene": 6500, "fear_greed": 3800,
            "video_card": 3400,
            "split": 3200, "broll": 2600}  # fmt: skip
PRIORITY = {"price_card": 3, "big_number": 3, "coin_badge": 2, "word_stamp": 1, "level_line": 4, "counter": 3,
            "pictograms": 4, "chart_ta": 5, "ta_scene": 5, "fear_greed": 4, "video_card": 2, "split": 2,
            "broll": 2}  # fmt: skip
BROLL_TEMPLATES = ("video_card", "split", "broll")
WIDTH = {"price_card": 0.52, "coin_badge": 0.34, "big_number": 0.58, "word_stamp": 0.46, "level_line": 0.86,
         "counter": 0.72, "pictograms": 0.78}  # fmt: skip
BREAKING_MS = 3500
ROTATES = ("price_card", "coin_badge", "big_number", "word_stamp")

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
    (("tysiac", "tysiace", "tysiecy", "tysiacach", "tysiacami", "tys", "k", "kilo"), "k"),
    (("milion", "miliony", "milionow", "milionach", "mln"), " mln"),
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
    value: float = 0.0  # full value ("85 tysięcy" -> 85000)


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
                   " ".join(w["text"] for w in words[i:j]), full if unit not in ("%", "x") else 0.0)
        )  # fmt: skip
        i = j
    return out


COUNT_WORDS = {"jeden": 1, "jedna": 1, "jedno": 1, "jednego": 1, "jednej": 1, "dwa": 2, "dwie": 2, "dwoch": 2,
               "trzy": 3, "trzech": 3, "cztery": 4, "czterech": 4, "piec": 5, "pieciu": 5, "szesc": 6, "szesciu": 6,
               "siedem": 7, "siedmiu": 7, "osiem": 8, "osmiu": 8, "dziewiec": 9, "dziewieciu": 9, "dziesiec": 10,
               "dziesieciu": 10, "dwadziescia": 20, "dwudziestu": 20, "sto": 100, "stu": 100}  # fmt: skip
EVERY = {"drugi": 2, "druga": 2, "trzeci": 3, "trzecia": 3, "czwarty": 4, "czwarta": 4, "piaty": 5, "piata": 5,
         "szosty": 6, "dziesiaty": 10, "dziesiata": 10}  # fmt: skip


def _count(word: str) -> int | None:
    w = norm(word.strip(" ,.;:!?\"'()"))
    if w.isdigit():
        return int(w)
    return COUNT_WORDS.get(w)


def ratios(words: list[dict[str, Any]]) -> list[tuple[int, int, int, str]]:
    """Spoken proportions for pictograms: "1 na 10", "trzech z dziesięciu", "co trzeci".
    Returns ``(at_ms, part, whole, words)`` with 2 <= whole <= 50 and part < whole."""
    out = []
    for i, w in enumerate(words):
        a = _count(w["text"])
        if a is not None and i + 2 < len(words) and norm(words[i + 1]["text"]) in ("na", "z", "ze"):
            b = _count(words[i + 2]["text"])
            if b is not None and 2 <= b <= 50 and 1 <= a < b:
                out.append((int(w["start_ms"]), a, b, " ".join(x["text"] for x in words[i : i + 3])))
        elif norm(w["text"]) == "co" and i + 1 < len(words):
            n = EVERY.get(norm(words[i + 1]["text"]).strip(" ,.;:!?"))
            if n:
                out.append((int(w["start_ms"]), 1, n, " ".join(x["text"] for x in words[i : i + 2])))
    return out


def headline(words: list[dict[str, Any]], max_words: int = 7) -> str:
    """The first sentence (or its first words) as a news headline."""
    out = []
    for w in words:
        out.append(w["text"])
        if len(out) >= max_words or re.search(r"[.!?]$", w["text"]):
            break
    text = " ".join(out).strip(" ,;:")
    return text[:1].upper() + text[1:]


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


# -- recipes and variety (ADR 0007 §7, §9) --------------------------------------------------

HOUSE_TEMPLATES = (
    "price_card",
    "big_number",
    "coin_badge",
    "word_stamp",
    "ranking",
    "pictograms",
    "chart_ta",
    "ta_scene",
    "fear_greed",
)

# Palettes of entrances, exits and idle moves; the heaviest one is the house style (temperature 0).
VARIANTS: dict[str, dict[str, dict[str, float]]] = {
    "price_card": {"anim_in": {"slide_right": 4, "pop": 2, "wipe": 1, "zoom_blur": 1},
                   "anim_out": {"slide_left": 4, "fade": 2, "pop": 1}, "idle": {"auto": 3, "float": 1}},
    "coin_badge": {"anim_in": {"pop": 4, "drop": 2, "zoom_blur": 1, "slide_up": 1},
                   "anim_out": {"pop": 4, "fade": 2, "zoom_blur": 1}, "idle": {"auto": 3, "float": 1, "sway": 1}},
    "big_number": {"anim_in": {"zoom_blur": 4, "pop": 2, "stamp": 1, "drop": 1},
                   "anim_out": {"pop": 4, "fade": 2, "zoom_blur": 1}, "idle": {"auto": 3, "pulse": 1}},
    "word_stamp": {"anim_in": {"stamp": 4, "pop": 2, "zoom_blur": 1},
                   "anim_out": {"fade": 4, "pop": 1}, "idle": {"auto": 3, "pulse": 1}},
    "level_line": {"anim_in": {"none": 1}, "anim_out": {"fade": 3, "wipe": 1}, "idle": {"none": 1}},
    "counter": {"anim_in": {"pop": 3, "zoom_blur": 1, "drop": 1}, "anim_out": {"fade": 3, "pop": 1},
                "idle": {"none": 1}},
    "pictograms": {"anim_in": {"fade": 3, "slide_up": 1}, "anim_out": {"fade": 1}, "idle": {"none": 1}},
    "chart_ta": {"anim_in": {"slide_up": 3, "pop": 1}, "anim_out": {"fade": 3, "slide_down": 1}, "idle": {"none": 1}},
    "ta_scene": {"anim_in": {"slide_up": 3, "pop": 1}, "anim_out": {"fade": 3, "slide_down": 1}, "idle": {"none": 1}},
    "fear_greed": {"anim_in": {"pop": 3, "slide_up": 1}, "anim_out": {"fade": 3, "pop": 1}, "idle": {"none": 1}},
}  # fmt: skip
CARD_SIDES = {"left": 3, "right": 1}

# Technical analysis words (stems without diacritics) -> level_line kind and label.
LEVELS: list[tuple[tuple[str, ...], str, str]] = [
    (("opor", "resist"), "resistance", "OPÓR"),
    (("wsparc", "support"), "support", "WSPARCIE"),
    (("target", "cel"), "target", "CEL"),
]


@dataclass
class Style:
    """A recipe (``effects/<id>.yaml``) read over the house defaults."""

    id: str = ""
    per_graphic_s: float = SECONDS_PER_GRAPHIC
    min_gap_ms: int = MIN_GAP_MS
    max_stamps: int = MAX_STAMPS
    templates: tuple[str, ...] = HOUSE_TEMPLATES
    levels: bool = False
    variants: dict[str, dict[str, dict[str, float]]] = field(default_factory=lambda: VARIANTS)
    hook_push: float = PUSH_ZOOM
    punch: float = PUNCH_ZOOM
    per_move_s: float = SECONDS_PER_MOVE
    ease_in_ms: int = 260
    ease_out_ms: int = 420
    hold_ms: int = 700
    target: str = "speaker"
    accents: tuple[str, ...] = ("numbers", "stamps", "graphics")
    flash_on: tuple[str, ...] = ()
    flash_max: int = 2
    flash_color: str = "white"
    progress_bar: bool = False
    cta: str = ""
    # Which template shows a spoken number without a coin price (weights; the heaviest at temperature 0).
    numbers: dict[str, float] = field(default_factory=lambda: {"big_number": 1.0})
    breaking: bool = False  # the "PILNE" bar at the start, the first sentence as the headline
    # Transitions at the cuts of a rough cut (kind -> weight; empty = plain cuts), the share of
    # cuts that get one, and what gets a shake (numbers).
    transitions: dict[str, float] = field(default_factory=dict)
    transition_share: float = 0.5
    shake_on: tuple[str, ...] = ()
    # B-roll proposals for spoken topics (template -> weight; empty = none) and their limit.
    broll: dict[str, float] = field(default_factory=dict)
    broll_max: int = 2


def style_of(recipe: dict[str, Any] | None) -> Style:
    r = recipe or {}
    g, cam, fl, fx = r.get("graphics") or {}, r.get("camera") or {}, r.get("flash") or {}, r.get("fixed") or {}
    eff = r.get("fx") or {}
    base = Style()
    variants = {t: dict(v) for t, v in VARIANTS.items()}
    for tpl, palette in (r.get("variants") or {}).items():
        variants[tpl] = {**variants.get(tpl, {}), **{k: dict(v) for k, v in palette.items()}}
    return Style(
        id=str(r.get("id") or ""),
        per_graphic_s=float(g.get("per_graphic_s", base.per_graphic_s)),
        min_gap_ms=int(g.get("min_gap_ms", base.min_gap_ms)),
        max_stamps=int(g.get("max_stamps", base.max_stamps)),
        templates=tuple(g.get("templates", base.templates)),
        levels=bool(g.get("levels", base.levels)),
        variants=variants,
        hook_push=float(cam.get("hook_push", base.hook_push)),
        punch=float(cam.get("punch", base.punch)),
        per_move_s=float(cam.get("per_move_s", base.per_move_s)),
        ease_in_ms=int(cam.get("ease_in_ms", base.ease_in_ms)),
        ease_out_ms=int(cam.get("ease_out_ms", base.ease_out_ms)),
        hold_ms=int(cam.get("hold_ms", base.hold_ms)),
        target=str(cam.get("target", base.target)),
        accents=tuple(cam.get("accents", base.accents)),
        flash_on=tuple(fl.get("at", base.flash_on)),
        flash_max=int(fl.get("max", base.flash_max)),
        flash_color=str(fl.get("color", base.flash_color)),
        progress_bar=bool(fx.get("progress_bar", base.progress_bar)),
        cta=str(fx.get("cta", base.cta)),
        numbers={str(k): float(v) for k, v in (g.get("numbers") or base.numbers).items()},
        breaking=bool(fx.get("breaking", base.breaking)),
        transitions={str(k): float(v) for k, v in (eff.get("transitions") or {}).items() if k in FX_TIMING},
        transition_share=float(eff.get("share", base.transition_share)),
        shake_on=tuple(eff.get("shake", base.shake_on)),
        broll={str(k): float(v) for k, v in (g.get("broll") or {}).items() if k in BROLL_TEMPLATES},
        broll_max=int(g.get("broll_max", base.broll_max)),
    )


def _recent(recent: list[dict[str, Any]] | None, key: str, sub: str | None = None) -> list[str]:
    out = []
    for f in recent or []:
        v = f.get(key)
        if sub is not None:
            v = v.get(sub) if isinstance(v, dict) else None
        if isinstance(v, str):
            out.append(v)
    return out


def level_of(word: str) -> tuple[str, str] | None:
    w = norm(word)
    for stems, kind, label in LEVELS:
        if any(w == s or (len(s) > 3 and w.startswith(s)) for s in stems):
            return kind, label
    return None


# Technical-analysis talk (stems without diacritics; short ones match whole words only) -> kind.
# "Strong" kinds alone make a candle chart; "chart" and "volume" need a second hint.
TA_WORDS: list[tuple[tuple[str, ...], str]] = [
    (("macd", "makd", "emacd", "macde"), "macd"),
    (("rsi", "eresaj", "eresi", "erese", "rsa"), "rsi"),
    (("ath", "atha", "athu", "athem", "ejtiejcz", "ejtiejcza"), "ath"),
    (("dywergen", "diverg"), "divergence"),
    (("fibo", "fibonac", "fibonacci"), "fibo"),
    (("srednia", "sredniej", "srednie", "srednich", "srednia200", "ema", "sma"), "average"),
    (("wykres", "wykresie", "wykresu", "swiec", "swieca", "swieczk", "candle", "chart"), "chart"),
    (("wolumen", "volume", "wolumenu"), "volume"),
]  # fmt: skip
TA_STRONG = {"macd", "rsi", "ath", "divergence", "fibo", "average"}
# "na dziennym", "czterogodzinny", "H1" -> candle interval.
INTERVAL_WORDS: list[tuple[tuple[str, ...], str]] = [
    (("dzienn", "daily", "d1", "tygodni", "weekly", "1d", "1w"), "1d"),
    (("czterogodzin", "4h", "h4", "4godzin"), "4h"),
    (("godzinow", "hourly", "h1", "1h", "godzinny", "godzinnym"), "1h"),
    (("pietnastomin", "15m", "m15", "pietnastk", "15minut"), "15m"),
    (("pieciomin", "5m", "m5"), "5m"),
]  # fmt: skip
TA_GAP_MS = 10000  # hints further apart start a new chart
TA_MIN_MS, TA_MAX_MS = 5500, 9000
TA_ASPECT = {"none": 560 / 860, "panel": 750 / 860}  # chart_ta card height / width
FG_ASPECT = 540 / 760  # fear_greed


def _stem_match(w: str, stems: tuple[str, ...]) -> bool:
    return any(w == s or (len(s) >= 5 and w.startswith(s)) for s in stems)


def ta_of(word: str) -> str | None:
    w = norm(word)
    for stems, kind in TA_WORDS:
        if _stem_match(w, stems):
            return kind
    return None


def interval_of(word: str) -> str | None:
    w = norm(word)
    for stems, iv in INTERVAL_WORDS:
        if _stem_match(w, stems):
            return iv
    return None


@dataclass
class TaTalk:
    start_ms: int
    end_ms: int
    kinds: set[str]
    words: list[str]
    interval: str
    levels: list[tuple[int, str, str, Spoken]]  # at, kind, label, number


def ta_talks(words: list[dict[str, Any]], numbers: list[Spoken]) -> list[TaTalk]:
    """Stretches of technical-analysis talk worth a candle chart: an indicator, ATH, divergence,
    Fibonacci or averages; or two levels with prices; or a chart word plus a second hint."""
    hits: list[tuple[int, str, str]] = []
    nxt = [w["text"] for w in words[1:]] + [""]
    for w, after in zip(words, nxt, strict=True):
        kind = ta_of(w["text"])
        n, a = norm(w["text"]), norm(after)
        if (n == "wszech" and a.startswith("czas")) or (n == "time" and a == "high"):
            kind = "ath"  # "szczyt wszech czasów", "all time high"
        if kind is None and (lv := level_of(w["text"])):
            kind = f"level:{lv[0]}"
        if kind is not None:
            hits.append((int(w["start_ms"]), kind, w["text"]))
    groups: list[list[tuple[int, str, str]]] = []
    for h in hits:
        if groups and h[0] - groups[-1][-1][0] <= TA_GAP_MS:
            groups[-1].append(h)
        else:
            groups.append([h])
    talks: list[TaTalk] = []
    used: set[int] = set()
    for g in groups:
        levels = []
        for at, kind, _ in g:
            if not kind.startswith("level:"):
                continue
            near = [n for n in numbers if -1500 <= n.at_ms - at <= 4000 and n.at_ms not in used and n.value >= 0.0001
                    and n.is_money]  # fmt: skip
            if near:
                lv_kind = kind.split(":", 1)[1]
                label = next(lbl for _, k, lbl in LEVELS if k == lv_kind)
                used.add(near[0].at_ms)
                levels.append((at, lv_kind, label, near[0]))
        kinds = {k for _, k, _ in g if not k.startswith("level:")}
        weak = len([k for _, k, _ in g if k in ("chart", "volume")])
        if not (kinds & TA_STRONG or len(levels) >= 2 or (weak and weak + len(levels) >= 2)):
            continue
        start, end = g[0][0], g[-1][0]
        iv = next((i for w in words if start - TA_GAP_MS <= w["start_ms"] <= end + TA_GAP_MS
                   and (i := interval_of(w["text"]))), "1h")  # fmt: skip
        talks.append(TaTalk(start, end, kinds, [t for _, _, t in g], iv, levels))
    return talks


# Illustrative TA scenes (template ta_scene, motion/scenes.ts): what was said -> which picture.
# Patterns go first; MACD and RSI alone default to the classic signal. The UI parser has the same
# words for typed commands (lib/assist/parse.ts, sceneIn).
SCENE_PATTERNS: list[tuple[str, str, str]] = [  # regex on the normalised words, bullish, bearish
    (r"golden cross|zlot\w* krzyz", "golden_cross", "golden_cross"),
    (r"death cross|krzyz\w* smierci", "death_cross", "death_cross"),
    (r"dywergen|diverg", "rsi_bull_div", "rsi_bear_div"),
    (r"odwrocon\w* glow|inverse head", "inv_head_shoulders", "inv_head_shoulders"),
    (r"glow\w* (z|i) ramion|head and shoulders", "head_shoulders", "head_shoulders"),
    (r"podwojn\w* (dn|dol)|double bottom", "double_bottom", "double_bottom"),
    (r"podwojn\w* szczyt|double top", "double_top", "double_top"),
    (r"(przebici|zlamani|wybici)\w* (w dol )?wsparci|breakdown", "breakdown", "breakdown"),
    (r"wybici\w* (z )?(gor\w* )?opor|breakout|przebici\w* opor", "breakout", "breakout"),
    (r"(odbici|odrzuceni)\w* od opor", "resistance_reject", "resistance_reject"),
    (r"odbici\w* od wsparci", "support_bounce", "support_bounce"),
]
SCENE_PANEL = {"macd_bull_cross": "macd", "macd_bear_cross": "macd", "rsi_oversold": "rsi", "rsi_overbought": "rsi",
               "rsi_bull_div": "rsi", "rsi_bear_div": "rsi"}  # fmt: skip
BEARISH = re.compile(r"\b(od gory|niedzwiedz\w*|spadkow\w*|bear\w*|sprzedaz\w*|w dol)\b")


def scene_of(text: str) -> tuple[str, bool] | None:
    """The illustrative scene for words (normalised, space separated) and whether it is a pattern
    a real chart would not show (divergence, crosses of averages, formations)."""
    bear = bool(BEARISH.search(text))
    for rx, bull_id, bear_id in SCENE_PATTERNS:
        if re.search(rx, text):
            return (bear_id if bear else bull_id), True
    if re.search(r"\b(macd|makd|emacd)\b", text):
        return ("macd_bear_cross" if bear else "macd_bull_cross"), False
    if re.search(r"\b(rsi|eresaj|eresi)\b", text):
        high = re.search(r"wykup|overbought|przegrz|powyzej 70|\b70\b", text)
        return ("rsi_overbought" if high else "rsi_oversold"), False
    return None


def pattern_talks(words: list[dict[str, Any]]) -> list[tuple[int, str, str]]:
    """Formations named without indicator words ("golden cross", "podwójne dno", "głowa z
    ramionami"): (time, scene, what was said), at most one per 10 s."""
    out: list[tuple[int, str, str]] = []
    for i, w in enumerate(words):
        at = int(w["start_ms"])
        if out and at - out[-1][0] < TA_GAP_MS:
            continue
        window = words[i : i + 5]
        found = scene_of(" ".join(norm(x["text"]) for x in window))
        # the pattern has to start at this word, not later in the window
        if found and found[1] and not scene_of(" ".join(norm(x["text"]) for x in window[1:])):
            out.append((at, found[0], " ".join(x["text"] for x in window[:4])))
    return out


def fear_greed_said(words: list[dict[str, Any]], at_ms: int) -> int | None:
    """An illustrative index value from the words around a Fear & Greed mention ("ekstremalny
    strach", "bardzo wysoka chciwość"); None when nothing says how high it is."""
    near = " ".join(norm(w["text"]) for w in words if at_ms - 4000 <= int(w["start_ms"]) <= at_ms + 8000)
    near = re.sub(r"fear( and| i)? greed|strach\w* i chciwo\w*|indeks\w*", " ", near)
    extreme = re.search(r"ekstrem|skrajn|bardzo|rekord", near)
    if re.search(r"\b(nisk\w*|panik\w*|strach\w*|fear)\b", near):
        return 9 if extreme else 27
    if re.search(r"\b(wysok\w*|chciwo\w*|greed|euforr\w*)\b", near):
        return 91 if extreme else 72
    return None


def sentiment_talk(words: list[dict[str, Any]]) -> tuple[int, str] | None:
    """The first mention of the Fear & Greed index: "fear and greed", "strach i chciwość",
    "indeks strachu"; (time, what was said)."""
    for i, w in enumerate(words):
        n = norm(w["text"])
        ahead = [norm(x["text"]) for x in words[i + 1 : i + 5]]
        if (
            n in ("feargreed", "fearandgreed", "fng")
            or (
                (n.startswith("fear") or n.startswith("strach"))
                and any(a.startswith(("greed", "chciwo")) for a in ahead)
            )
            or (n in ("indeks", "index", "wskaznik") and ahead and ahead[0].startswith(("strach", "fear")))
        ):
            said = " ".join(x["text"] for x in words[i : i + 4])
            return int(w["start_ms"]), said
    return None


def free_place(layout: dict[str, Any], aspect: float, max_w: float = 0.86) -> tuple[float, float, float]:
    """x, y, w of a large card: the larger free band above or below the captions, inside the
    safe area (0.02-0.78 of the height), as wide as fits."""
    caption_y = float(layout.get("caption_y", 0.40))
    caption_half = float(layout.get("caption_half", 0.05))
    above = (0.02, caption_y - caption_half - 0.01)
    below = (caption_y + caption_half + 0.01, 0.78)
    a, b = max(above, below, key=lambda r: r[1] - r[0])
    w = min(max_w, (b - a) * 1920 / (1080 * aspect))
    return 0.5, round((a + b) / 2, 4), round(max(0.4, w), 3)


def ta_place(layout: dict[str, Any], indicator: str) -> tuple[float, float, float]:
    """x, y, w of the candle chart (see ``free_place``)."""
    return free_place(layout, TA_ASPECT["panel" if indicator != "none" else "none"])


@dataclass
class Plan:
    template: str
    at_ms: int
    params: dict[str, Any]
    note: str
    coin: Coin | None = None
    word: str = ""
    dur: int = 0  # 0: the template's usual duration
    market: dict[str, Any] | None = None  # candles to fetch (chart_ta)


def plan(
    words: list[dict[str, Any]],
    coins: list[Coin],
    layout: dict[str, Any],
    length_ms: int | None,
    *,
    stamps: bool = True,
    style: Style | None = None,
    chooser: Chooser | None = None,
    recent: list[dict[str, Any]] | None = None,
    range_ms: tuple[int, int] | None = None,
    fear_greed: tuple[int, str] | None = None,
) -> list[dict[str, Any]]:
    """Proposals ``{template, params, start_ms, end_ms, x, y, w, ...}`` ordered by time.
    ``fear_greed``: the index of the recording day and that day ("6.12.2026"), when spoken about.
    ``style``: the recipe; ``chooser``: seeded variants; ``range_ms``: only this part of the reel."""
    st = style or Style()
    ch = chooser or Chooser()
    allowed = set(st.templates)
    match = coin_matcher(coins)
    candidates: list[Plan] = []
    mentions: list[tuple[int, Coin, str]] = []
    for w in words:
        c = match(w["text"])
        if c:
            mentions.append((int(w["start_ms"]), c, w["text"]))
    rank = ranking_plan(words, mentions, length_ms) if "ranking" in allowed and range_ms is None else None
    if rank is not None:
        # The list shows every coin of the ranking: no separate badges for them.
        listed = {c["id"] for c in rank["logo_coins"].values()}
        mentions = [m for m in mentions if m[1].id not in listed]
    numbers = spoken_numbers(words)
    used: set[int] = set()
    if "chart_ta" in allowed or "ta_scene" in allowed:
        # Technical-analysis talk: real candles of that minute with the spoken levels (ADR 0007 §5);
        # an illustrative picture when there is no coin to chart or a pattern real candles would not show.
        for talk in ta_talks(words, numbers):
            before = [c for at, c, _ in mentions if at <= talk.start_ms]
            during = [c for at, c, _ in mentions if talk.start_ms < at <= talk.end_ms + 3000]
            coin = before[-1] if before else during[0] if during else None
            said_text = " ".join(norm(w["text"]) for w in words
                                 if talk.start_ms - 2000 <= int(w["start_ms"]) <= talk.end_ms + 4000)  # fmt: skip
            scene = scene_of(said_text)
            if scene is not None and "ta_scene" in allowed and (coin is None or scene[1] or "chart_ta" not in allowed):
                dur = min(TA_MAX_MS, max(6000, talk.end_ms - talk.start_ms + 3500))
                said = " … ".join(dict.fromkeys(talk.words))
                candidates.append(
                    Plan("ta_scene", talk.start_ms, {"scene": scene[0], "title": "",
                                                     "variant": 1 + (talk.start_ms // 1000) % 30, "volume": True},
                         f"„{said}” – schemat poglądowy", None, talk.words[0], dur)
                )  # fmt: skip
                continue
            if coin is None or "chart_ta" not in allowed:
                continue  # no coin to chart
            indicator = "macd" if "macd" in talk.kinds else "rsi" if talk.kinds & {"rsi", "divergence"} else "none"
            levels = "\n".join(f"{round(n.value):d} {label}" if n.value >= 100 else f"{n.value:g} {label}"
                               for _, _, label, n in talk.levels)  # fmt: skip
            used.update(n.at_ms for *_, n in talk.levels)
            dur = min(TA_MAX_MS, max(TA_MIN_MS, talk.end_ms - talk.start_ms + 3000))
            said = " … ".join(dict.fromkeys(talk.words))
            candidates.append(
                Plan("chart_ta", talk.start_ms, {"title": "", "levels": levels, "indicator": indicator,
                                                 "visible": 48 if talk.interval != "1d" else 60, "ath": True},
                     f"„{said}” – świece {coin.name} ({talk.interval})", coin, talk.words[0], dur,
                     {"symbol": coin.symbol, "coin_id": coin.id, "name": coin.name, "interval": talk.interval})
            )  # fmt: skip
    if "ta_scene" in allowed:
        taken = [c.at_ms for c in candidates if c.template in ("chart_ta", "ta_scene")]
        for at, scene_id, said in pattern_talks(words):
            if any(abs(at - t) < TA_GAP_MS for t in taken):
                continue
            candidates.append(
                Plan("ta_scene", at, {"scene": scene_id, "title": "", "variant": 1 + (at // 1000) % 30,
                                      "volume": True}, f"„{said}” – schemat poglądowy", None, said.split()[0], 6500)
            )  # fmt: skip
    if "fear_greed" in allowed and (talk := sentiment_talk(words)):
        at, said = talk
        if fear_greed is not None:
            candidates.append(
                Plan("fear_greed", at, {"value": fear_greed[0], "label": "FEAR & GREED", "date": fear_greed[1],
                                        "source": True}, f"„{said}” – indeks z {fear_greed[1]}", None, said, 3800)
            )  # fmt: skip
        elif (value := fear_greed_said(words, at)) is not None:
            # No index for the recording day: the level the speaker describes, shown as such.
            candidates.append(
                Plan("fear_greed", at, {"value": value, "label": "FEAR & GREED", "date": "", "source": False},
                     f"„{said}” – poziom z wypowiedzi (poglądowo)", None, said, 3800)
            )  # fmt: skip
    if st.levels and "level_line" in allowed:
        # "opór na 85 tysiącach": a level line with the number instead of a big number.
        for w in words:
            lv = level_of(w["text"])
            if lv is None:
                continue
            at = int(w["start_ms"])
            near = [n for n in numbers if -1500 <= n.at_ms - at <= 4000 and n.at_ms not in used]
            if not near:
                continue
            n = near[0]
            used.add(n.at_ms)
            candidates.append(
                Plan("level_line", at, {"text": f"{lv[1]} {n.value_text.upper()}", "kind": lv[0], "side": "left",
                                        "dashed": True}, f"„{w['text']} … {n.words}”", None, w["text"])
            )  # fmt: skip
    for n in numbers:
        if n.at_ms in used:
            continue
        # The coin said just before the number (or right after it: "82 tysiące za bitcoina").
        before = [c for at, c, _ in mentions if n.at_ms - 6000 <= at <= n.at_ms]
        after = [c for at, c, _ in mentions if n.at_ms < at <= n.at_ms + 1500]
        coin = before[-1] if before else after[0] if after else None
        if coin and n.price_text and "price_card" in allowed:
            candidates.append(
                Plan("price_card", n.at_ms, {"symbol": coin.symbol.upper(), "name": coin.name, "price": n.price_text,
                                             "change": "", "change_label": ""},
                     f"„{n.words}” – {coin.name}", coin, n.words)
            )  # fmt: skip
        else:
            label = coin.name if coin else ""
            pal = {t: wt for t, wt in st.numbers.items() if t in allowed}
            if not pal:
                continue
            tpl = ch.pick(f"number:{n.at_ms}", pal)
            if tpl == "counter":
                params: dict[str, Any] = {"value": n.price_text or n.value_text, "label": label, "tiles": True}
            else:
                params = {"value": n.value_text, "label": label}
            candidates.append(Plan(tpl, n.at_ms, params, f"„{n.words}”", None, n.words))
    if "pictograms" in allowed:
        for at, part, whole, said in ratios(words):
            candidates.append(
                Plan("pictograms", at, {"text": f"*{part} na {whole}*", "total": whole, "filled": part,
                                        "cols": 5 if whole <= 10 else 6 if whole <= 30 else 10, "icon": "person"},
                     f"„{said}”", None, said)
            )  # fmt: skip
    last_coin: dict[str, int] = {}
    for at, c, word in mentions:
        if at - last_coin.get(c.id, -COIN_REPEAT_MS * 10) < COIN_REPEAT_MS or "coin_badge" not in allowed:
            continue
        last_coin[c.id] = at
        candidates.append(
            Plan("coin_badge", at, {"symbol": c.symbol.upper(), "name": c.name}, f"„{word}” – {c.name}", c, word)
        )
    if st.broll:
        # A spoken topic -> a b-roll proposal waiting for its clip (the editor picks it in the
        # library, the search phrase is ready). Never rendered without a clip.
        for at, topic, said in broll_talks(words):
            tpl = ch.pick(f"broll:{at}", st.broll)
            params = {"query": topic.query, "label": ""}
            if tpl == "split":
                params["half"] = "top"
            candidates.append(Plan(tpl, at, params, f"„{said}” – przebitka: szukaj „{topic.query}”", None, said))
    if stamps and "word_stamp" in allowed:
        for w in words:
            if s := stamp_for(w["text"]):
                text = re.sub(r"[^\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", "", w["text"]).upper()
                if 3 <= len(text) <= 12:
                    candidates.append(
                        Plan("word_stamp", int(w["start_ms"]), {"text": text, "color": s[0], "icon": s[1],
                                                               "shape": "stamp"}, f"„{w['text']}”", None, w["text"])
                    )  # fmt: skip

    span_ms = (range_ms[1] - range_ms[0]) if range_ms else (length_ms or 30000)
    if range_ms is not None:
        candidates = [p for p in candidates if range_ms[0] <= p.at_ms < range_ms[1] - 600]
    limit = max(1 if range_ms else 2, round(span_ms / 1000 / st.per_graphic_s))
    chosen: list[Plan] = []
    n_stamps = 0
    n_broll = 0
    for p in sorted(candidates, key=lambda p: (-PRIORITY.get(p.template, 3), p.at_ms)):
        if length_ms is not None and p.at_ms > length_ms - TAIL_MS:
            continue
        if any(abs(p.at_ms - q.at_ms) < st.min_gap_ms or _covers(p, q) or _covers(q, p) for q in chosen):
            continue
        if p.template == "word_stamp":
            if n_stamps >= st.max_stamps:
                continue
            n_stamps += 1
        if p.params.get("query") and p.template in BROLL_TEMPLATES:
            if n_broll >= st.broll_max:
                continue
            n_broll += 1
        chosen.append(p)
        if len(chosen) >= limit:
            break

    sl = slots(layout)
    out = []
    prev_in = ""
    side = ch.pick("card_side", CARD_SIDES, recent=_recent(recent, "card_side"))
    for k, p in enumerate(sorted(chosen, key=lambda p: p.at_ms)):
        start = max(0, p.at_ms - 120)
        end = start + (p.dur or DURATION.get(p.template, 3500))
        if length_ms is not None:
            end = min(end, length_ms - 150)
        if end - start < 600:
            continue
        tpl = p.template
        width = WIDTH.get(tpl, 0.6)
        if tpl == "chart_ta":
            x, y, width = ta_place(layout, str(p.params.get("indicator", "none")))
        elif tpl == "ta_scene":
            x, y, width = ta_place(layout, SCENE_PANEL.get(str(p.params.get("scene")), "none"))
        elif tpl == "fear_greed":
            x, y, width = free_place(layout, FG_ASPECT, 0.62)
        elif tpl == "video_card":
            x, y, width = free_place(layout, 9 / 16, 0.86)
        elif tpl in ("split", "broll"):
            x, y, width = 0.5, 0.5, 1.0
        else:
            x, y = {"price_card": sl.card, "coin_badge": sl.card, "big_number": sl.number, "word_stamp": sl.stamp,
                    "level_line": (0.5, sl.number[1]), "counter": (0.5, sl.number[1]),
                    "pictograms": (0.5, sl.number[1])}[tpl]  # fmt: skip
        rotation = float({"price_card": -2, "word_stamp": -5}.get(tpl, 0))
        if tpl in ("price_card", "coin_badge"):
            if side == "right":
                x, rotation = 1 - x, -rotation
            if ch.free:
                side = "left" if side == "right" else "right"  # cards take turns left and right
        palette = st.variants.get(tpl) or {"anim_in": {"pop": 1}, "anim_out": {"fade": 1}, "idle": {"auto": 1}}
        anim_in = ch.pick(f"{tpl}:in:{k}", palette["anim_in"], avoid=prev_in, recent=_recent(recent, "anim_in", tpl))
        prev_in = anim_in
        item: dict[str, Any] = {
            "template": tpl,
            "params": p.params,
            "start_ms": start,
            "end_ms": end,
            "x": round(x, 4),
            "y": round(y, 4),
            "w": width,
            "rotation": round(rotation + ch.jitter(f"{tpl}:rot:{k}", 3), 1) if tpl in ROTATES else 0,
            "anim_in": anim_in,
            "anim_out": ch.pick(f"{tpl}:out:{k}", palette["anim_out"]),
            "idle": ch.pick(f"{tpl}:idle:{k}", palette.get("idle") or {"auto": 1}),
            "note": p.note,
            "word": p.word,
            "at_ms": p.at_ms,
        }  # fmt: skip
        if p.coin is not None and p.market is None:
            item["coin"] = {"id": p.coin.id, "symbol": p.coin.symbol, "name": p.coin.name, "image": p.coin.image}
        if p.market is not None:
            # The core fetches the candles ending at the recording time of ``at_ms`` (sf.market).
            item["market"] = {**p.market, "at_ms": p.at_ms}
        if tpl in BROLL_TEMPLATES and p.params.get("query"):
            item["broll"] = p.params["query"]  # waits for a clip picked by the editor
        out.append(item)
    if rank is not None:
        out.insert(0, rank)
    out.extend(_extras(out, numbers, length_ms, st, range_ms, words))
    return out


def _covers(a: Plan, b: Plan) -> bool:
    """A candle chart or b-roll over a part of the frame holds the screen: nothing else starts
    while it is shown."""
    if a.template not in ("chart_ta", "ta_scene", "split", "broll"):
        return False
    return a.at_ms - 600 <= b.at_ms < a.at_ms + (a.dur or DURATION.get(a.template, 6000))


def _extras(
    items: list[dict[str, Any]],
    numbers: list[Spoken],
    length_ms: int | None,
    st: Style,
    range_ms: tuple[int, int] | None,
    words: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Flashes on the accents and the recipe's fixed elements (breaking bar, progress bar, closing call)."""
    out: list[dict[str, Any]] = []
    whole: dict[str, Any] = {"x": 0.5, "y": 0.5, "w": 1.0, "rotation": 0, "anim_in": "none", "anim_out": "none",
                             "idle": "none", "word": ""}  # fmt: skip
    times: list[tuple[int, str]] = []
    if "numbers" in st.flash_on:
        picked = {it["at_ms"] for it in items if "at_ms" in it}
        times += [(n.at_ms, f"„{n.words}”") for n in numbers if n.at_ms in picked]
    if "stamps" in st.flash_on:
        times += [(it["at_ms"], it["note"]) for it in items if it["template"] == "word_stamp"]
    if "graphics" in st.flash_on:
        times += [(it["at_ms"], it["note"]) for it in items if "at_ms" in it]
    seen: list[int] = []
    for at, why in sorted(set(times)):
        if len(seen) >= st.flash_max or any(abs(at - s) < 2500 for s in seen):
            continue
        if length_ms is not None and at > length_ms - TAIL_MS:
            continue
        seen.append(at)
        start = max(0, at - 60)
        out.append({**whole, "template": "flash", "params": {"color": st.flash_color, "strength": 0.8},
                    "start_ms": start, "end_ms": start + 320, "note": f"Błysk na {why}"})  # fmt: skip
    if range_ms is None and length_ms:
        if st.breaking and words and length_ms >= 6000:
            prices = [
                f"{it['params']['symbol']} {it['params']['price']}" for it in items if it["template"] == "price_card"
            ]
            coins = [it["params"]["symbol"] for it in items if it["template"] == "coin_badge"]
            ticker = " • ".join(dict.fromkeys(prices or coins))
            out.append({**whole, "template": "breaking", "y": 0.2, "anim_out": "fade", "start_ms": 0,
                        "end_ms": min(BREAKING_MS, length_ms - 150),
                        "params": {"label": "PILNE", "text": headline(words), "ticker": ticker, "color": "down",
                                   "live": True}, "note": "Pasek PILNE na start (przepis)"})  # fmt: skip
        if st.progress_bar:
            out.append({**whole, "template": "progress_bar", "params": {"thickness": 10, "color": "accent"},
                        "start_ms": 0, "end_ms": length_ms - 150, "y": 0.004, "anim_in": "fade",
                        "note": "Pasek postępu (przepis)"})  # fmt: skip
        if st.cta and length_ms >= 8000:
            out.append({**whole, "template": "lower_third", "params": {"title": st.cta, "subtitle": ""},
                        "start_ms": length_ms - 3000, "end_ms": length_ms - 150, "x": 0.4, "y": 0.74, "w": 0.66,
                        "anim_out": "wipe", "note": "Wezwanie na koniec (przepis)"})  # fmt: skip
    return out


# Transition timing: (lead before the cut, tail after it) in ms.
FX_TIMING = {"whip": (200, 240), "zoom": (240, 280), "flash": (80, 260), "glitch": (80, 200)}
FX_NOTE = {"whip": "Przejście whip", "zoom": "Przejście zoom", "flash": "Przejście błyskiem",
           "glitch": "Przejście glitch"}  # fmt: skip
FX_GAP_MS = 2500  # between two transitions
FX_EDGE_MS = 1000  # no transition this close to the start or the end
SHAKE_MS = 420
SHAKE_MAX = 2


def fx_plan(
    seams: list[int],
    items: list[dict[str, Any]],
    length_ms: int | None,
    *,
    style: Style | None = None,
    chooser: Chooser | None = None,
    range_ms: tuple[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Transitions at the cuts (the recipe's kinds, spread evenly over the cuts, never two kinds
    in a row when there is a choice) and a shake on spoken numbers. Reel ms; the peak (the cut) is
    at ``start_ms + lead_ms``."""
    st = style or Style()
    ch = chooser or Chooser()
    end_ms = length_ms or (max(seams) + 2000 if seams else 0)
    out: list[dict[str, Any]] = []
    if st.transitions and st.transition_share > 0:
        ok = [s for s in sorted(set(seams)) if FX_EDGE_MS <= s <= end_ms - FX_EDGE_MS]
        if range_ms is not None:
            ok = [s for s in ok if range_ms[0] <= s < range_ms[1]]
        spaced: list[int] = []
        for s in ok:
            if not spaced or s - spaced[-1] >= FX_GAP_MS:
                spaced.append(s)
        n = min(len(spaced), max(1, round(len(spaced) * min(1.0, st.transition_share)))) if spaced else 0
        picked = [spaced[round(i * (len(spaced) - 1) / max(1, n - 1))] for i in range(n)] if n > 1 else spaced[:n]
        prev = ""
        for k, s in enumerate(dict.fromkeys(picked)):
            kind = ch.pick(f"fx:{k}", st.transitions, avoid=prev)
            prev = kind
            lead, tail = FX_TIMING[kind]
            direction = ch.pick(f"fx:dir:{k}", {"left": 2, "right": 1}) if kind == "whip" else "left"
            out.append({"kind": kind, "start_ms": max(0, s - lead), "end_ms": s + tail, "lead_ms": min(lead, s),
                        "strength": 1.0, "direction": direction, "note": f"{FX_NOTE[kind]} na cięciu"})  # fmt: skip
    if "numbers" in st.shake_on:
        n_shake = 0
        for it in items:
            if n_shake >= SHAKE_MAX or it["template"] not in ("big_number", "counter", "price_card"):
                continue
            at = int(it.get("at_ms", it["start_ms"]))
            if length_ms is not None and at + SHAKE_MS > length_ms - 150:
                continue
            if any(x["start_ms"] - 300 < at + SHAKE_MS and at < x["end_ms"] + 300 for x in out):
                continue
            out.append({"kind": "shake", "start_ms": at, "end_ms": at + SHAKE_MS, "lead_ms": 0, "strength": 0.8,
                        "direction": "left", "note": f"Wstrząs na {it.get('note') or 'liczbie'}"})  # fmt: skip
            n_shake += 1
    return sorted(out, key=lambda x: x["start_ms"])


def fingerprint(items: list[dict[str, Any]], moves: list[dict[str, Any]], st: Style) -> dict[str, Any]:
    """What this reel looks like, for the client's memory of recent reels (repeats are penalised)."""
    anims: dict[str, dict[str, int]] = {}
    for it in items:
        if "at_ms" in it and it["template"] in VARIANTS:
            counts = anims.setdefault(it["template"], {})
            counts[it["anim_in"]] = counts.get(it["anim_in"], 0) + 1
    cards = [it for it in items if it["template"] in ("price_card", "coin_badge")]
    return {
        "recipe": st.id,
        "anim_in": {t: max(c, key=lambda k: c[k]) for t, c in anims.items()},
        **({"card_side": "left" if cards[0]["x"] < 0.5 else "right"} if cards else {}),
        "moves": len(moves),
    }


def camera_plan(
    words: list[dict[str, Any]],
    items: list[dict[str, Any]],
    length_ms: int | None,
    *,
    style: Style | None = None,
    chooser: Chooser | None = None,
    layout: dict[str, Any] | None = None,
    range_ms: tuple[int, int] | None = None,
) -> list[dict[str, Any]]:
    """Camera moves (reel time): a slow push during the hook, then punch-ins that land on the
    strongest words: spoken numbers, warnings and moves, the moments the graphics plan picked.
    About one move per ``per_move_s`` s of the recipe, a still picture between them."""
    st = style or Style()
    ch = chooser or Chooser()
    length = length_ms if length_ms is not None else max((int(w["end_ms"]) for w in words), default=0)
    if length < 4000:
        return []
    target = (
        st.target if st.target != "chart" or (layout or {}).get("layout", "face_chart") == "face_chart" else ("speaker")
    )
    accents: list[tuple[int, int, int, str]] = []  # (priority, at, word end, why)
    if "numbers" in st.accents:
        accents += [(3, n.at_ms, n.end_ms, f"„{n.words}”") for n in spoken_numbers(words)]
    if "stamps" in st.accents:
        accents += [(2, int(w["start_ms"]), int(w["end_ms"]), f"„{w['text']}”") for w in words if stamp_for(w["text"])]
    if "graphics" in st.accents:
        accents += [
            (1, int(it["at_ms"]), int(it["at_ms"]) + 600, it.get("note") or it["template"])
            for it in items
            if "at_ms" in it
        ]
        for it in items:  # each place of a ranking is an accent ("9 Aster @1.2")
            if it["template"] == "ranking":
                for line in str(it["params"].get("entries", "")).splitlines():
                    if m := re.search(r"@(\d+(?:[.,]\d+)?)", line):
                        at = int(it["start_ms"]) + round(float(m.group(1).replace(",", ".")) * 1000)
                        accents.append((2, at, at + 600, f"pozycję {line.split('@')[0].strip()}"))
    if range_ms is not None:
        accents = [a for a in accents if range_ms[0] <= a[1] < range_ms[1]]
    moves: list[dict[str, Any]] = []
    if length >= 6000 and st.hook_push > 1 and (range_ms is None or range_ms[0] == 0):
        moves.append({"start_ms": 0, "end_ms": HOOK_MS, "zoom": st.hook_push, "ease_in_ms": HOOK_MS - 400,
                      "ease_out_ms": 400, "target": "speaker", "note": "Najazd na start (hook)"})  # fmt: skip
    span_ms = (range_ms[1] - range_ms[0]) if range_ms else length
    limit = len(moves) + max(1, round(span_ms / 1000 / st.per_move_s))
    for k, (_prio, at, end, why) in enumerate(sorted(accents, key=lambda a: (-a[0], a[1]))):
        start = max(0, at - st.ease_in_ms)  # fully in when the word starts
        longest = max(2600, st.ease_in_ms + st.ease_out_ms + 1000)
        stop = min(max(end + st.hold_ms, start + 1400), start + longest, length - 300)
        if stop - start < 900 or start > length - 1500 or (range_ms and stop > range_ms[1]):
            continue
        if _clash(moves, start, stop):
            continue
        zoom = round(st.punch + ch.jitter(f"punch:{k}", 0.04), 3) if st.punch > 1 else 0
        if zoom <= 1:
            break
        moves.append({"start_ms": start, "end_ms": stop, "zoom": zoom, "ease_in_ms": st.ease_in_ms,
                      "ease_out_ms": st.ease_out_ms, "target": target, "note": f"Zbliżenie na {why}"})  # fmt: skip
        if len(moves) >= limit:
            break
    return sorted(moves, key=lambda m: m["start_ms"])


def _clash(moves: list[dict[str, Any]], start: int, stop: int) -> bool:
    return any(
        abs(start - m["start_ms"]) < CAMERA_GAP_MS
        or (start < m["end_ms"] + CAMERA_REST_MS and m["start_ms"] < stop + CAMERA_REST_MS)
        for m in moves
    )


def fill_gap(
    words: list[dict[str, Any]],
    range_ms: tuple[int, int],
    max_still_ms: int,
    busy: list[int],
    *,
    style: Style | None = None,
) -> list[dict[str, Any]]:
    """Punch-ins that break a still stretch (``range_ms``, reel time) into parts shorter than
    ``max_still_ms``, landing on the longest words. ``busy``: picture changes already planned."""
    st = style or Style()
    a, b = range_ms
    punch = st.punch if st.punch > 1 else PUNCH_ZOOM
    events = sorted({a, b, *(t for t in busy if a < t < b)})
    moves: list[dict[str, Any]] = []
    for _ in range(20):
        gaps = [(x, y) for x, y in pairwise(events) if y - x > max_still_ms]
        if not gaps:
            break
        x, y = max(gaps, key=lambda g: g[1] - g[0])
        mid = (x + y) / 2
        inside = [w for w in words if x + 500 <= int(w["start_ms"]) <= y - 1200]
        if inside:
            w = min(inside, key=lambda w: abs(int(w["start_ms"]) - mid) - 120 * min(len(norm(w["text"])), 9))
            at, why = int(w["start_ms"]), f"„{w['text']}”"
        else:
            at, why = round(mid), "spokojny fragment"
        start = max(x, at - st.ease_in_ms)
        stop = min(y, start + max(1400, st.ease_in_ms + st.hold_ms + st.ease_out_ms))
        if stop - start < 900:
            break
        moves.append({"start_ms": start, "end_ms": stop, "zoom": punch, "ease_in_ms": st.ease_in_ms,
                      "ease_out_ms": st.ease_out_ms, "target": "speaker", "note": f"Ożywienie: {why}"})  # fmt: skip
        events = sorted({*events, start, stop})
    return moves
