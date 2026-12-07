"""Source time <-> reel time for a rough cut (pure functions, integer milliseconds).

A reel plays source pieces back to back. Piece boundaries are snapped to frames and the
reel time of each piece is derived from whole frames, the same way the OTIO document is
built (``studioflow_sdk.reel_otio.segment_frames``), so captions and graphics stay on the
frame they belong to however many cuts there are.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any


@dataclass(frozen=True, slots=True)
class Piece:
    src_in: int  # ms, frame-snapped
    src_out: int
    reel_in: int  # ms where the piece starts in the reel


def _frame(ms: int, fps: Fraction) -> int:
    return round(Fraction(ms, 1000) * fps)


def _ms(frame: int, fps: Fraction) -> int:
    return round(Fraction(frame) / fps * 1000)


def snap(ranges: list[tuple[int, int]] | list[list[int]], fps: Fraction) -> list[list[int]]:
    """Frame-snapped, sorted, merged ranges (ms); empty ones dropped."""
    frames = sorted((_frame(int(a), fps), _frame(int(b), fps)) for a, b in ranges)
    out: list[list[int]] = []
    for fa, fb in frames:
        if fb <= fa:
            continue
        if out and fa <= out[-1][1]:
            out[-1][1] = max(out[-1][1], fb)
        else:
            out.append([fa, fb])
    return [[_ms(a, fps), _ms(b, fps)] for a, b in out]


def pieces(ranges: list[list[int]], fps: Fraction) -> list[Piece]:
    out: list[Piece] = []
    reel_frames = 0
    for a, b in ranges:
        fa, fb = _frame(a, fps), _frame(b, fps)
        if fb <= fa:
            continue
        out.append(Piece(a, b, _ms(reel_frames, fps)))
        reel_frames += fb - fa
    return out


def length(ps: list[Piece], fps: Fraction) -> int:
    return _ms(sum(_frame(p.src_out, fps) - _frame(p.src_in, fps) for p in ps), fps)


def to_reel(src_ms: int, ps: list[Piece]) -> int | None:
    """Reel time of a source moment, None when it was cut out."""
    for p in ps:
        if p.src_in <= src_ms < p.src_out:
            return p.reel_in + src_ms - p.src_in
    return None


def to_source(reel_ms: int, ps: list[Piece]) -> int:
    """Source time of a reel moment (clamped to the last piece)."""
    for p in reversed(ps):
        if reel_ms >= p.reel_in:
            return min(p.src_out - 1, p.src_in + reel_ms - p.reel_in)
    return ps[0].src_in if ps else reel_ms


def seam(a: int, b: int, ps: list[Piece]) -> int | None:
    """Reel time of the cut where source span a..b was taken out (None when it was kept)."""
    if not ps or to_reel((a + b) // 2, ps) is not None:
        return None
    for p in ps:
        if p.src_in >= (a + b) // 2:
            return p.reel_in
    last = ps[-1]
    return last.reel_in + last.src_out - last.src_in


def map_span(a: int, b: int, ps: list[Piece]) -> tuple[int, int] | None:
    """Reel span covering what is left of source span a..b (None when all of it was cut)."""
    starts = [max(a, p.src_in) for p in ps if p.src_in < b and p.src_out > a]
    ends = [min(b, p.src_out) for p in ps if p.src_in < b and p.src_out > a]
    if not starts:
        return None
    ra, rb = to_reel(starts[0], ps), to_reel(ends[-1] - 1, ps)
    assert ra is not None and rb is not None
    return ra, rb + 1


def map_words(words: list[dict[str, Any]], src_offset: int, ps: list[Piece]) -> list[dict[str, Any]]:
    """Transcript words (time since ``src_offset`` in the source) -> reel time; a word whose
    middle was cut out is dropped (a cut filler or retake)."""
    out = []
    for w in words:
        a, b = int(w["start_ms"]) + src_offset, int(w["end_ms"]) + src_offset
        if to_reel((a + b) // 2, ps) is None:
            continue
        span = map_span(a, b, ps)
        if span:
            out.append({**w, "start_ms": span[0], "end_ms": max(span[1], span[0] + 1)})
    return out


def remap_captions(captions: list[dict[str, Any]], old: list[Piece], new: list[Piece]) -> list[dict[str, Any]]:
    """Captions in the old reel time -> new reel time (manual edits are kept)."""
    out = []
    for c in captions:
        words = []
        for w in c["words"]:
            a, b = to_source(int(w["start_ms"]), old), to_source(max(int(w["end_ms"]) - 1, int(w["start_ms"])), old) + 1
            if to_reel((a + b) // 2, new) is None:
                continue
            span = map_span(a, b, new)
            if span:
                words.append({**w, "start_ms": span[0], "end_ms": max(span[1], span[0] + 1)})
        if words:
            out.append({**c, "words": words, "start_ms": words[0]["start_ms"], "end_ms": words[-1]["end_ms"]})
    return out


def remap_graphics(items: list[dict[str, Any]], old: list[Piece], new: list[Piece]) -> list[dict[str, Any]]:
    """Graphics in the old reel time -> new reel time; a graphic whose moment was cut out
    keeps its length and starts where the reel continues."""
    out = []
    total = new[-1].reel_in + new[-1].src_out - new[-1].src_in if new else 0
    for g in items:
        dur = int(g["end_ms"]) - int(g["start_ms"])
        src = to_source(int(g["start_ms"]), old)
        start = to_reel(src, new)
        if start is None:
            later = [p.reel_in for p in new if p.src_in >= src]
            start = later[0] if later else max(0, total - dur)
        out.append({**g, "start_ms": start, "end_ms": min(total, start + dur) if total else start + dur})
    return [g for g in out if g["end_ms"] > g["start_ms"]]
