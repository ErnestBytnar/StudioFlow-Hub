"""Caption chunking with Polish typography (drawing is done by the motion engine).

Times are integer milliseconds (exact rational time with rate 1000). Words are
``{"text", "start_ms", "end_ms"}``; chunks are ``{"id", "start_ms", "end_ms", "words"}``.
"""

from __future__ import annotations

from typing import Any

# One-letter Polish conjunctions/prepositions must not end a line (typography rule).
SINGLE_LETTER = {"a", "i", "o", "u", "w", "z"}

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
