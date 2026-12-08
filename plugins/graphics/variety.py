"""Seeded variety (ADR 0007 §7): the same reel and reroll always give the same choices.

Temperature 0 keeps the house style (the heaviest variant), 1 draws from the whole palette.
Recent reels of the client and the previous choice inside the reel make repeats less likely.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Mapping, Sequence

REPEAT_PENALTY = 0.2  # the same variant twice in a row
RECENT_PENALTY = 0.6  # per recent reel of the client that used it


class Chooser:
    def __init__(self, seed: str = "", temperature: float = 0.0) -> None:
        self.seed = seed
        self.temperature = min(1.0, max(0.0, float(temperature)))

    def rng(self, key: str) -> random.Random:
        digest = hashlib.sha256(f"{self.seed}|{key}".encode()).digest()
        return random.Random(int.from_bytes(digest[:8], "big"))  # noqa: S311 - not for security

    @property
    def free(self) -> bool:
        return self.temperature > 0.02

    def pick(
        self,
        key: str,
        weights: Mapping[str, float],
        *,
        avoid: str | None = None,
        recent: Sequence[str] = (),
    ) -> str:
        items = [(k, float(w)) for k, w in weights.items() if float(w) > 0]
        if not items:
            raise ValueError(f"empty palette: {key}")
        if not self.free or len(items) == 1:
            return max(items, key=lambda kw: kw[1])[0]  # first of the heaviest
        power = 1 / self.temperature - 1  # 1 -> uniform, 0.5 -> as weighted, lower -> sharper
        scored = []
        for k, w in items:
            s = w**power
            if k == avoid:
                s *= REPEAT_PENALTY
            s *= RECENT_PENALTY ** sum(1 for r in recent if r == k)
            scored.append((k, s))
        total = sum(s for _, s in scored)
        r = self.rng(key).random() * total
        for k, s in scored:
            r -= s
            if r <= 0:
                return k
        return scored[-1][0]

    def jitter(self, key: str, amount: float) -> float:
        """A deterministic offset in ``±amount × temperature``."""
        if not self.free:
            return 0.0
        return (self.rng(key).random() * 2 - 1) * amount * self.temperature
