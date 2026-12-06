"""Exact (rational) time helpers. Never use floats for editorial time.

``RTime`` is serialised as ``{"value": int, "rate": int}`` (same shape as OTIO RationalTime
with integer values). ASR returns float seconds; convert them once, at the plugin
boundary, with :func:`from_seconds`.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

MS = 1000


@dataclass(frozen=True, slots=True)
class RTime:
    value: int
    rate: int

    @property
    def seconds(self) -> Fraction:
        return Fraction(self.value, self.rate)

    def to_rate(self, rate: int | Fraction) -> RTime:
        """Rescale to an integer frame count at ``rate`` (rounded to the nearest frame)."""
        frames = round(self.seconds * Fraction(rate))
        r = Fraction(rate)
        if r.denominator != 1:
            raise ValueError("use frames_at() for non-integer rates")
        return RTime(int(frames), int(r))

    def to_json(self) -> dict[str, int]:
        return {"value": self.value, "rate": self.rate}

    @staticmethod
    def from_json(data: dict[str, Any]) -> RTime:
        return RTime(int(data["value"]), int(data["rate"]))


def from_seconds(seconds: float, rate: int = MS) -> RTime:
    """Convert float seconds (ASR boundary only) to rational time, default in milliseconds."""
    return RTime(round(Fraction(str(seconds)) * rate), rate)


def parse_fps(text: str) -> Fraction:
    """Parse ffprobe-style ``30000/1001`` or ``25`` into an exact Fraction."""
    text = str(text).strip()
    if "/" in text:
        num, den = text.split("/", 1)
        return Fraction(int(num), int(den)) if int(den) else Fraction(0)
    return Fraction(text)


def frames_at(t: RTime, fps: Fraction) -> int:
    """Nearest whole frame index of ``t`` at ``fps`` (works for 29.97 etc.)."""
    return round(t.seconds * fps)


def frame_to_seconds(frame: int, fps: Fraction) -> Fraction:
    return Fraction(frame) / fps


def parse_clock(text: str) -> Fraction:
    """Parse a user-entered ``h:mm:ss(.fff)``, ``mm:ss`` or ``ss`` into exact seconds."""
    text = text.strip().replace(",", ".")
    if not text:
        raise ValueError("empty time")
    parts = text.split(":")
    if len(parts) > 3:
        raise ValueError(f"invalid time: {text}")
    total = Fraction(0)
    for part in parts:
        if not part or part.startswith("-"):
            raise ValueError(f"invalid time: {text}")
        total = total * 60 + Fraction(part)
    return total


def format_clock(seconds: Fraction) -> str:
    """``h:mm:ss.mmm`` (or ``m:ss.mmm``) for logs, UI and ffmpeg arguments."""
    ms = round(seconds * 1000)
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h}:{m:02d}:{s:02d}.{ms:03d}" if h else f"{m}:{s:02d}.{ms:03d}"
