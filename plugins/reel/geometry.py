"""9:16 layouts: output slots and source crops (pixels). Pure functions, no I/O.

Regions are normalized (0..1) rectangles on the *displayed* source frame
(after rotation), as drawn by the user in the UI.
"""

from __future__ import annotations

from typing import Any

OUT_W, OUT_H = 1080, 1920
LAYOUTS = ("face_chart", "single", "full")


def _even(v: float) -> int:
    return max(2, round(v / 2) * 2)


def slots(spec: dict[str, Any], out_w: int = OUT_W, out_h: int = OUT_H) -> list[dict[str, Any]]:
    """Ordered layers (bottom first) with their role, region key and output slot."""
    layout = spec.get("layout", "face_chart")
    if layout == "face_chart":
        split = min(0.8, max(0.2, float(spec.get("split", 0.42))))
        top_h = _even(out_h * split)
        top_role, bottom_role = ("chart", "face") if spec.get("order") == "chart_top" else ("face", "chart")
        return [
            {"role": bottom_role, "slot": {"x": 0, "y": top_h, "w": out_w, "h": out_h - top_h}},
            {"role": top_role, "slot": {"x": 0, "y": 0, "w": out_w, "h": top_h}},
        ]
    if layout in ("single", "full"):
        return [{"role": "main", "slot": {"x": 0, "y": 0, "w": out_w, "h": out_h}}]
    raise ValueError(f"unknown layout {layout}")


def fit_crop(region: dict[str, float] | None, src_w: int, src_h: int, aspect: float) -> dict[str, int]:
    """Pixel crop with exactly ``aspect`` (w/h) around ``region``'s centre, kept inside the frame.

    Without a region: the largest centred crop (cover).
    """
    if region:
        cx = (float(region["x"]) + float(region["w"]) / 2) * src_w
        cy = (float(region["y"]) + float(region["h"]) / 2) * src_h
        w = float(region["w"]) * src_w
        h = w / aspect
        if h < float(region["h"]) * src_h:  # keep the drawn height fully visible
            h = float(region["h"]) * src_h
            w = h * aspect
    else:
        cx, cy = src_w / 2, src_h / 2
        w, h = (src_w, src_w / aspect) if src_w / src_h <= aspect else (src_h * aspect, src_h)
    # Shrink to fit the frame, preserving aspect.
    scale = min(1.0, src_w / w, src_h / h)
    w, h = w * scale, h * scale
    x = min(max(0.0, cx - w / 2), src_w - w)
    y = min(max(0.0, cy - h / 2), src_h - h)
    cw, ch = min(_even(w), src_w - src_w % 2), min(_even(h), src_h - src_h % 2)
    cx_, cy_ = round(x), round(y)
    cx_ = min(cx_, src_w - cw)
    cy_ = min(cy_, src_h - ch)
    return {"x": max(0, cx_), "y": max(0, cy_), "w": cw, "h": ch}


def layers(spec: dict[str, Any], src_w: int, src_h: int) -> list[dict[str, Any]]:
    out_w = int(spec.get("output", {}).get("width", OUT_W))
    out_h = int(spec.get("output", {}).get("height", OUT_H))
    regions = spec.get("regions", {}) or {}
    result = []
    for layer in slots(spec, out_w, out_h):
        slot = layer["slot"]
        region = None if spec.get("layout") == "full" else regions.get(layer["role"])
        crop = fit_crop(region, src_w, src_h, slot["w"] / slot["h"])
        result.append({**layer, "crop": crop})
    return result
