"""Join several camera files into one source without re-encoding (FFmpeg concat, stream copy).

Only files recorded with the same settings can be joined that way (same codec, size, frame
rate, pixel format, rotation and audio); otherwise the user gets a clear message instead of
a slow, lossy re-encode of 4K 10-bit material.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# What must match between the files, with the label used in the error message.
KEYS = {
    "vcodec": "kodek obrazu",
    "size": "rozdzielczość",
    "fps": "liczba klatek",
    "pix_fmt": "format pikseli",
    "rotation": "obrót",
    "acodec": "kodek dźwięku",
    "audio_rate": "próbkowanie dźwięku",
}


def signature(probe: dict[str, Any]) -> dict[str, Any]:
    """Settings of a file that must match for a stream-copy join (from ffprobe JSON)."""
    streams = probe.get("streams") or []
    v = next(
        (s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")),
        None,
    )
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        return {"vcodec": None}
    rotation = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rotation = round(float(sd["rotation"])) % 360
    return {
        "vcodec": v.get("codec_name"),
        "size": f"{v.get('width')}x{v.get('height')}",
        "fps": v.get("r_frame_rate"),
        "pix_fmt": v.get("pix_fmt"),
        "rotation": rotation,
        "acodec": a.get("codec_name") if a else None,
        "audio_rate": a.get("sample_rate") if a else None,
    }


def mismatch(signatures: list[dict[str, Any]], names: list[str]) -> str | None:
    """Polish description of the first difference, or None when the files can be joined."""
    first = signatures[0]
    for sig, name in zip(signatures[1:], names[1:], strict=True):
        for key, label in KEYS.items():
            if sig.get(key) != first.get(key):
                return f"{name}: {label} {sig.get(key)} zamiast {first.get(key)} (jak w {names[0]})"
    return None


def concat_list(paths: list[Path]) -> str:
    """FFmpeg concat demuxer script; single quotes in paths are escaped the ffconcat way."""
    lines = ["ffconcat version 1.0"]
    for p in paths:
        quoted = str(p.resolve()).replace("'", "'\\''")
        lines.append(f"file '{quoted}'")
    return "\n".join(lines) + "\n"
