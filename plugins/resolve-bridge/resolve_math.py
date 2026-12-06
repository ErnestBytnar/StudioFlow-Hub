"""Map a source crop + output slot to Resolve TimelineItem transform properties.

Assumes the timeline's ``timelineInputResMismatchBehavior = scaleToFit`` (set explicitly
by the bridge), Pan/Tilt in timeline pixels (Tilt positive = up) and Crop in source pixels.
To be confirmed on the target machine at first use (ADR 0001).
"""

from __future__ import annotations

from typing import Any


def transform_for(
    crop: dict[str, int], slot: dict[str, int], src_w: int, src_h: int, tl_w: int, tl_h: int
) -> dict[str, float]:
    s0 = min(tl_w / src_w, tl_h / src_h)  # scaleToFit
    zoom = max(slot["w"] / (crop["w"] * s0), slot["h"] / (crop["h"] * s0))
    cx = crop["x"] + crop["w"] / 2
    cy = crop["y"] + crop["h"] / 2
    dx, dy = cx - src_w / 2, cy - src_h / 2
    slot_cx, slot_cy = slot["x"] + slot["w"] / 2, slot["y"] + slot["h"] / 2
    pan = (slot_cx - tl_w / 2) - dx * s0 * zoom
    tilt = (tl_h / 2 + dy * s0 * zoom) - slot_cy
    return {
        "ZoomX": round(zoom, 5),
        "ZoomY": round(zoom, 5),
        "Pan": round(pan, 3),
        "Tilt": round(tilt, 3),
        "CropLeft": float(crop["x"]),
        "CropRight": float(src_w - crop["x"] - crop["w"]),
        "CropTop": float(crop["y"]),
        "CropBottom": float(src_h - crop["y"] - crop["h"]),
    }


def project_point(
    x: float, y: float, props: dict[str, Any], src_w: int, src_h: int, tl_w: int, tl_h: int
) -> tuple[float, float]:
    """Where a source pixel lands on the timeline (inverse check used in tests)."""
    s0 = min(tl_w / src_w, tl_h / src_h)
    z = props["ZoomX"]
    return (tl_w / 2 + (x - src_w / 2) * s0 * z + props["Pan"], tl_h / 2 + (y - src_h / 2) * s0 * z - props["Tilt"])
