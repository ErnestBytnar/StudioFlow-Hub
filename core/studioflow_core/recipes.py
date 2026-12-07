"""Recipes: YAML DAGs of capability calls (``recipes/*.yaml``). v1 runs steps sequentially."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Step:
    id: str
    capability: str
    inputs: dict[str, Any]
    settings: dict[str, Any] = field(default_factory=dict)
    title: str = ""
    weight: float = 1.0
    when: str | None = None  # "$params.x" truthy -> run
    optional: bool = False  # a failure is logged and the step result is {"error": message}; the job goes on


@dataclass(frozen=True)
class Recipe:
    id: str
    title: str
    steps: tuple[Step, ...]


def load_recipes(directory: Path) -> dict[str, Recipe]:
    out: dict[str, Recipe] = {}
    for f in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(f.read_text(encoding="utf-8"))
        steps = tuple(
            Step(
                id=s["id"],
                capability=s["capability"],
                inputs=s.get("inputs", {}),
                settings=s.get("settings", {}),
                title=s.get("title", s["id"]),
                weight=float(s.get("weight", 1.0)),
                when=s.get("when"),
                optional=bool(s.get("optional", False)),
            )
            for s in data["steps"]
        )
        ids = [s.id for s in steps]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{f.name}: duplicate step ids")
        out[data["id"]] = Recipe(id=data["id"], title=data.get("title", data["id"]), steps=steps)
    return out


def resolve_refs(value: Any, scope: dict[str, Any]) -> Any:
    """Replace ``$params.a.b`` / ``$steps.id.key`` strings with values from ``scope``.

    ``$a|$b`` takes the first reference that is not ``None`` (e.g. captions from YouTube, else ASR).
    A missing reference (also of a skipped step) resolves to ``None``.
    """
    if isinstance(value, dict):
        return {k: resolve_refs(v, scope) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_refs(v, scope) for v in value]
    if isinstance(value, str) and value.startswith("$") and "|$" in value:
        for alt in value.split("|"):
            found = resolve_refs(alt.strip(), scope)
            if found is not None:
                return found
        return None
    if isinstance(value, str) and value.startswith("$"):
        cur: Any = scope
        for part in value[1:].split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                return None
        return cur
    return value
