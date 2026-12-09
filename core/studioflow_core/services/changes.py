"""Applying ReelOps@1 (ADR 0007 §1): pure functions over the reel's layers, no I/O.

Every op becomes a proposal (``approved: False``) tagged with the change set's id. The set
remembers what it touched (the item before, or None for a new one), so it can be approved,
rejected or undone as a whole. Times are reel ms; anchors are resolved against the reel's
words, which are the caption words (already in reel time, also after a rough cut)."""

from __future__ import annotations

import copy
import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any

from studioflow_core.schemas import (
    Anchor,
    OpAddGraphic,
    OpCamera,
    OpCaption,
    OpEditGraphic,
    OpFx,
    OpRecipe,
    OpRemoveGraphic,
    OpTarget,
    ReelOps,
)

LEAD_MS = 120  # a graphic on a word is fully in when the word starts
TAIL_MS = 150
PUNCH = {"zoom": 1.18, "ease_in_ms": 260, "ease_out_ms": 420, "duration_ms": 1600}
PUSH = {"zoom": 1.08, "ease_out_ms": 400, "duration_ms": 2400}
KINDS = ("graphics", "camera", "captions", "fx")
# Picture effects (ADR 0007 §3): (lead to the peak, tail after it) in ms, as in lib/fx.ts.
FX_TIMING = {"whip": (200, 240), "zoom": (240, 280), "glitch": (80, 200), "shake": (0, 420)}
FX_NAMES = {"whip": "Przejście whip", "zoom": "Przejście zoom", "glitch": "Glitch", "shake": "Wstrząs"}
SEAM_SNAP_MS = 1500  # a transition goes on the nearest cut this close
GLITCH_SNAP_MS = 400


class OpError(ValueError):
    pass


DECORS = ("underline", "marker", "circle")  # caption word decorations drawn by the engine


@dataclass
class Layers:
    graphics: list[dict[str, Any]]
    camera: list[dict[str, Any]]
    captions: list[dict[str, Any]]
    length_ms: int
    fx: list[dict[str, Any]] = field(default_factory=list)
    seams: list[int] = field(default_factory=list)  # cuts of the rough cut, reel ms


@dataclass
class Applied:
    layers: Layers
    before: dict[str, dict[str, Any]] = field(default_factory=lambda: {k: {} for k in KINDS})
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    recipes: list[str] = field(default_factory=list)

    @property
    def items(self) -> int:
        return sum(len(v) for v in self.before.values())


def fold(text: str) -> str:
    """Lowercase without diacritics and punctuation, for matching spoken words."""
    t = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    return re.sub(r"[^\w%$+.,-]", "", "".join(c for c in t if not unicodedata.combining(c))).strip(".,")


def words_of(captions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The reel's words in order (index = the number the assistant sees)."""
    return [w for c in captions for w in c.get("words", [])]


def clock(ms: int) -> str:
    s = max(0, ms) // 1000
    return f"{s // 60}:{s % 60:02d}"


def resolve(anchor: Anchor, words: list[dict[str, Any]], length_ms: int) -> tuple[int, int | None]:
    """Reel ms of an anchor, and the end of the word(s) it points at (None for a time)."""
    if anchor.word is not None:
        if anchor.word >= len(words):
            raise OpError(f"Nie ma słowa nr {anchor.word}")
        w = words[anchor.word]
        return int(w["start_ms"]), int(w["end_ms"])
    if anchor.phrase:
        want = [fold(x) for x in anchor.phrase.split() if fold(x)]
        if not want:
            raise OpError("Pusta fraza")
        seen = 0
        for i in range(len(words) - len(want) + 1):
            got = [fold(words[i + k]["text"]) for k in range(len(want))]
            if all(g.startswith(x) if len(x) >= 4 else g == x for g, x in zip(got, want, strict=True)):
                seen += 1
                if seen == anchor.occurrence:
                    return int(words[i]["start_ms"]), int(words[i + len(want) - 1]["end_ms"])
        raise OpError(f"Nie ma w rolce słów „{anchor.phrase}”")
    if anchor.ms is not None:
        if length_ms and anchor.ms >= length_ms:
            raise OpError(f"{clock(anchor.ms)} jest po końcu rolki ({clock(length_ms)})")
        return anchor.ms, None
    if anchor.edge == "end":
        return max(0, length_ms - 3000), None
    return 0, None


def _word_index(anchor: Anchor, words: list[dict[str, Any]], length_ms: int) -> int:
    start, _ = resolve(anchor, words, length_ms)
    for i, w in enumerate(words):
        if int(w["end_ms"]) > start:
            return i
    raise OpError("Nie ma tu słów")


def _target(graphics: list[dict[str, Any]], t: OpTarget) -> dict[str, Any]:
    if t.id:
        found = next((g for g in graphics if g["id"] == t.id), None)
        if found is None:
            raise OpError("Nie ma takiej grafiki")
        return found
    pool = sorted((g for g in graphics if not t.template or g["template"] == t.template), key=lambda g: g["start_ms"])
    if not pool:
        raise OpError(f"Nie ma grafiki „{t.template}”" if t.template else "Rolka nie ma grafik")
    k = t.nth - 1 if t.nth > 0 else len(pool) + t.nth
    if not 0 <= k < len(pool):
        raise OpError(f"Jest tylko {len(pool)} takich grafik")
    return pool[k]


def check_params(template: dict[str, Any], params: dict[str, Any], *, fill: bool) -> tuple[dict[str, Any], list[str]]:
    """Params checked against the catalog: unknown keys and bad values are dropped (with a note)."""
    spec = {p["key"]: p for p in template["params"]}
    out: dict[str, Any] = {k: p["default"] for k, p in spec.items()} if fill else {}
    notes = []
    for key, value in params.items():
        p = spec.get(key)
        if p is None:
            notes.append(f"{template['name']}: pominięto nieznane pole „{key}”")
            continue
        kind = p["kind"]
        if kind == "select":
            if str(value) not in (p.get("options") or []):
                notes.append(f"{template['name']}: „{value}” nie pasuje do pola „{p['label']}”")
                continue
            out[key] = str(value)
        elif kind == "number":
            try:
                v = float(str(value).replace(",", "."))
            except ValueError:
                notes.append(f"{template['name']}: „{value}” to nie liczba")
                continue
            v = min(max(v, p.get("min", v)), p.get("max", v))
            out[key] = int(v) if float(v).is_integer() else v
        elif kind == "bool":
            out[key] = value if isinstance(value, bool) else str(value).lower() in ("1", "true", "tak", "yes")
        else:
            out[key] = str(value)[:400]
    return out, notes


def apply(
    layers: Layers, ops: ReelOps, catalog: dict[str, Any] | None, change_id: str, *, recipes: set[str] | None = None
) -> Applied:
    """Apply ``ops`` to a copy of ``layers``. A bad op is skipped with an error; the rest goes on."""
    res = Applied(Layers(copy.deepcopy(layers.graphics), copy.deepcopy(layers.camera),
                         copy.deepcopy(layers.captions), layers.length_ms, copy.deepcopy(layers.fx),
                         list(layers.seams)))  # fmt: skip
    lay = res.layers
    words = words_of(lay.captions)
    templates = {t["id"]: t for t in (catalog or {}).get("templates", [])}
    length = lay.length_ms

    def touch(kind: str, item_id: str, item: dict[str, Any] | None) -> None:
        res.before[kind].setdefault(item_id, copy.deepcopy(item))

    def span(start: int, dur: int) -> tuple[int, int]:
        start = max(0, min(start, max(0, length - 400)))
        end = min(start + dur, length - TAIL_MS) if length else start + dur
        if end - start < 200:
            raise OpError("Za mało miejsca do końca rolki")
        return start, end

    for n, op in enumerate(ops.ops, start=1):
        try:
            if isinstance(op, OpAddGraphic):
                tpl = templates.get(op.template)
                if tpl is None:
                    raise OpError(f"Nie znam szablonu „{op.template}”")
                params, notes = check_params(tpl, op.params, fill=True)
                res.notes += notes
                at, _ = resolve(op.at, words, length)
                whole = op.template == "progress_bar"
                lead = LEAD_MS if op.at.word is not None or op.at.phrase else 0
                start, end = (0, length) if whole and length else span(at - lead, op.duration_ms or tpl["duration_ms"])
                item = {
                    "id": str(uuid.uuid4()), "template": op.template, "params": params, "asset_id": None,
                    "start_ms": start, "end_ms": end,
                    "x": tpl["place"][0] if op.x is None else op.x, "y": tpl["place"][1] if op.y is None else op.y,
                    "w": op.w or tpl["w"], "rotation": 0, "anim_in": op.anim_in or tpl["anim_in"],
                    "anim_out": op.anim_out or tpl["anim_out"], "idle": "auto", "approved": False,
                    "note": op.note or f"{tpl['name']} · {clock(start)}", "change": change_id,
                }  # fmt: skip
                touch("graphics", item["id"], None)
                lay.graphics.append(item)
            elif isinstance(op, OpEditGraphic):
                g = _target(lay.graphics, op.target)
                touch("graphics", g["id"], g)
                if op.params:
                    tpl = templates.get(g["template"])
                    params, notes = check_params(tpl, op.params, fill=False) if tpl else (op.params, [])
                    res.notes += notes
                    g["params"] = {**(g.get("params") or {}), **params}
                dur = op.duration_ms or (g["end_ms"] - g["start_ms"])
                start = resolve(op.at, words, length)[0] - (LEAD_MS if op.at.word is not None or op.at.phrase else 0) \
                    if op.at else g["start_ms"]  # fmt: skip
                g["start_ms"], g["end_ms"] = span(start, dur)
                for key in ("x", "y", "w", "anim_in", "anim_out"):
                    if getattr(op, key) is not None:
                        g[key] = getattr(op, key)
                g["approved"], g["change"] = False, change_id
            elif isinstance(op, OpRemoveGraphic):
                g = _target(lay.graphics, op.target)
                touch("graphics", g["id"], g)
                lay.graphics.remove(g)
                res.notes.append(f"Usunięto: {templates.get(g['template'], {}).get('name', g['template'])} "
                                 f"{clock(g['start_ms'])}")  # fmt: skip
            elif isinstance(op, OpCamera):
                at, word_end = resolve(op.at, words, length)
                base = PUNCH if op.kind == "punch" else PUSH
                dur = op.duration_ms or (max(base["duration_ms"], (word_end or at) - at + 900) if op.kind == "punch"
                                         else base["duration_ms"])  # fmt: skip
                ease_in = PUNCH["ease_in_ms"] if op.kind == "punch" else max(200, dur - 400)
                start, end = span(at - (ease_in if op.kind == "punch" and word_end is not None else 0), dur)
                move = {"id": str(uuid.uuid4()), "start_ms": start, "end_ms": end, "zoom": op.zoom or base["zoom"],
                        "ease_in_ms": min(ease_in, end - start), "ease_out_ms": min(base["ease_out_ms"], end - start),
                        "target": op.target, "focus_x": None, "focus_y": None, "approved": False,
                        "note": f"{'Zbliżenie' if op.kind == 'punch' else 'Najazd'} · {clock(start)}",
                        "change": change_id}  # fmt: skip
                touch("camera", move["id"], None)
                lay.camera.append(move)
            elif isinstance(op, OpFx) and op.kind != "flash":
                at, _ = resolve(op.at, words, length)
                lead, tail = FX_TIMING[op.kind]
                peak = at
                near = sorted(lay.seams, key=lambda s: abs(s - at))
                if op.kind in ("whip", "zoom"):
                    if not near or abs(near[0] - at) > SEAM_SNAP_MS:
                        raise OpError(f"{FX_NAMES[op.kind]} potrzebuje cięcia najdalej 1,5 s od {clock(at)}")
                    peak = near[0]
                elif op.kind == "glitch" and near and abs(near[0] - at) <= GLITCH_SNAP_MS:
                    peak = near[0]
                start, end = max(0, peak - lead), peak + tail
                if length and end > length - TAIL_MS:
                    raise OpError("Za mało miejsca do końca rolki")
                if any(x["start_ms"] < end and start < x["end_ms"] for x in lay.fx):
                    raise OpError(f"Przy {clock(peak)} jest już efekt")
                on_cut = " na cięciu" if peak in lay.seams else ""
                item = {"id": str(uuid.uuid4()), "kind": op.kind, "start_ms": start, "end_ms": end,
                        "lead_ms": peak - start, "strength": op.strength, "direction": op.direction,
                        "approved": False, "change": change_id,
                        "note": f"{FX_NAMES[op.kind]}{on_cut} · {clock(peak)}"}  # fmt: skip
                touch("fx", item["id"], None)
                lay.fx.append(item)
            elif isinstance(op, OpFx):
                at, _ = resolve(op.at, words, length)
                start, end = span(at - 60, 320)
                item = {"id": str(uuid.uuid4()), "template": "flash", "params": {"color": op.color, "strength": 0.8},
                        "asset_id": None, "start_ms": start, "end_ms": end, "x": 0.5, "y": 0.5, "w": 1.0,
                        "rotation": 0, "anim_in": "none", "anim_out": "none", "idle": "none", "approved": False,
                        "note": f"Błysk · {clock(start)}", "change": change_id}  # fmt: skip
                touch("graphics", item["id"], None)
                lay.graphics.append(item)
            elif isinstance(op, OpCaption):
                first = _word_index(op.at, words, length)
                marked = words[first : first + op.words]
                for chunk in lay.captions:
                    if any(any(w is m for m in marked) for w in chunk.get("words", [])):
                        touch("captions", chunk["id"], next(c for c in layers.captions if c["id"] == chunk["id"]))
                text = " ".join(w["text"] for w in marked)
                if op.emph is not None:
                    for w in marked:
                        w["emph"] = op.emph
                    res.notes.append(("Wyróżniono: " if op.emph else "Bez wyróżnienia: ") + text)
                if op.decor is not None:
                    emoji = op.decor not in ("", *DECORS)
                    for w in marked[-1:] if emoji else marked:
                        w["decor"] = op.decor or None
                    res.notes.append(f"Dekoracja {op.decor or 'usunięta'}: {text}")
            elif isinstance(op, OpRecipe):
                if recipes is not None and op.recipe and op.recipe not in recipes:
                    raise OpError(f"Nie ma przepisu „{op.recipe}”")
                res.recipes.append(op.recipe)
        except OpError as exc:
            res.errors.append(f"{n}. {exc}")
    lay.graphics.sort(key=lambda g: (g["start_ms"], g["id"]))
    lay.camera.sort(key=lambda c: (c["start_ms"], c["id"]))
    lay.fx.sort(key=lambda x: (x["start_ms"], x["id"]))
    return res


def approve(layers: Layers, change: dict[str, Any]) -> Layers:
    for kind in ("graphics", "camera", "fx"):
        for item in getattr(layers, kind):
            if item.get("change") == change["id"] and item["id"] in change["before"].get(kind, {}):
                item["approved"] = True
    return layers


def reject(layers: Layers, change: dict[str, Any]) -> Layers:
    """Back to how the touched items were before the change set (new ones go away)."""
    for kind in KINDS:
        items: list[dict[str, Any]] = getattr(layers, kind)
        for item_id, before in change["before"].get(kind, {}).items():
            idx = next((i for i, x in enumerate(items) if x["id"] == item_id), None)
            if before is None:
                if idx is not None:
                    items.pop(idx)
            elif idx is None:
                items.append(before)
            else:
                items[idx] = before
        if kind != "captions":
            items.sort(key=lambda x: (x["start_ms"], x["id"]))
    return layers
