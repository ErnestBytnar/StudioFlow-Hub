"""Probe media files (ffprobe) and extract preview frames."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.procs import run_tool
from studioflow_sdk.timecode import parse_fps


def summarize_probe(data: dict[str, Any], path: str) -> dict[str, Any]:
    streams = data.get("streams", [])
    video = next(
        (s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise PluginError("Plik nie zawiera obrazu wideo", code="no_video")
    rotation = 0
    for sd in video.get("side_data_list", []) or []:
        if "rotation" in sd:
            rotation = round(float(sd["rotation"])) % 360
    w, h = int(video["width"]), int(video["height"])
    disp_w, disp_h = (h, w) if rotation in (90, 270) else (w, h)
    fps = parse_fps(video.get("avg_frame_rate") or "0/1")
    r_fps = parse_fps(video.get("r_frame_rate") or "0/1")
    if fps == 0:
        fps = r_fps
    # Snap near-standard rates (VFR phone/stream recordings) to the exact NTSC/PAL value.
    for std in (
        Fraction(24000, 1001),
        Fraction(24),
        Fraction(25),
        Fraction(30000, 1001),
        Fraction(30),
        Fraction(50),
        Fraction(60000, 1001),
        Fraction(60),
    ):
        if fps and abs(fps - std) / std < Fraction(1, 200):
            fps = std
            break
    duration_s = Fraction(str(data.get("format", {}).get("duration") or video.get("duration") or "0"))
    return {
        "path": path,
        "width": disp_w,
        "height": disp_h,
        "coded_width": w,
        "coded_height": h,
        "rotation": rotation,
        "fps": {"num": fps.numerator, "den": fps.denominator},
        "vfr": bool(r_fps and fps and abs(r_fps - fps) / fps > Fraction(1, 100)),
        "duration_ms": round(duration_s * 1000),
        "vcodec": video.get("codec_name"),
        "profile": video.get("profile"),
        "pix_fmt": video.get("pix_fmt"),
        "acodec": audio.get("codec_name") if audio else None,
        "has_audio": audio is not None,
        "audio_rate": int(audio.get("sample_rate", 0)) if audio else 0,
        # Camera clock at the start of the recording (UTC by the MP4 spec; Sony writes local time
        # marked as UTC on some firmwares - checked by the brother, dla-brata §8).
        "creation_time": (data.get("format", {}).get("tags") or {}).get("creation_time"),
    }


class MediaPlugin(Plugin):
    @capability("media.probe@1")
    def probe(self, ctx: Context, path: str) -> dict[str, Any]:
        if not Path(path).is_file():
            raise PluginError(f"Nie znaleziono pliku: {path}", code="not_found")
        out = run_tool(
            ctx,
            [ctx.tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
            error_message="ffprobe nie odczytał pliku",
        )
        return summarize_probe(json.loads(out), path)

    @capability("media.frame@1")
    def frame(self, ctx: Context, path: str, at_ms: int = 0, max_width: int = 1280) -> dict[str, Any]:
        dest = ctx.output_path("frame.jpg")
        seconds = f"{at_ms / 1000:.3f}"  # ffmpeg argument boundary
        run_tool(
            ctx,
            [
                ctx.tool("ffmpeg"),
                "-hide_banner",
                "-nostdin",
                "-y",
                "-ss",
                seconds,
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                f"scale='min({max_width},iw)':-2",
                "-q:v",
                "3",
                str(dest),
            ],
            error_message="Nie udało się pobrać klatki",
        )
        if not dest.exists():
            raise PluginError("Nie udało się pobrać klatki (zbyt późny czas?)", code="no_frame")
        return {"path": str(dest)}
