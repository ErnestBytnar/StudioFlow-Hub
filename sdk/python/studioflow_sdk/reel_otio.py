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


def build_timeline(
    *,
    title: str,
    source: str,
    fps: Fraction,
    in_ms: int,
    out_ms: int,
    layers: list[dict[str, Any]],
    has_audio: bool,
    ass_path: str,
    out_w: int,
    out_h: int,
    extra: dict[str, Any],
    graphics: list[dict[str, Any]] | None = None,
) -> otio_t.schema.Timeline:
    import opentimelineio as otio

    rate = float(fps)
    start_f = round(Fraction(in_ms, 1000) * fps)
    dur_f = round(Fraction(out_ms - in_ms, 1000) * fps)
    rng = otio.opentime.TimeRange(otio.opentime.RationalTime(start_f, rate), otio.opentime.RationalTime(dur_f, rate))
    tl = otio.schema.Timeline(name=title)
    tl.global_start_time = otio.opentime.RationalTime(round(3600 * fps), rate)  # 01:00:00:00 like Resolve
    tl.metadata[SF] = {
        "width": out_w,
        "height": out_h,
        "fps": {"num": fps.numerator, "den": fps.denominator},
        "in_ms": in_ms,
        "out_ms": out_ms,
        **extra,
    }
    for i, layer in enumerate(layers, start=1):
        track = otio.schema.Track(name=f"V{i} {layer['role']}", kind=otio.schema.TrackKind.Video)
        clip = otio.schema.Clip(
            name=layer["role"],
            media_reference=otio.schema.ExternalReference(target_url=path_to_url(source)),
            source_range=rng,
        )
        clip.metadata[SF] = {"role": layer["role"], "crop": layer["crop"], "slot": layer["slot"]}
        track.append(clip)
        tl.tracks.append(track)
    lanes = assign_lanes(graphics or [])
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
    cap_track = otio.schema.Track(name=f"V{len(layers) + len(lanes) + 1} captions", kind=otio.schema.TrackKind.Video)
    cap = otio.schema.Clip(
        name="captions",
        media_reference=otio.schema.ExternalReference(target_url=path_to_url(ass_path)),
        source_range=otio.opentime.TimeRange(
            otio.opentime.RationalTime(0, rate), otio.opentime.RationalTime(dur_f, rate)
        ),
    )
    cap.metadata[SF] = {"role": "captions", "format": "ass"}
    cap_track.append(cap)
    tl.tracks.append(cap_track)
    if has_audio:
        a = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)
        aclip = otio.schema.Clip(
            name="audio",
            media_reference=otio.schema.ExternalReference(target_url=path_to_url(source)),
            source_range=rng,
        )
        aclip.metadata[SF] = {"role": "audio"}
        a.append(aclip)
        tl.tracks.append(a)
    return tl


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
    """Flatten the reel timeline into a render plan (used by both compilers)."""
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
        "captions": None,
        "audio": None,
        "graphics": [],
    }
    for track in tl.tracks:
        for clip in track.find_clips():
            m = _plain(clip.metadata.get(SF, {}))
            sr = clip.source_range
            entry = {
                "path": str(url_to_path(clip.media_reference.target_url)),
                "start_frame": round(sr.start_time.value),
                "frames": round(sr.duration.value),
                "record_frame": round(clip.range_in_parent().start_time.value),
                **m,
            }
            if m.get("role") == "graphic":
                plan["graphics"].append(entry)
            elif m.get("role") == "captions":
                plan["captions"] = entry
            elif m.get("role") == "audio":
                plan["audio"] = entry
            else:
                plan["video"].append(entry)
    return plan
