"""Animation presets for graphics on a reel.

The same math lives in the UI preview (apps/desktop/src/lib/anim.ts); keep both in sync
(shared test vectors in tests/test_anim.py and src/lib/anim.test.ts).
"""

from __future__ import annotations

from dataclasses import dataclass

IN_MS = 350
OUT_MS = 250
DRAW_MS = 1400
SLIDE_UP = 0.12  # fraction of the output height
SLIDE_LEFT = 0.25  # fraction of the output width

ANIM_IN = ("none", "fade", "pop", "slide_up", "slide_left", "draw")
ANIM_OUT = ("none", "fade", "pop")


@dataclass(frozen=True)
class State:
    scale: float = 1.0
    dx: float = 0.0  # fraction of output width
    dy: float = 0.0  # fraction of output height
    alpha: float = 1.0
    reveal: float = 1.0  # 0..1 of the reveal layer (charts), left to right


def _clamp(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease_in_out(x: float) -> float:
    return x * x * (3 - 2 * x)


def ease_out_cubic(x: float) -> float:
    return 1 - (1 - x) ** 3


def ease_out_back(x: float) -> float:
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def state(t_ms: float, dur_ms: float, anim_in: str, anim_out: str) -> State:
    """Transform of a graphic ``t_ms`` after its start (duration ``dur_ms``)."""
    in_len = min(IN_MS, dur_ms / 2)
    out_len = min(OUT_MS, dur_ms / 2)
    p = _clamp(t_ms / in_len) if in_len > 0 else 1.0
    q = _clamp((dur_ms - t_ms) / out_len) if out_len > 0 else 1.0
    scale, dx, dy, alpha, reveal = 1.0, 0.0, 0.0, 1.0, 1.0
    if anim_in == "fade":
        alpha *= ease_in_out(p)
    elif anim_in == "pop":
        scale *= ease_out_back(p)
        alpha *= min(1.0, p * 4)
    elif anim_in == "slide_up":
        dy += (1 - ease_out_cubic(p)) * SLIDE_UP
        alpha *= ease_in_out(p)
    elif anim_in == "slide_left":
        dx += (1 - ease_out_cubic(p)) * SLIDE_LEFT
        alpha *= ease_in_out(p)
    elif anim_in == "draw":
        draw_len = min(DRAW_MS, dur_ms * 0.7)
        reveal = ease_in_out(_clamp(t_ms / draw_len)) if draw_len > 0 else 1.0
        alpha *= _clamp(t_ms / 200)
    if anim_out == "fade":
        alpha *= ease_in_out(q)
    elif anim_out == "pop":
        scale *= ease_out_cubic(q)
        alpha *= q
    return State(scale=max(scale, 0.0), dx=dx, dy=dy, alpha=_clamp(alpha), reveal=_clamp(reveal))
