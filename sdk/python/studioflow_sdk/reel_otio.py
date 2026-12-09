"""Reel timeline as OpenTimelineIO: the single document shared by the express render
and the Resolve Timeline Compiler (no separate editing logic).

Part of the SDK because the document is a contract between plugins. Requires the
plugin to depend on ``opentimelineio`` (imported lazily, the SDK itself has no deps).
"""

from __future__ import annotations

import math
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlparse

if TYPE_CHECKING:
    import opentimelineio as otio_t

SF = "studioflow"


def path_to_url(path: str | Path) -> str:
    return Path(path).resolve().as_uri()


def url_to_path(url: str) -> Path:
    parsed = urlparse(url)
    if parsed.scheme != "file":
        return Path(url)
    p = unquote(parsed.path)
    if len(p) > 2 and p[0] == "/" and p[2] == ":":  # /C:/... on Windows
        p = p[1:]
    return Path(p)


def segment_frames(segments: list[tuple[int, int]] | list[list[int]], fps: Fraction) -> list[tuple[int, int]]:
    """Source ranges in ms -> (start frame, frame count), frame-snapped; empty ones dropped.
    The reel is these ranges back to back (a rough cut); one range = a plain trim."""
    out: list[tuple[int, int]] = []
    for a, b in segments:
        fa, fb = round(Fraction(int(a), 1000) * fps), round(Fraction(int(b), 1000) * fps)
        if fb > fa:
            out.append((fa, fb - fa))
    return out


# Layers that get the punch-in on cuts (the speaker); the chart never zooms.
ZOOM_ROLES = ("face", "main")
ZOOM_ANCHOR_Y = 0.4  # the point at 40 % of the crop height stays put (eyes, not the chin)


def _even(v: float) -> int:
    return max(2, round(v / 2) * 2)


def zoom_crop(crop: dict[str, int], factor: float, ax: float = 0.5, ay: float = ZOOM_ANCHOR_Y) -> dict[str, int]:
    """Punch-in: a smaller crop inside ``crop`` (``factor`` 1.15 = 115 %). The point at
    ``ax``/``ay`` (fractions of the crop) stays put: by default centred horizontally and at
    ``ZOOM_ANCHOR_Y``. Mirrored by ``zoomCrop`` in the UI (lib/geometry.ts)."""
    if factor <= 1:
        return dict(crop)
    w, h = _even(crop["w"] / factor), _even(crop["h"] / factor)
    x = round(crop["x"] + (crop["w"] - w) * ax)
    y = round(crop["y"] + (crop["h"] - h) * ay)
    return {"x": x, "y": y, "w": w, "h": h}


# Camera moves (ADR 0007): which layers a target moves and the point that stays put.
CAMERA_ROLES = {"speaker": ZOOM_ROLES, "chart": ("chart",)}
CAMERA_ANCHOR = {"speaker": (0.5, ZOOM_ANCHOR_Y), "chart": (0.5, 0.5)}


def camera_frames(moves: list[dict[str, Any]], fps: Fraction) -> list[dict[str, Any]]:
    """Camera moves in reel ms (``{start_ms, end_ms, zoom, ease_in_ms, ease_out_ms, target,
    focus_x, focus_y}``) -> frame-snapped moves ``{start, frames, in, out, zoom, ax, ay, roles}``."""

    def fr(ms: Any) -> int:
        return round(Fraction(int(ms or 0), 1000) * fps)

    out = []
    for m in moves:
        start, end = fr(m["start_ms"]), fr(m["end_ms"])
        zoom = float(m.get("zoom") or 1.0)
        if end <= start or zoom <= 1.0:
            continue
        target = str(m.get("target") or "speaker")
        dx, dy = CAMERA_ANCHOR.get(target, (0.5, 0.5))
        fx, fy = m.get("focus_x"), m.get("focus_y")
        n = end - start
        ein, eout = min(fr(m.get("ease_in_ms")), n), min(fr(m.get("ease_out_ms")), n)
        if ein + eout > n:  # too short for both: split the time between them
            ein, eout = n * ein // (ein + eout), n - n * ein // (ein + eout)
        out.append({
            "id": str(m.get("id") or ""), "start": start, "frames": n, "in": ein, "out": eout, "zoom": zoom,
            "ax": float(dx if fx is None else fx), "ay": float(dy if fy is None else fy),
            "roles": list(CAMERA_ROLES.get(target, ())),
        })  # fmt: skip
    return sorted(out, key=lambda m: m["start"])


def camera_zoom(move: dict[str, Any], frame: float) -> float:
    """Zoom factor of a frame-snapped camera move at a reel frame: smoothstep in and out.
    Mirrored by ``cameraZoom`` in the UI (lib/camera.ts) and by ``camera_expr`` (ffmpeg)."""
    s, n = move["start"], move["frames"]
    if frame < s or frame >= s + n:
        return 1.0
    a = 1.0 if move["in"] <= 0 else min(1.0, max(0.0, (frame - s) / move["in"]))
    b = 1.0 if move["out"] <= 0 else min(1.0, max(0.0, (s + n - frame) / move["out"]))
    u = min(a, b)
    return 1.0 + (move["zoom"] - 1.0) * u * u * (3 - 2 * u)


def camera_expr(move: dict[str, Any], fps: Fraction) -> str:
    """``camera_zoom`` as an ffmpeg expression of ``t`` (reel seconds), for ``scale`` with
    ``eval=frame``. Commas only inside parentheses, so it can sit in a quoted filter option."""

    def sec(frames: int) -> str:
        return f"{float(Fraction(frames) / fps):.6f}"

    a = "1" if move["in"] <= 0 else f"clip((t-{sec(move['start'])})/{sec(move['in'])},0,1)"
    end = move["start"] + move["frames"]
    b = "1" if move["out"] <= 0 else f"clip(({sec(end)}-t)/{sec(move['out'])},0,1)"
    u = f"min({a},{b})"
    return f"(1+{move['zoom'] - 1:.6f}*{u}*{u}*(3-2*{u}))"


# -- effects on the camera picture: transitions at cuts, glitch, shake (ADR 0007 §3) --------------

FX_KINDS = ("whip", "zoom", "flash", "glitch", "shake")
FX_WHIP_BLUR = 0.06  # horizontal blur of a whip, fraction of the width at strength 1
FX_ZOOM = 0.35  # extra zoom of a zoom transition at strength 1
FX_SHAKE = 0.025  # shake amplitude, fraction of the frame at strength 1
FX_GLITCH = 0.03  # glitch jump, fraction of the width at strength 1
FX_RGB = 14  # glitch colour split in pixels (1080 wide) at strength 1
# "slide": the camera picture moved up or down while a split screen covers part of it (derived
# from the split graphic, never stored). Same timing and easing as the split's wipe.
SLIDE_IN_MS, SLIDE_OUT_MS = 420, 294


def ease_in_out_cubic(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def fx_frames(items: list[dict[str, Any]], fps: Fraction) -> list[dict[str, Any]]:
    """Effects in reel ms (``{id, kind, start_ms, end_ms, lead_ms, strength, direction}``; the peak,
    e.g. the cut of a transition, is at ``start_ms + lead_ms``) -> frame-snapped
    ``{id, kind, start, frames, peak, strength, direction}``."""

    def fr(ms: Any) -> int:
        return round(Fraction(int(ms or 0), 1000) * fps)

    out = []
    for x in items:
        kind = str(x.get("kind") or "")
        start, end = fr(x["start_ms"]), fr(x["end_ms"])
        if kind not in (*FX_KINDS, "slide") or end <= start:
            continue
        if kind == "slide":
            out.append({"id": str(x.get("id") or ""), "kind": kind, "start": start, "frames": end - start,
                        "peak": start, "in": max(1, fr(SLIDE_IN_MS)), "out": max(1, fr(SLIDE_OUT_MS)),
                        "offset": max(-0.75, min(0.75, float(x.get("offset") or 0.0))),
                        "strength": 1.0, "direction": "left"})  # fmt: skip
            continue
        peak = min(end, max(start, fr(int(x["start_ms"]) + int(x.get("lead_ms") or 0))))
        out.append({"id": str(x.get("id") or ""), "kind": kind, "start": start, "frames": end - start, "peak": peak,
                    "strength": max(0.1, min(2.0, float(x.get("strength") or 1.0))),
                    "direction": "right" if x.get("direction") == "right" else "left"})  # fmt: skip
    return sorted(out, key=lambda x: (x["start"], x["id"]))


def fx_values(fx: dict[str, Any], frame: int) -> dict[str, float] | None:
    """What a frame-snapped effect does at a reel frame (None outside it). ``dx``/``dy``: shift
    as a fraction of the frame; ``zoom``; ``blur``: horizontal blur, fraction of the width;
    ``flash``: white 0..1; ``rgb``: colour split in px at 1080. Before the peak the effect builds
    up (``u``), after it it settles (``v``). Mirrored by ``fxValues`` (UI, lib/fx.ts) and
    ``fx_exprs`` (ffmpeg)."""
    s, n, c = fx["start"], fx["frames"], fx["peak"]
    if frame < s or frame >= s + n:
        return None
    k, a = fx["strength"], 1.0 if fx["direction"] == "left" else -1.0
    before = frame < c
    u = (frame - s) / max(1, c - s)
    v = (frame - c) / max(1, s + n - c)
    out = {"dx": 0.0, "dy": 0.0, "zoom": 1.0, "blur": 0.0, "flash": 0.0, "rgb": 0.0}
    kind = fx["kind"]
    if kind == "slide":
        e = min(ease_in_out_cubic((frame - s) / fx["in"]), ease_in_out_cubic((s + n - frame) / fx["out"]))
        out["dy"] = fx["offset"] * e
    elif kind == "whip":
        out["dx"] = -a * u * u if before else a * (1 - v) * (1 - v)
        out["blur"] = FX_WHIP_BLUR * k
    elif kind == "zoom":
        out["zoom"] = 1 + FX_ZOOM * k * (u * u if before else (1 - v) * (1 - v))
    elif kind == "flash":
        out["flash"] = min(1.0, 0.9 * k) * (u if before else (1 - v) * (1 - v))
    elif kind == "shake":
        j, amp = frame - s, FX_SHAKE * k * (1 - (frame - s) / n)
        out["dx"], out["dy"] = amp * math.sin(j * 1.9), 0.8 * amp * math.cos(j * 1.3)
    elif kind == "glitch":
        j = frame - s
        out["dx"] = FX_GLITCH * k * (((j * 37) % 11) / 5 - 1)
        out["rgb"] = round(FX_RGB * k)
    return out


def fx_exprs(fx: dict[str, Any], fps: Fraction) -> dict[str, str]:
    """``fx_values`` as ffmpeg expressions of ``t`` (reel seconds): ``dx``, ``dy``, ``zoom``,
    ``flash`` (whatever the kind uses). Commas only inside parentheses."""

    def sec(frames: int) -> str:
        return f"{float(Fraction(frames) / fps):.6f}"

    s, n, c = fx["start"], fx["frames"], fx["peak"]
    k, a = fx["strength"], 1.0 if fx["direction"] == "left" else -1.0
    u = f"((t-{sec(s)})/{sec(max(1, c - s))})"
    v = f"((t-{sec(c)})/{sec(max(1, s + n - c))})"
    before = f"lt(t,{sec(c)})"
    j = f"floor((t-{sec(s)})*{float(fps):.6f}+0.5)"
    kind = fx["kind"]
    if kind == "slide":

        def ease(x: str) -> str:
            c = f"clip({x},0,1)"
            return f"if(lt({c},0.5),4*pow({c},3),1-pow(2-2*{c},3)/2)"

        a_in = ease(f"(t-{sec(s)})/{sec(fx['in'])}")
        a_out = ease(f"({sec(s + n)}-t)/{sec(fx['out'])}")
        return {"dy": f"({fx['offset']:.6f}*min({a_in},{a_out}))"}
    if kind == "whip":
        return {"dx": f"if({before},{-a}*{u}*{u},{a}*(1-{v})*(1-{v}))"}
    if kind == "zoom":
        return {"zoom": f"(1+{FX_ZOOM * k:.6f}*if({before},{u}*{u},(1-{v})*(1-{v})))"}
    if kind == "flash":
        return {"flash": f"({min(1.0, 0.9 * k):.6f}*if({before},{u},(1-{v})*(1-{v})))"}
    if kind == "shake":
        amp = f"({FX_SHAKE * k:.6f}*(1-{j}/{n}))"
        return {"dx": f"({amp}*sin({j}*1.9))", "dy": f"(0.8*{amp}*cos({j}*1.3))"}
    if kind == "glitch":
        return {"dx": f"({FX_GLITCH * k:.6f}*(mod({j}*37,11)/5-1))"}
    return {}


def _split_by_camera(
    record: int, frames: int, moves: list[dict[str, Any]]
) -> list[tuple[int, int, dict[str, Any] | None]]:
    """A piece (reel frames ``record``..+``frames``) cut at the camera moves' edges:
    ``(offset, length, move or None)`` parts in order."""
    cuts = {0, frames}
    for m in moves:
        for edge in (m["start"] - record, m["start"] + m["frames"] - record):
            if 0 < edge < frames:
                cuts.add(edge)
    edges = sorted(cuts)
    parts = []
    for a, b in pairwise(edges):
        mid = record + a
        move = next((m for m in moves if m["start"] <= mid < m["start"] + m["frames"]), None)
        parts.append((a, b - a, move))
    return parts


def piece_zoom(index: int, pieces: int, cut_zoom: float) -> float:
    """Zoom of the ``index``-th kept piece: every other piece after a cut is punched in, so a
    jump cut reads as a camera change. Mirrored by ``pieceZoom`` in the UI (lib/timemap.ts)."""
    return cut_zoom if pieces > 1 and cut_zoom > 1 and index % 2 == 1 else 1.0


def build_timeline(
    *,
    title: str,
    source: str,
    fps: Fraction,
    in_ms: int,
    out_ms: int,
    layers: list[dict[str, Any]],
    has_audio: bool,
    out_w: int,
    out_h: int,
    extra: dict[str, Any],
    graphics: list[dict[str, Any]] | None = None,
    segments: list[tuple[int, int]] | list[list[int]] | None = None,
    cut_zoom: float = 1.0,
    markers: list[dict[str, Any]] | None = None,
    camera: list[dict[str, Any]] | None = None,
    fx: list[dict[str, Any]] | None = None,
) -> otio_t.schema.Timeline:
    """``segments``: source ranges (ms) kept by a rough cut, in order; each becomes its own clip
    on every layer track (separate, editable cuts in Resolve). Default: ``in_ms..out_ms``.
    ``markers``: notes for the editor in reel time, ``{id, ms, duration_ms, name, note, color}``
    with a Resolve colour name; they go on the timeline (``tracks.markers``).
    ``camera``: camera moves in reel ms (see ``camera_frames``). A layer the move applies to is
    cut at the move's edges; the part inside it gets the peak zoom as its crop (a jump zoom in
    Resolve) and ``camera`` metadata with the easing (a smooth zoom in the express render).
    ``fx``: effects on the camera picture in reel ms (see ``fx_frames``); kept frame-snapped in
    the timeline metadata (``fx``): burnt in by the express render, markers in Resolve."""
    import opentimelineio as otio

    rate = float(fps)
    parts = segment_frames(segments or [(in_ms, out_ms)], fps)
    if not parts:
        raise ValueError("empty reel range")
    ranges = [
        otio.opentime.TimeRange(otio.opentime.RationalTime(f, rate), otio.opentime.RationalTime(n, rate))
        for f, n in parts
    ]
    tl = otio.schema.Timeline(name=title)
    tl.global_start_time = otio.opentime.RationalTime(round(3600 * fps), rate)  # 01:00:00:00 like Resolve
    tl.metadata[SF] = {
        "width": out_w,
        "height": out_h,
        "fps": {"num": fps.numerator, "den": fps.denominator},
        "in_ms": in_ms,
        "out_ms": out_ms,
        "cuts": len(parts) - 1,
        "cut_zoom": cut_zoom,
        "fx": fx_frames(fx or [], fps),
        **extra,
    }
    moves = camera_frames(camera or [], fps)
    for i, layer in enumerate(layers, start=1):
        track = otio.schema.Track(name=f"V{i} {layer['role']}", kind=otio.schema.TrackKind.Video)
        mine = [m for m in moves if layer["role"] in m["roles"]]
        record = 0
        for k, (first, count) in enumerate(parts):
            zoom = piece_zoom(k, len(ranges), cut_zoom) if layer["role"] in ZOOM_ROLES else 1.0
            base = zoom_crop(layer["crop"], zoom)
            for offset, length, move in _split_by_camera(record, count, mine):
                clip = otio.schema.Clip(
                    name=layer["role"] if len(ranges) == 1 and not mine else f"{layer['role']} {k + 1}",
                    media_reference=otio.schema.ExternalReference(target_url=path_to_url(source)),
                    source_range=otio.opentime.TimeRange(
                        otio.opentime.RationalTime(first + offset, rate), otio.opentime.RationalTime(length, rate)
                    ),
                )
                meta: dict[str, Any] = {"role": layer["role"], "crop": base, "slot": layer["slot"], "zoom": zoom}
                if move is not None:
                    meta["crop"] = zoom_crop(base, move["zoom"], move["ax"], move["ay"])
                    meta["zoom"] = zoom * move["zoom"]
                    meta["camera"] = {**{key: move[key] for key in ("id", "start", "frames", "in", "out", "zoom",
                                                                  "ax", "ay")}, "base": base}  # fmt: skip
                clip.metadata[SF] = meta
                track.append(clip)
            record += count
        tl.tracks.append(track)
    # The caption layer (motion engine, id "captions") always gets the top track.
    caps = [g for g in graphics or [] if g.get("id") == "captions"]
    lanes = assign_lanes([g for g in graphics or [] if g.get("id") != "captions"]) + ([caps] if caps else [])
    for lane_no, lane in enumerate(lanes, start=1):
        track = otio.schema.Track(name=f"V{len(layers) + lane_no} graphics {lane_no}", kind=otio.schema.TrackKind.Video)
        pos = 0
        for g in lane:
            if g["start_frame"] > pos:
                track.append(otio.schema.Gap(duration=otio.opentime.RationalTime(g["start_frame"] - pos, rate)))
            clip = otio.schema.Clip(
                name=f"graphic {g.get('id', '')}",
                media_reference=otio.schema.ExternalReference(target_url=path_to_url(g["path"])),
                source_range=otio.opentime.TimeRange(
                    otio.opentime.RationalTime(0, rate), otio.opentime.RationalTime(g["frames"], rate)
                ),
            )
            clip.metadata[SF] = {"role": "graphic", "id": g.get("id"), "lane": lane_no}
            track.append(clip)
            pos = g["start_frame"] + g["frames"]
        tl.tracks.append(track)
    if has_audio:
        a = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
        for rng in ranges:
            aclip = otio.schema.Clip(
                name="audio",
                media_reference=otio.schema.ExternalReference(target_url=path_to_url(source)),
                source_range=rng,
            )
            aclip.metadata[SF] = {"role": "audio"}
            a.append(aclip)
        tl.tracks.append(a)
    _add_markers(tl, markers or [], fps)
    return tl


MARKER_COLORS = {  # Resolve colour -> nearest OTIO marker colour (for other NLEs)
    "Blue": "BLUE", "Cyan": "CYAN", "Green": "GREEN", "Yellow": "YELLOW", "Red": "RED", "Pink": "PINK",
    "Purple": "PURPLE", "Fuchsia": "MAGENTA", "Rose": "PINK", "Lavender": "PURPLE", "Sky": "CYAN",
    "Mint": "GREEN", "Lemon": "YELLOW", "Sand": "ORANGE", "Cocoa": "ORANGE", "Cream": "WHITE",
}  # fmt: skip


def _add_markers(tl: Any, markers: list[dict[str, Any]], fps: Fraction) -> None:
    import opentimelineio as otio

    rate = float(fps)
    for m in markers:
        start = round(Fraction(int(m["ms"]), 1000) * fps)
        frames = max(1, round(Fraction(int(m.get("duration_ms") or 0), 1000) * fps))
        color = str(m.get("color") or "Blue")
        marker = otio.schema.Marker(
            name=str(m.get("name") or ""),
            marked_range=otio.opentime.TimeRange(
                otio.opentime.RationalTime(start, rate), otio.opentime.RationalTime(frames, rate)
            ),
            color=MARKER_COLORS.get(color, "BLUE"),
        )
        marker.metadata[SF] = {"id": str(m.get("id") or ""), "note": str(m.get("note") or ""), "color": color}
        tl.tracks.markers.append(marker)


def assign_lanes(graphics: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Greedy: put each graphic (by start) on the first track where it does not overlap."""
    lanes: list[list[dict[str, Any]]] = []
    for g in sorted(graphics, key=lambda g: (g["start_frame"], g["frames"])):
        for lane in lanes:
            last = lane[-1]
            if last["start_frame"] + last["frames"] <= g["start_frame"]:
                lane.append(g)
                break
        else:
            lanes.append([g])
    return lanes


def _plain(value: Any) -> Any:
    """Deep-copy OTIO AnyDictionary/AnyVector into plain Python (they die with the timeline)."""
    if hasattr(value, "items"):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)) or type(value).__name__ == "AnyVector":
        return [_plain(v) for v in value]
    return value


def read_plan(otio_path: str | Path) -> dict[str, Any]:
    """Flatten the reel timeline into a render plan (used by both compilers).

    ``video`` has one entry per layer track and ``audio`` one entry; their ``segments`` are the
    source pieces ({start_frame, frames, record_frame}) back to back. ``start_frame``/``frames``
    of the entry describe the whole span (first piece's start, total record length)."""
    import opentimelineio as otio

    tl = otio.adapters.read_from_file(str(otio_path))
    meta = _plain(tl.metadata[SF])
    fps = Fraction(int(meta["fps"]["num"]), int(meta["fps"]["den"]))
    plan: dict[str, Any] = {
        "title": tl.name,
        "width": int(meta["width"]),
        "height": int(meta["height"]),
        "fps": fps,
        "meta": meta,
        "video": [],
        "audio": None,
        "graphics": [],
        "fx": list(meta.get("fx") or []),
        "markers": [
            {
                "frame": round(mk.marked_range.start_time.value),
                "frames": max(1, round(mk.marked_range.duration.value)),
                "name": mk.name,
                **_plain(mk.metadata.get(SF, {})),
            }
            for mk in tl.tracks.markers
        ],
    }
    for track in tl.tracks:
        layer: dict[str, Any] | None = None
        for clip in track.find_clips():
            m = _plain(clip.metadata.get(SF, {}))
            sr = clip.source_range
            piece = {
                "start_frame": round(sr.start_time.value),
                "frames": round(sr.duration.value),
                "record_frame": round(clip.range_in_parent().start_time.value),
            }
            if m.get("role") == "graphic":
                plan["graphics"].append({"path": str(url_to_path(clip.media_reference.target_url)), **piece, **m})
                continue
            if "crop" in m:
                piece["crop"] = m["crop"]  # per piece: the punch-in changes it
            if "camera" in m:
                piece["camera"] = m["camera"]  # smooth zoom in the express render
            if layer is None:
                layer = {"path": str(url_to_path(clip.media_reference.target_url)), **piece, **m, "segments": []}
                if m.get("role") == "audio":
                    plan["audio"] = layer
                else:
                    plan["video"].append(layer)
            layer["segments"].append(piece)
            layer["frames"] = piece["record_frame"] + piece["frames"] - layer["record_frame"]
    return plan
