"""Resolve Bridge: the only place that talks to the DaVinci Resolve API.

Commands are idempotent: objects created by the hub carry a StudioFlow id
(timeline name suffix, marker ``customData = "sf:<id>"``, clip third-party metadata).
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Any

from resolve_math import transform_for
from studioflow_sdk import Context, Plugin, PluginError, capability, reel_otio

NOT_CONNECTED = (
    "Brak połączenia z DaVinci Resolve. Uruchom Resolve Studio i sprawdź: Preferences → System → "
    "General → „External scripting using” = Local."
)


def _api_paths() -> tuple[Path, Path]:
    program_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    api = program_data / "Blackmagic Design" / "DaVinci Resolve" / "Support" / "Developer" / "Scripting"
    lib = (
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        / "Blackmagic Design"
        / "DaVinci Resolve"
        / "fusionscript.dll"
    )
    return Path(os.environ.get("RESOLVE_SCRIPT_API", api)), Path(os.environ.get("RESOLVE_SCRIPT_LIB", lib))


def connect() -> Any | None:
    api, lib = _api_paths()
    if not lib.exists():
        return None
    os.environ.setdefault("RESOLVE_SCRIPT_API", str(api))
    os.environ.setdefault("RESOLVE_SCRIPT_LIB", str(lib))
    modules = api / "Modules"
    if str(modules) not in sys.path:
        sys.path.append(str(modules))
    try:
        import DaVinciResolveScript as dvr  # type: ignore[import-not-found]
    except ImportError:
        return None
    return dvr.scriptapp("Resolve")


def _require(resolve: Any) -> tuple[Any, Any, Any]:
    if resolve is None:
        raise PluginError(NOT_CONNECTED, code="not_connected")
    project = resolve.GetProjectManager().GetCurrentProject()
    if project is None:
        raise PluginError("Otwórz projekt w Resolve (rolka trafi do bieżącego projektu).", code="no_project")
    return resolve, project, project.GetMediaPool()


def _ensure_bin(mp: Any, name: str) -> Any:
    root = mp.GetRootFolder()
    for folder in root.GetSubFolderList() or []:
        if folder.GetName() == name:
            return folder
    folder = mp.AddSubFolder(root, name)
    if folder is None:
        raise PluginError(f"Nie udało się utworzyć binu {name}", code="resolve_failed")
    return folder


def _find_clip(folder: Any, path: str) -> Any | None:
    norm = os.path.normcase(os.path.abspath(path))
    for clip in folder.GetClipList() or []:
        clip_path = clip.GetClipProperty("File Path") or ""
        if clip_path and os.path.normcase(os.path.abspath(clip_path)) == norm:
            return clip
    return None


def _import(mp: Any, folder: Any, path: str, sf_id: str) -> Any:
    clip = _find_clip(folder, path)
    if clip is None:
        mp.SetCurrentFolder(folder)
        imported = mp.ImportMedia([path]) or []
        if not imported:
            raise PluginError(f"Resolve nie zaimportował pliku: {Path(path).name}", code="import_failed")
        clip = imported[0]
    clip.SetThirdPartyMetadata({"sf_id": sf_id})
    return clip


def _set_lut(item: Any, lut: str) -> bool:
    """S-Log3 -> Rec.709 LUT on the clip's first Color page node (not in every API version)."""
    try:
        return bool(item.SetLUT(1, lut))
    except (AttributeError, TypeError):
        return False


class _Durable:
    """Copy media out of the Hub cache so the Resolve timeline keeps its clips after cleanup."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def __call__(self, path: str) -> str:
        src = Path(path)
        self.folder.mkdir(parents=True, exist_ok=True)
        dest = self.folder / src.name
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dest)
        return str(dest)


def _find_timeline(project: Any, name: str) -> Any | None:
    for i in range(1, int(project.GetTimelineCount() or 0) + 1):
        tl = project.GetTimelineByIndex(i)
        if tl and tl.GetName() == name:
            return tl
    return None


def _add_markers(tl: Any, markers: list[dict[str, Any]], sf_id: str, taken: set[int]) -> int:
    """Notes from the reel document (cuts, hook, graphics, captions to check) as timeline
    markers tagged ``sf:<reel>:<marker>``. Resolve keeps one marker per frame, so a marker on a
    taken frame moves to the next free one. Returns how many were refused."""
    missed = 0
    for m in markers:
        frame = int(m["frame"])
        while frame in taken:
            frame += 1
        taken.add(frame)
        ok = tl.AddMarker(
            frame, str(m.get("color") or "Blue"), str(m.get("name") or "StudioFlow"), str(m.get("note") or ""),
            max(1, int(m.get("frames") or 1)), f"sf:{sf_id}:{m.get('id') or frame}",
        )  # fmt: skip
        if ok is False:
            missed += 1
    return missed


class ResolveBridge(Plugin):
    @capability("resolve.status@1")
    def status(self, ctx: Context) -> dict[str, Any]:
        resolve = connect()
        if resolve is None:
            return {"connected": False, "message": NOT_CONNECTED}
        project = resolve.GetProjectManager().GetCurrentProject()
        return {
            "connected": True,
            "product": resolve.GetProductName(),
            "version": resolve.GetVersionString(),
            "project": project.GetName() if project else None,
        }

    @capability("resolve.build_reel@1")
    def build_reel(
        self,
        ctx: Context,
        otio_path: str,
        timeline_name: str,
        sf_id: str,
        src_width: int,
        src_height: int,
        media_dir: str | None = None,
        copy_source: bool = True,
    ) -> dict[str, Any]:
        plan = reel_otio.read_plan(otio_path)
        keep = _Durable(Path(media_dir)) if media_dir else None
        ctx.progress(0.05, "Łączenie z Resolve")
        resolve, project, mp = _require(connect())
        existing = _find_timeline(project, timeline_name)
        if existing is not None:  # idempotent: same reel version -> same timeline
            project.SetCurrentTimeline(existing)
            resolve.OpenPage("edit")
            return {"timeline": timeline_name, "project": project.GetName(), "created": False}

        folder = _ensure_bin(mp, "StudioFlow")
        ctx.progress(0.2, "Import do Media Pool")
        source_path = plan["video"][0]["path"]
        if keep is not None:
            ctx.progress(0.1, "Kopiowanie mediów do folderu klienta")
            if copy_source:
                source_path = keep(source_path)
            for g in plan.get("graphics", []):
                g["path"] = keep(g["path"])
        src_clip = _import(mp, folder, source_path, sf_id)
        lut = (plan["meta"].get("color") or {}).get("lut")
        if lut:
            lut = keep(lut) if keep is not None else lut  # absolute path that outlives the cache
            if hasattr(project, "RefreshLUTList"):
                project.RefreshLUTList()

        ctx.progress(0.4, "Tworzenie timeline'u 9:16")
        mp.SetCurrentFolder(folder)
        tl = mp.CreateEmptyTimeline(timeline_name)
        if tl is None:
            raise PluginError("Resolve nie utworzył timeline'u", code="resolve_failed")
        project.SetCurrentTimeline(tl)
        fps = plan["fps"]
        fps_text = str(int(fps)) if fps.denominator == 1 else f"{float(fps):.3f}"
        for key, value in (
            ("useCustomSettings", "1"),
            ("timelineResolutionWidth", str(plan["width"])),
            ("timelineResolutionHeight", str(plan["height"])),
            ("timelineFrameRate", fps_text),
            ("timelineInputResMismatchBehavior", "scaleToFit"),
        ):
            if not tl.SetSetting(key, value):
                ctx.log(f"Resolve odrzucił ustawienie {key}={value}", level="warning")

        start = int(tl.GetStartFrame())
        warnings: list[str] = []
        for track_index, layer in enumerate(plan["video"], start=1):
            if track_index > int(tl.GetTrackCount("video") or 0):
                tl.AddTrack("video")
            # One timeline clip per kept piece (a rough cut): every cut stays editable in Resolve.
            infos = []
            for piece in layer.get("segments") or [layer]:
                info = {
                    "mediaPoolItem": src_clip,
                    "startFrame": piece["start_frame"],
                    "endFrame": piece["start_frame"] + piece["frames"] - 1,
                    "trackIndex": track_index,
                    "recordFrame": start + piece.get("record_frame", 0),
                }
                if track_index > 1 or not plan.get("audio"):
                    info["mediaType"] = 1  # video only; audio comes with the bottom layer
                infos.append(info)
            items = mp.AppendToTimeline(infos) or []
            video_items = [it for it in items if it and it.GetTrackTypeAndIndex()[0] == "video"]
            if not video_items:
                raise PluginError("Resolve nie wstawił klipu na oś", code="append_failed")
            if len(video_items) < len(infos):
                warnings.append(f"{layer['role']}: wstawiono {len(video_items)} z {len(infos)} części")
            pieces = layer.get("segments") or [layer]
            for item, piece in zip(video_items, pieces, strict=False):
                crop = piece.get("crop") or layer["crop"]  # the punch-in changes it per piece
                props = transform_for(crop, layer["slot"], src_width, src_height, plan["width"], plan["height"])
                for key, value in props.items():
                    if not item.SetProperty(key, value) and f"{layer['role']}: {key}" not in warnings:
                        warnings.append(f"{layer['role']}: {key}")
                if lut and not _set_lut(item, lut) and "lut" not in warnings:
                    warnings.append("lut")
            ctx.progress(0.4 + 0.15 * track_index, f"Warstwa {layer['role']}")

        for g in plan.get("graphics", []):
            # Full-frame clips with alpha: placed 1:1, no transform needed.
            track_index = len(plan["video"]) + int(g.get("lane", 1))
            while track_index > int(tl.GetTrackCount("video") or 0):
                tl.AddTrack("video")
            clip = _import(mp, folder, g["path"], sf_id)
            placed = mp.AppendToTimeline(
                [
                    {
                        "mediaPoolItem": clip,
                        "startFrame": 0,
                        "endFrame": g["frames"] - 1,
                        "trackIndex": track_index,
                        "recordFrame": start + g["record_frame"],
                        "mediaType": 1,
                    }
                ]
            )
            if not placed:
                warnings.append(f"grafika {g.get('id')}: nie wstawiono")

        tl.AddMarker(0, "Purple", "StudioFlow", f"Rolka {timeline_name}", 1, f"sf:{sf_id}")
        missed = _add_markers(tl, plan.get("markers") or [], sf_id, taken={0})
        if missed:
            warnings.append(f"markery: nie wstawiono {missed}")
        resolve.OpenPage("edit")
        if "lut" in warnings:
            warnings.remove("lut")
            warnings.append(f"Kolor S-Log3: Resolve nie przyjął LUT-a, nałóż go ręcznie na klipy: {lut}")
        if warnings:
            ctx.log("Nie ustawiono właściwości: " + ", ".join(warnings), level="warning")
        ctx.progress(1.0, "Gotowe w Resolve")
        return {"timeline": timeline_name, "project": project.GetName(), "created": True, "warnings": warnings}
