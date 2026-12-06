"""Render a graphic placed on the reel as a full-frame clip with alpha (ProRes 4444).

Full frame (output size) so the clip lines up 1:1 in both compilers: FFmpeg overlays it
at 0,0 and Resolve places it without any transform.
"""

from __future__ import annotations

import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any

import anim
from PIL import Image
from studioflow_sdk import Context, PluginError
from studioflow_sdk.plugin import Cancelled

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def frame_span(start_ms: int, end_ms: int, fps: Fraction) -> tuple[int, int]:
    """(start_frame, frame_count) on the reel's frame grid (exact rational math)."""
    start = round(Fraction(start_ms, 1000) * fps)
    end = round(Fraction(end_ms, 1000) * fps)
    return start, max(1, end - start)


class ItemPainter:
    def __init__(self, item: dict[str, Any], out_w: int, out_h: int) -> None:
        self.item, self.out_w, self.out_h = item, out_w, out_h
        files = item["files"]
        main = Image.open(files.get("base") or files["main"]).convert("RGBA")
        tw = max(2, round(float(item["w"]) * out_w))
        th = max(2, round(tw * main.height / main.width))
        self.size = (tw, th)
        self.base = main.resize(self.size, Image.Resampling.LANCZOS)
        rev = files.get("reveal")
        self.reveal = Image.open(rev).convert("RGBA").resize(self.size, Image.Resampling.LANCZOS) if rev else None

    def layer(self, st: anim.State) -> Image.Image | None:
        if st.alpha <= 0.001 or st.scale <= 0.01:
            return None
        im = self.base.copy()
        if self.reveal is not None:
            cut = round(self.size[0] * st.reveal)
            if cut > 0:
                part = self.reveal.crop((0, 0, cut, self.size[1]))
                im.alpha_composite(part, (0, 0))
        if abs(st.scale - 1) > 1e-3:
            sw = max(1, round(self.size[0] * st.scale))
            sh = max(1, round(self.size[1] * st.scale))
            im = im.resize((sw, sh), Image.Resampling.BILINEAR)
        if st.alpha < 0.999:
            a = im.getchannel("A").point(lambda v, k=st.alpha: round(v * k))
            im.putalpha(a)
        return im

    def frame(self, st: anim.State) -> bytes:
        canvas = Image.new("RGBA", (self.out_w, self.out_h), (0, 0, 0, 0))
        im = self.layer(st)
        if im is not None:
            cx = (float(self.item["x"]) + st.dx) * self.out_w
            cy = (float(self.item["y"]) + st.dy) * self.out_h
            canvas.paste(im, (round(cx - im.width / 2), round(cy - im.height / 2)))
        return canvas.tobytes()


def render_item(
    ctx: Context, ffmpeg: str, item: dict[str, Any], fps: Fraction, out_w: int, out_h: int, dest: Path
) -> dict[str, Any]:
    start_f, frames = frame_span(int(item["start_ms"]), int(item["end_ms"]), fps)
    dur_ms = float(Fraction(frames) / fps * 1000)
    painter = ItemPainter(item, out_w, out_h)
    rate = f"{fps.numerator}/{fps.denominator}"
    args = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{out_w}x{out_h}", "-r", rate, "-i", "-",
        "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-vendor", "apl0",
        str(dest),
    ]  # fmt: skip
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err,
                                creationflags=_NO_WINDOW)  # fmt: skip
        assert proc.stdin is not None
        prev_state: anim.State | None = None
        prev_bytes = b""
        try:
            for i in range(frames):
                if ctx.cancelled:
                    raise Cancelled()
                st = anim.state(float(Fraction(i) / fps * 1000), dur_ms, item["anim_in"], item["anim_out"])
                if st != prev_state:
                    prev_bytes, prev_state = painter.frame(st), st
                proc.stdin.write(prev_bytes)
            proc.stdin.close()
            proc.wait()
        except (Cancelled, BrokenPipeError, OSError) as exc:
            proc.kill()
            proc.wait()
            if isinstance(exc, Cancelled):
                raise
        if proc.returncode != 0:
            err.seek(0)
            raise PluginError("Nie udało się wyrenderować grafiki", code="ffmpeg_failed",
                              details=err.read().decode("utf-8", "replace")[-2000:])  # fmt: skip
    return {"id": item["id"], "path": str(dest), "start_frame": start_f, "frames": frames}
