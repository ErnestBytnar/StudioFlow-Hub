"""Rough cut of a talking-head recording from word timings (deterministic, no AI).

Removes silences (pauses longer than ``max_pause_ms`` are tightened), filler sounds ("yyy",
"eee", "hmm") and retakes: when a sentence is said again shortly after (a false start or a
second take), only the later take stays. Times are integer milliseconds of the source file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

FILLER = re.compile(r"^(y+|e+|ee+h*|eh+|em+|ym+|m+|hm+|mhm|uh+m*|um+|ah+|yy+m*|eem+)$")
SENTENCE_END = re.compile(r"[.!?…]$")


def norm(text: str) -> str:
    return re.sub(r"[^\w]", "", text.lower())


@dataclass
class Settings:
    max_pause_ms: int = 220  # pauses up to this stay; longer ones are cut down to it
    pad_ms: int = 70  # kept before the first and after the last word of a part
    sentence_gap_ms: int = 900  # a longer pause also ends a sentence
    retake_window: int = 3  # look this many sentences ahead for a second take
    retake_ratio: float = 0.6  # word similarity of a retake


@dataclass
class Plan:
    keep: list[tuple[int, int]] = field(default_factory=list)
    removed: list[dict[str, Any]] = field(default_factory=list)


def sentences(words: list[dict[str, Any]], st: Settings) -> list[list[int]]:
    """Word indices per sentence: punctuation or a long pause ends one."""
    out: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        if cur and int(w["start_ms"]) - int(words[cur[-1]]["end_ms"]) > st.sentence_gap_ms:
            out.append(cur)
            cur = []
        cur.append(i)
        if SENTENCE_END.search(w["text"].strip()):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _tokens(words: list[dict[str, Any]], idx: list[int]) -> list[str]:
    return [t for i in idx if (t := norm(words[i]["text"])) and not FILLER.match(t)]


def retakes(words: list[dict[str, Any]], sents: list[list[int]], st: Settings) -> set[int]:
    """Sentences said again a moment later (the earlier take is dropped)."""
    drop: set[int] = set()
    for a in range(len(sents)):
        ta = _tokens(words, sents[a])
        if len(ta) < 2:
            continue
        for b in range(a + 1, min(len(sents), a + 1 + st.retake_window)):
            tb = _tokens(words, sents[b])
            if len(tb) < 2:
                continue
            # A false start matches the beginning of the next take; a full retake matches all of it.
            head = tb[: len(ta) + 2]
            if SequenceMatcher(None, ta, head, autojunk=False).ratio() >= st.retake_ratio and ta[0] == tb[0]:
                drop.add(a)
                break
    return drop


def plan(words: list[dict[str, Any]], duration_ms: int, settings: Settings | None = None) -> Plan:
    st = settings or Settings()
    words = [w for w in words if str(w.get("text", "")).strip()]
    out = Plan()
    sents = sentences(words, st)
    dropped_sents = retakes(words, sents, st)
    keep_words: list[dict[str, Any]] = []
    for si, idx in enumerate(sents):
        if si in dropped_sents:
            w0, w1 = words[idx[0]], words[idx[-1]]
            out.removed.append({
                "start_ms": int(w0["start_ms"]), "end_ms": int(w1["end_ms"]), "reason": "retake",
                "text": " ".join(words[i]["text"] for i in idx),
            })  # fmt: skip
            continue
        for i in idx:
            w = words[i]
            if FILLER.match(norm(w["text"])):
                out.removed.append({"start_ms": int(w["start_ms"]), "end_ms": int(w["end_ms"]), "reason": "filler",
                                    "text": w["text"]})  # fmt: skip
            else:
                keep_words.append(w)

    # Parts: words closer than max_pause stay together; the rest of each pause is cut.
    parts: list[list[int]] = []
    for w in keep_words:
        a, b = int(w["start_ms"]), int(w["end_ms"])
        if parts and a - parts[-1][1] <= st.max_pause_ms:
            parts[-1][1] = max(parts[-1][1], b)
        else:
            parts.append([a, b])
    keep: list[tuple[int, int]] = []
    for a, b in parts:
        a, b = max(0, a - st.pad_ms), min(duration_ms, b + st.pad_ms)
        if keep and a <= keep[-1][1]:
            keep[-1] = (keep[-1][0], max(keep[-1][1], b))
        else:
            keep.append((a, b))
    out.keep = keep  # every kept part holds a real word, however short ("To")

    # Pauses longer than max_pause (what is cut between kept parts, apart from fillers/retakes).
    edges = [0, *[x for part in out.keep for x in part], duration_ms]
    for a, b in zip(edges[0::2], edges[1::2], strict=False):
        if b - a > 0 and not any(r["start_ms"] >= a and r["end_ms"] <= b for r in out.removed):
            out.removed.append({"start_ms": a, "end_ms": b, "reason": "silence", "text": ""})
    out.removed.sort(key=lambda r: r["start_ms"])
    return out
