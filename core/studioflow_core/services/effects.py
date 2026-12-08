"""Effect recipes (``effects/*.yaml``, ADR 0007 §9): data for the graphics director.

The core only loads them and passes the chosen one on; what they mean is up to the plugin.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from studioflow_core.schemas import EffectOut


def load_effects(directory: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for f in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        if data.get("id") != f.stem or not data.get("name"):
            raise ValueError(f"{f.name}: id must match the file name and name is required")
        out[f.stem] = data
    return out


def effects_out(effects: dict[str, dict[str, Any]]) -> list[EffectOut]:
    items = [
        EffectOut(
            id=e["id"],
            name=e["name"],
            icon=str(e.get("icon") or ""),
            description=str(e.get("description") or ""),
            temperature_min=float(e.get("temperature_min") or 0),
            order=int(e.get("order") or 100),
        )
        for e in effects.values()
    ]
    return sorted(items, key=lambda e: (e.order, e.name))
