"""Reel audio: voice clean-up and two-pass loudness normalisation (EBU R128 ``loudnorm``)."""

from __future__ import annotations

import json
import math
from typing import Any

TRUE_PEAK = -1.0  # dBTP ceiling (platforms re-encode; -1 leaves headroom for that)
# Wide loudness-range target so the second pass stays linear (one gain, no pumping) for speech.
LRA = 18.0
MEASURED_KEYS = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")


def voice_filters(voice: bool) -> list[str]:
    """Camera/stream voice clean-up: rumble below 80 Hz out, gentle compression to even it."""
    if not voice:
        return []
    return ["highpass=f=80", "acompressor=threshold=-24dB:ratio=3:attack=10:release=150:makeup=2"]


def measure_filter(target: float) -> str:
    return f"loudnorm=I={target:g}:TP={TRUE_PEAK:g}:LRA={LRA:g}:print_format=json"


def normalize_filters(target: float, measured: dict[str, float]) -> list[str]:
    """Second pass with the measured values (linear gain when possible), back to 48 kHz."""
    m = measured
    return [
        f"loudnorm=I={target:g}:TP={TRUE_PEAK:g}:LRA={LRA:g}:measured_I={m['input_i']:.2f}"
        f":measured_TP={m['input_tp']:.2f}:measured_LRA={m['input_lra']:.2f}"
        f":measured_thresh={m['input_thresh']:.2f}:offset={m['target_offset']:.2f}:linear=true",
        "aresample=48000",
    ]


def parse_report(lines: list[str]) -> dict[str, float] | None:
    """The JSON block ``loudnorm`` prints at the end; None for silence or a missing report."""
    start = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].strip() == "{"), None)
    if start is None:
        return None
    end = next((i for i in range(start, len(lines)) if lines[i].strip() == "}"), None)
    if end is None:
        return None
    try:
        data: dict[str, Any] = json.loads("\n".join(lines[start : end + 1]))
        values = {k: float(data[k]) for k in MEASURED_KEYS}
    except (KeyError, ValueError):
        return None
    if not all(math.isfinite(v) for v in values.values()):
        return None  # silence: -inf, nothing to normalise
    return values
