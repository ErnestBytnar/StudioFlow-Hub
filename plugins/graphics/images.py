"""Normalize any picture (PNG/JPG/WebP/GIF/SVG, file or bytes) to an RGBA PNG."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageOps
from studioflow_sdk import PluginError

SVG_SIZE = 1024


def _is_svg(data: bytes) -> bool:
    head = data[:2048].lstrip().lower()
    return head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in head)


def load_rgba(data: bytes, *, max_side: int = 2048) -> Image.Image:
    if _is_svg(data):
        import resvg_py

        svg = data.decode("utf-8", "replace")
        try:
            png = resvg_py.svg_to_bytes(svg_string=svg, width=SVG_SIZE)
        except ValueError as exc:
            raise PluginError("Nie udało się odczytać pliku SVG", code="bad_image", details=str(exc)) from exc
        data = bytes(png)
    try:
        im = Image.open(io.BytesIO(data))
        im.seek(0)  # animated GIF/WebP: first frame
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGBA")
    except Exception as exc:
        raise PluginError("To nie jest obsługiwany obraz (PNG, JPG, WebP, GIF, SVG)", code="bad_image") from exc
    bbox = im.getchannel("A").getbbox()
    if bbox is None:
        raise PluginError("Obraz jest całkowicie przezroczysty", code="bad_image")
    im = im.crop(bbox)  # trim transparent margins so placement matches what is visible
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return im


def save_png(im: Image.Image, path: Path) -> Path:
    im.save(path, "PNG", optimize=True)
    return path


def thumbnail(im: Image.Image, path: Path, size: int = 256) -> Path:
    t = im.copy()
    t.thumbnail((size, size), Image.Resampling.LANCZOS)
    t.save(path, "PNG")
    return path
