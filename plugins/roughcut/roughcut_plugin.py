"""sf.roughcut: cut plan for raw talking-head footage (silences, fillers, retakes)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import roughcut
from studioflow_sdk import Context, Plugin, PluginError, capability


class RoughCutPlugin(Plugin):
    @capability("roughcut.plan@1")
    def plan(
        self,
        ctx: Context,
        transcript_path: str,
        max_pause_ms: int = 220,
        retakes: bool = True,
    ) -> dict[str, Any]:
        """``keep``: source ranges to keep, in order; ``removed``: what was cut and why (for review)."""
        data = json.loads(Path(transcript_path).read_text(encoding="utf-8"))
        words = data.get("words") or []
        if not words:
            raise PluginError("Transkrypt nie ma słów", code="no_words")
        st = roughcut.Settings(max_pause_ms=int(max_pause_ms), retake_window=3 if retakes else 0)
        duration = int(data.get("duration_ms") or max(int(w["end_ms"]) for w in words))
        p = roughcut.plan(words, duration, st)
        kept = sum(b - a for a, b in p.keep)
        ctx.log(f"Rough cut: zostaje {kept / 1000:.1f} s z {duration / 1000:.1f} s, {len(p.keep)} części")
        return {
            "keep": [[a, b] for a, b in p.keep],
            "removed": p.removed,
            "source_ms": duration,
            "kept_ms": kept,
        }
