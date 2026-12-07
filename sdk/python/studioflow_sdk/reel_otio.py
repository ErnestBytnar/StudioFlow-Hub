"""Reel timeline as OpenTimelineIO: the single document shared by the express render
and the Resolve Timeline Compiler (no separate editing logic).

Part of the SDK because the document is a contract between plugins. Requires the
plugin to depend on ``opentimelineio`` (imported lazily, the SDK itself has no deps).
"""

from __future__ import annotations

from fractions import Fraction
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


def zoom_crop(crop: dict[str, int], factor: float) -> dict[str, int]:
    """Punch-in: a smaller crop inside ``crop`` (``factor`` 1.15 = 115 %), centred horizontally
    and anchored at ``ZOOM_ANCHOR_Y``. Mirrored by ``zoomCrop`` in the UI (lib/geometry.ts)."""
    if factor <= 1:
        return dict(crop)
    w, h = _even(crop["w"] / factor), _even(crop["h"] / factor)
    x = round(crop["x"] + (crop["w"] - w) / 2)
    y = round(crop["y"] + (crop["h"] - h) * ZOOM_ANCHOR_Y)
    return {"x": x, "y": y, "w": w, "h": h}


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
) -> otio_t.schema.Timeline:
    """``segments``: source ranges (ms) kept by a rough cut, in order; each becomes its own clip
    on every layer track (separate, editable cuts in Resolve). Default: ``in_ms..out_ms``.
    ``markers``: notes for the editor in reel time, ``{id, ms, duration_ms, name, note, color}``
    with a Resolve colour name; they go on the timeline (``tracks.markers``)."""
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
        **extra,
    }
    for i, layer in enumerate(layers, start=1):
        track = otio.schema.Track(name=f"V{i} {layer['role']}", kind=otio.schema.TrackKind.Video)
        for k, rng in enumerate(ranges):
            clip = otio.schema.Clip(
                name=layer["role"] if len(ranges) == 1 else f"{layer['role']} {k + 1}",
                media_reference=otio.schema.ExternalReference(target_url=path_to_url(source)),
                source_range=rng,
            )
            zoom = piece_zoom(k, len(ranges), cut_zoom) if layer["role"] in ZOOM_ROLES else 1.0
            crop = zoom_crop(layer["crop"], zoom)
            clip.metadata[SF] = {"role": layer["role"], "crop": crop, "slot": layer["slot"], "zoom": zoom}
            track.append(clip)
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
            if layer is None:
                layer = {"path": str(url_to_path(clip.media_reference.target_url)), **piece, **m, "segments": []}
                if m.get("role") == "audio":
                    plan["audio"] = layer
                else:
                    plan["video"].append(layer)
            layer["segments"].append(piece)
            layer["frames"] = piece["record_frame"] + piece["frames"] - layer["record_frame"]
    return plan
