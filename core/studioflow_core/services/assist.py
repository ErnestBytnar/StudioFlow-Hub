"""The assistant's AI request (ADR 0007 §4): prompt context, the LLM's flat answer schema and
its conversion to ReelOps@1. The core only assembles data and validates; the LLM is a plugin."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from studioflow_core.schemas import ReelOps
from studioflow_core.services.changes import clock

PROMPT = "reel-assist@1.md"
EST_OUTPUT_TOKENS = 1500

_ANCHOR = {"word": {"type": "integer"}, "phrase": {"type": "string"}, "occurrence": {"type": "integer"},
           "ms": {"type": "integer"}, "edge": {"type": "string", "enum": ["start", "end"]}}  # fmt: skip
_OP = {
    "type": "object",
    "required": ["op"],
    "properties": {
        "op": {"type": "string", "enum": ["add_graphic", "edit_graphic", "remove_graphic", "camera", "fx",
                                          "caption", "recipe"]},
        "template": {"type": "string"},
        "params": {"type": "array", "items": {"type": "object", "required": ["key", "value"],
                                              "properties": {"key": {"type": "string"}, "value": {"type": "string"}}}},
        **_ANCHOR,
        "duration_ms": {"type": "integer"},
        "x": {"type": "number"}, "y": {"type": "number"}, "w": {"type": "number"},
        "anim_in": {"type": "string"}, "anim_out": {"type": "string"},
        "target_id": {"type": "string"}, "target_template": {"type": "string"}, "nth": {"type": "integer"},
        "kind": {"type": "string"}, "zoom": {"type": "number"},
        "strength": {"type": "number"}, "direction": {"type": "string", "enum": ["left", "right"]},
        "camera_target": {"type": "string", "enum": ["speaker", "chart"]},
        "color": {"type": "string"}, "words": {"type": "integer"}, "emph": {"type": "boolean"},
        "decor": {"type": "string"},
        "recipe": {"type": "string"}, "note": {"type": "string"},
    },
}  # fmt: skip
# Flat on purpose: every provider (Gemini, Claude, Ollama) accepts it; the core turns it into ReelOps.
SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["ops", "summary"],
    "properties": {"ops": {"type": "array", "items": _OP}, "summary": {"type": "string"}},
}

DIRECTOR_RULES = """
Tryb reżysera: montażysta prosi o dopracowanie całej rolki. Ułóż komplet: grafiki na najmocniejszych
momentach (liczby, ceny, coiny, ostrzeżenia), zbliżenia kamery na akcentach, 1–3 błyski, wyróżnienia
kluczowych słów; przejścia (whip, zoom) tylko na cięciach z listy, bez efektu
na każdym cięciu; 1–2 przebitki (video_card albo split z `query`) przy tematach, które dobrze pokazać
obrazem, jeśli rolka ich jeszcze nie ma. Trzymaj rytm: mniej więcej jedna zmiana obrazu co 2–4 s,
nic w ostatniej sekundzie, nie dubluj grafik, które już są. Styl ma pasować do przepisu i klienta."""


def _value(v: str) -> str | int | float | bool:
    """A param value from the LLM (always a string in the flat schema) in its natural type."""
    t = v.strip()
    if t.lower() in ("true", "false"):
        return t.lower() == "true"
    if re.fullmatch(r"-?\d+", t):
        return int(t)
    if re.fullmatch(r"-?\d+[.,]\d+", t):
        return float(t.replace(",", "."))
    return v


def from_flat(data: dict[str, Any]) -> ReelOps:
    """The LLM's flat ops -> ReelOps@1 (validated; raises pydantic.ValidationError)."""
    ops = []
    for o in data.get("ops") or []:
        o = {k: v for k, v in o.items() if v is not None and v != ""}
        anchor = {k: o.pop(k) for k in list(o) if k in _ANCHOR}
        target = {k2: o.pop(k1) for k1, k2 in (("target_id", "id"), ("target_template", "template"), ("nth", "nth"))
                  if k1 in o}  # fmt: skip
        if "params" in o:
            o["params"] = {p["key"]: _value(str(p["value"])) for p in o["params"] if p.get("key")}
        if "camera_target" in o:
            o["target"] = o.pop("camera_target")
        kind = o.get("op")
        if kind in ("add_graphic", "camera", "fx", "caption", "edit_graphic") and anchor:
            o["at"] = anchor
        if kind in ("edit_graphic", "remove_graphic"):
            o["target"] = target
        if kind == "caption" and "decor" in o and "emph" not in o:
            o["emph"] = None  # only the decoration changes
        if kind != "add_graphic":
            o.pop("note", None)
        ops.append(o)
    return ReelOps.model_validate({"ops": ops, "summary": str(data.get("summary") or "")[:300]})


def catalog_text(catalog: dict[str, Any]) -> str:
    lines = []
    for t in catalog.get("templates", []):
        params = []
        for p in t["params"]:
            if p.get("options"):
                params.append(f"{p['key']} ({p['label']}: {'/'.join(p['options'])})")
            elif p["kind"] == "number":
                params.append(f"{p['key']} ({p['label']}: liczba {p.get('min', '')}–{p.get('max', '')})")
            else:
                params.append(f"{p['key']} ({p['label']}: {p['kind']})")
        clip = (
            " Przebitka: dodaj bez klipu, z polem query; Hub pokaże ją jako propozycję czekającą na klip."
            if t.get("clip")
            else ""
        )
        lines.append(f"- {t['id']}: {t['name']}. {t['hint']} Czas {t['duration_ms']} ms. Pola: {', '.join(params)}"
                     f".{clip}")  # fmt: skip
    return "\n".join(lines)


def words_text(captions: list[dict[str, Any]]) -> str:
    lines, n = [], 0
    for c in captions:
        parts = []
        for w in c.get("words", []):
            parts.append(f"[{n}]{w['text']}")
            n += 1
        if parts:
            lines.append(f"{clock(int(c['start_ms']))} {' '.join(parts)}")
    return "\n".join(lines)


def render(
    template: Path,
    *,
    catalog: dict[str, Any],
    recipes: dict[str, dict[str, Any]],
    client: str,
    layout: str,
    length_ms: int,
    captions: list[dict[str, Any]],
    graphics: list[dict[str, Any]],
    camera: list[dict[str, Any]],
    command: str,
    fx: list[dict[str, Any]] | None = None,
    seams: list[int] | None = None,
    playhead_ms: int | None,
    director: bool,
) -> dict[str, str]:
    """``{"system", "user"}`` for llm.structured@1: the fixed context first (prompt caching)."""
    names = {t["id"]: t["name"] for t in catalog.get("templates", [])}
    gfx = []
    for g in graphics:
        state = " [propozycja]" if not g.get("approved", True) else ""
        params = json.dumps(g.get("params") or {}, ensure_ascii=False)
        gfx.append(f"- id {g['id']}: {g['template']} ({names.get(g['template'], '')}) "
                   f"{clock(g['start_ms'])}–{clock(g['end_ms'])}{state} {params}")  # fmt: skip
    cams = [f"- {clock(c['start_ms'])}–{clock(c['end_ms'])} zoom {c.get('zoom')} na {c.get('target', 'speaker')}"
            for c in camera]  # fmt: skip
    rec = [f"- {r['id']}: {r['name']}. {r.get('description', '')}" for r in recipes.values()]
    effects = [f"- {clock(x['start_ms'] + x.get('lead_ms', 0))} {x['kind']}" for x in fx or []]
    values = {
        "catalog": catalog_text(catalog),
        "recipes": "\n".join(rec) or "(brak)",
        "client": client or "(nieznany)",
        "anim_in": ", ".join(catalog.get("anim_in", [])),
        "anim_out": ", ".join(catalog.get("anim_out", [])),
        "mode_rules": DIRECTOR_RULES if director else "",
        "playhead": clock(playhead_ms) if playhead_ms is not None else "nieznane",
        "length": clock(length_ms),
        "layout": layout,
        "words": words_text(captions) or "(brak słów)",
        "graphics": "\n".join(gfx) or "(brak)",
        "camera": "\n".join(cams) or "(brak)",
        "fx": "\n".join(effects) or "(brak)",
        "seams": ", ".join(clock(s) for s in seams or []) or "(brak cięć: rolka z jednego kawałka)",
        "command": command.strip(),
    }
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    system, _, user = text.partition("## USER")
    return {"system": system.replace("## SYSTEM", "", 1).strip(), "user": user.strip()}


def estimate_tokens(prompt: dict[str, str]) -> int:
    return round((len(prompt["system"]) + len(prompt["user"])) / 3.2)
