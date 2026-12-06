"""Caption chunking (with Polish typography) and animated ASS generation.

Times are integer milliseconds (exact rational time with rate 1000). Words are
``{"text", "start_ms", "end_ms"}``; chunks are ``{"id", "start_ms", "end_ms", "words"}``.
"""

from __future__ import annotations

import re
from typing import Any

# One-letter Polish conjunctions/prepositions must not end a line (typography rule).
SINGLE_LETTER = {"a", "i", "o", "u", "w", "z"}
_TRAILING_PUNCT = re.compile(r"[.,;:…]+$")

DEFAULT_STYLE: dict[str, Any] = {
    "font": "Arial Black",
    "size": 78,
    "color": "#FFFFFF",
    "highlight": "#FFD400",
    "outline": 7,
    "outline_color": "#000000",
    "shadow": 0,
    "position": 0.40,  # vertical centre of the caption, fraction of output height
    "uppercase": True,
    "punctuation": False,
    "animation": "pop_highlight",  # none | pop | highlight | pop_highlight | reveal
    "max_chars": 16,
    "max_words": 3,
    "lines": 1,
}


def style_with_defaults(style: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_STYLE)
    merged.update({k: v for k, v in (style or {}).items() if v is not None})
    return merged


def is_single_letter(word: str) -> bool:
    return word.strip(".,;:!?…\"'()").lower() in SINGLE_LETTER


def _text_len(words: list[dict[str, Any]]) -> int:
    return sum(len(w["text"]) for w in words) + max(0, len(words) - 1)


def build_chunks(
    words: list[dict[str, Any]], style: dict[str, Any] | None = None, max_gap_ms: int = 700
) -> list[dict[str, Any]]:
    st = style_with_defaults(style)
    lines = max(1, int(st["lines"]))
    max_chars = int(st["max_chars"]) * lines
    max_words = int(st["max_words"]) * lines
    groups: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for w in words:
        if not w.get("text", "").strip():
            continue
        if cur:
            prev = cur[-1]
            gap = int(w["start_ms"]) - int(prev["end_ms"])
            if (
                gap > max_gap_ms
                or prev["text"][-1:] in ".?!"
                or len(cur) >= max_words
                or _text_len([*cur, w]) > max_chars
            ):
                groups.append(cur)
                cur = []
        cur.append({"text": w["text"].strip(), "start_ms": int(w["start_ms"]), "end_ms": int(w["end_ms"])})
    if cur:
        groups.append(cur)

    # Typography: a chunk (= a line on screen) must not end with a one-letter word.
    for i in range(len(groups) - 1):
        while len(groups[i]) > 1 and is_single_letter(groups[i][-1]["text"]):
            groups[i + 1].insert(0, groups[i].pop())

    chunks = []
    for i, g in enumerate(groups):
        chunks.append({"id": f"c{i + 1}", "start_ms": g[0]["start_ms"], "end_ms": g[-1]["end_ms"], "words": g})
    return retime(chunks)


def retime(chunks: list[dict[str, Any]], bridge_ms: int = 400, min_ms: int = 300) -> list[dict[str, Any]]:
    """Close small gaps between chunks (no flicker) and enforce a minimal duration."""
    for i, c in enumerate(chunks):
        c["start_ms"] = int(c["words"][0]["start_ms"]) if c["words"] else int(c["start_ms"])
        c["end_ms"] = max(int(c["end_ms"]), c["start_ms"] + min_ms)
        if i + 1 < len(chunks):
            nxt = int(chunks[i + 1]["words"][0]["start_ms"]) if chunks[i + 1]["words"] else chunks[i + 1]["start_ms"]
            if 0 <= nxt - c["end_ms"] <= bridge_ms:
                c["end_ms"] = nxt
            c["end_ms"] = min(c["end_ms"], max(nxt, c["start_ms"] + 1))
    return chunks


def display_word(text: str, st: dict[str, Any]) -> str:
    if not st["punctuation"]:
        text = _TRAILING_PUNCT.sub("", text)
    if st["uppercase"]:
        text = text.upper()
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def split_lines(words: list[str], lines: int) -> list[list[int]]:
    """Indices of words per line; balanced, no one-letter word at a line end."""
    n = len(words)
    if lines < 2 or n < 2:
        return [list(range(n))]
    best, best_cost = 1, None
    for k in range(1, n):
        if is_single_letter(words[k - 1]):
            continue
        a = sum(len(w) for w in words[:k]) + k - 1
        b = sum(len(w) for w in words[k:]) + n - k - 1
        cost = abs(a - b)
        if best_cost is None or cost < best_cost:
            best, best_cost = k, cost
    if best_cost is None:
        return [list(range(n))]
    return [list(range(best)), list(range(best, n))]


def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    h = hex_rgb.lstrip("#")
    if len(h) != 6:
        h = "FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ass_time(ms: int) -> str:
    cs = round(max(0, ms) / 10)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def to_ass(chunks: list[dict[str, Any]], style: dict[str, Any] | None, width: int, height: int) -> str:
    st = style_with_defaults(style)
    base, hl = ass_color(st["color"]), ass_color(st["highlight"])
    outline_c = ass_color(st["outline_color"])
    header = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {width}\nPlayResY: {height}\nYCbCr Matrix: TV.709\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        f"Style: SF,{st['font']},{int(st['size'])},{base},{base},{outline_c},&H80000000,-1,0,0,0,100,100,0,0,1,"
        f"{float(st['outline']):g},{float(st['shadow']):g},5,20,20,20,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    anim = st["animation"]
    pop = anim in ("pop", "pop_highlight")
    per_word = anim in ("highlight", "pop_highlight", "reveal")
    pos = f"\\pos({width // 2},{round(height * float(st['position']))})"
    lines_n = max(1, int(st["lines"]))
    events: list[str] = []
    for c in chunks:
        words = [display_word(w["text"], st) for w in c["words"]]
        if not words:
            continue
        layout = split_lines(words, lines_n)
        n = len(words)
        steps = range(n) if per_word else [None]
        for k in steps:
            if k is None:
                t0, t1 = c["start_ms"], c["end_ms"]
            else:
                t0 = c["start_ms"] if k == 0 else int(c["words"][k]["start_ms"])
                t1 = int(c["words"][k + 1]["start_ms"]) if k + 1 < n else c["end_ms"]
                t1 = min(max(t1, t0), c["end_ms"])
            if t1 <= t0:
                continue
            first = k is None or k == 0
            parts_lines = []
            for idxs in layout:
                parts = []
                for i in idxs:
                    active = k is not None and i == k and anim != "reveal"
                    hidden = anim == "reveal" and k is not None and i > k
                    color = hl if active else base
                    scale = 112 if active else 100
                    tags = f"\\c{color}\\alpha&H{'FF' if hidden else '00'}&"
                    if pop and first:
                        tags += (
                            f"\\fscx70\\fscy70\\t(0,80,\\fscx{scale + 8}\\fscy{scale + 8})"
                            f"\\t(80,150,\\fscx{scale}\\fscy{scale})"
                        )
                    else:
                        tags += f"\\fscx{scale}\\fscy{scale}"
                    parts.append(f"{{{tags}}}{words[i]}")
                parts_lines.append(" ".join(parts))
            text = "{" + pos + "}" + "\\N".join(parts_lines)
            events.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},SF,,0,0,0,,{text}")
    return header + "\n".join(events) + "\n"
