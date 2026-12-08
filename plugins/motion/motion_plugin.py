"""sf.motion: animated reel graphics from the Hub's motion engine, rendered in headless Edge.

The engine (apps/desktop/src/motion, built into the UI as ``motion.html``) is the same code that
draws the editor preview, so the render matches the preview frame for frame. Each graphic
becomes a full-frame ProRes 4444 clip with alpha; only the area the graphic can cover is
transferred from the browser and FFmpeg pads it to the frame.
"""

from __future__ import annotations

import base64
import mimetypes
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.plugin import Cancelled

ORIGIN = "https://sf.render"
BATCH = 24  # frames per browser round trip (PNGs of a batch are encoded in parallel)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
ROLES = ("main", "base", "reveal", "data")
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
SHUTTER_MARGIN_MS = 120  # motion blur draws slightly earlier sub-frames


def clip_spans(items: list[dict[str, Any]], lengths: dict[str, int]) -> dict[str, tuple[int, int]]:
    """Clip time span (ms) to extract per video asset: every item's ``from_ms`` .. ``from_ms`` +
    its length. A span that runs past the end loops (the engine wraps clip time), so the whole
    clip is taken then."""
    spans: dict[str, tuple[int, int]] = {}
    for it in items:
        aid = it.get("asset_id")
        if not aid or aid not in lengths:
            continue
        length = lengths[aid]
        start = max(0, int((it.get("params") or {}).get("from_ms") or 0))
        if length > 0:
            start %= length
        end = start + int(it["end_ms"]) - int(it["start_ms"]) + SHUTTER_MARGIN_MS
        lo, hi = spans.get(aid, (start, end))
        lo, hi = min(lo, start), max(hi, end)
        if length > 0 and hi > length:
            lo, hi = 0, length
        spans[aid] = (max(0, lo - SHUTTER_MARGIN_MS), hi)
    return spans


def _empty_png(w: int, h: int) -> bytes:
    """Fully transparent RGBA PNG (stdlib only)."""
    import struct
    import zlib

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\x00" + bytes(w * 4) for _ in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    sig = b"\x89PNG\r\n\x1a\n"
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


def frame_span(start_ms: int, end_ms: int, fps: Fraction) -> tuple[int, int]:
    """(start_frame, frame_count) on the reel's frame grid (exact rational math)."""
    start = round(Fraction(start_ms, 1000) * fps)
    end = round(Fraction(end_ms, 1000) * fps)
    return start, max(1, end - start)


class Server:
    """Answers the page's requests: the engine build and the library files of this job only."""

    def __init__(self, web_dir: Path) -> None:
        self.web_dir = web_dir.resolve()
        self.files: dict[str, Path] = {}

        self.dirs: dict[str, Path] = {}

    def asset_url(self, path: str) -> str:
        key = str(len(self.files))
        self.files[key] = Path(path)
        return f"{ORIGIN}/sf-asset/{key}{Path(path).suffix}"

    def dir_url(self, folder: Path) -> str:
        """URL prefix of a folder of extracted clip frames (file names are appended)."""
        key = str(len(self.dirs))
        self.dirs[key] = folder.resolve()
        return f"{ORIGIN}/sf-dir/{key}/"

    def resolve(self, url: str) -> Path | None:
        path = unquote(urlparse(url).path)
        if path.startswith("/sf-asset/"):
            return self.files.get(Path(path[len("/sf-asset/") :]).stem)
        if path.startswith("/sf-dir/"):
            key, _, name = path[len("/sf-dir/") :].partition("/")
            folder = self.dirs.get(key)
            if folder is None or not name or "/" in name or "\\" in name:
                return None
            f = (folder / name).resolve()
            return f if f.is_relative_to(folder) else None
        p = (self.web_dir / path.lstrip("/")).resolve()
        return p if p.is_relative_to(self.web_dir) and p.is_file() else None

    def handle(self, route: Any) -> None:
        p = self.resolve(route.request.url)
        if p is None or not p.is_file():
            route.fulfill(status=404, body="")
            return
        mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if p.suffix == ".js":
            mime = "text/javascript"
        route.fulfill(status=200, body=p.read_bytes(), headers={"Content-Type": mime})


def launch(pw: Any) -> Any:
    """Installed Microsoft Edge (every Windows 10/11), Chrome as a fallback: nothing to download."""
    errors = []
    for channel in ("msedge", "chrome"):
        try:
            return pw.chromium.launch(channel=channel, headless=True, args=["--disable-gpu", "--mute-audio"])
        except Exception as exc:  # noqa: BLE001 - try the next browser
            errors.append(f"{channel}: {str(exc).splitlines()[0]}")
    raise PluginError(
        "Nie znaleziono przeglądarki Microsoft Edge do renderu grafik. Zainstaluj lub zaktualizuj Edge.",
        code="no_browser",
        details="; ".join(errors),
    )


class MotionPlugin(Plugin):
    @capability("motion.render@1")
    def render(
        self,
        ctx: Context,
        items: list[dict[str, Any]],
        fps: dict[str, int],
        out_w: int,
        out_h: int,
        engine: str,
        brand: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not items:
            return {"clips": []}
        page_file = Path(engine)
        if not page_file.is_file():
            raise PluginError(
                "Brak zbudowanego silnika grafik (motion.html). Zbuduj interfejs: pnpm run build.",
                code="engine_missing",
                details=engine,
            )
        from playwright.sync_api import sync_playwright

        rate = Fraction(int(fps["num"]), int(fps["den"]))
        server = Server(page_file.parent)
        assets: dict[str, dict[str, str]] = {}
        clips: dict[str, Path] = {}
        for it in items:
            main = (it.get("files") or {}).get("main")
            if it.get("asset_id") and main and Path(main).suffix.lower() in VIDEO_EXT and Path(main).is_file():
                clips[it["asset_id"]] = Path(main)
                continue
            if it.get("asset_id") and it.get("files"):
                assets.setdefault(it["asset_id"], {})
                for role in ROLES:
                    path = it["files"].get(role)
                    if path and Path(path).is_file():
                        assets[it["asset_id"]][role] = server.asset_url(path)
            # Lists (ranking, tier list) show several logos: asset id -> {role: path}.
            for aid, files in (it.get("extra_files") or {}).items():
                for role, path in files.items():
                    if role in ROLES and Path(path).is_file():
                        assets.setdefault(aid, {})[role] = server.asset_url(path)
        job_items = [{k: v for k, v in it.items() if k not in ("files", "extra_files")} for it in items]
        videos = self._clip_frames(ctx, clips, items, rate, server)

        ctx.progress(0.02, "Uruchamianie silnika grafik (Edge)")
        clips_out = []
        with sync_playwright() as pw:
            browser = launch(pw)
            try:
                page = browser.new_page(viewport={"width": 64, "height": 64})
                page.route(f"{ORIGIN}/**", server.handle)
                page.goto(f"{ORIGIN}/{page_file.name}")
                page.wait_for_function("() => window.sfMotion && window.sfMotion.ready", timeout=30000)
                info = page.evaluate(
                    "job => window.sfMotion.load(job)",
                    {
                        "items": job_items,
                        "brand": brand or {},
                        "outW": int(out_w),
                        "outH": int(out_h),
                        "fps": float(rate),
                        "assets": assets,
                        "videos": videos,
                    },
                )
                for i, item in enumerate(items):
                    ctx.check_cancelled()
                    dest = ctx.output_path(f"m{i:02d}_{str(item['id'])[:8]}.mov")
                    clips_out.append(
                        self._render_item(ctx, page, i, item, info["bounds"][i], rate, out_w, out_h, dest, len(items))
                    )
                st = page.evaluate("() => window.sfMotion.stats")
                ctx.log(
                    f"Silnik: {st['frames']} klatek (bez zmian: {st['held']}), rysowanie {st['draw'] / 1000:.1f} s, "
                    f"odczyt {st['read'] / 1000:.1f} s, kodowanie {st['encode'] / 1000:.1f} s"
                )
            finally:
                browser.close()
        return {"clips": clips_out}

    def _clip_frames(
        self, ctx: Context, clips: dict[str, Path], items: list[dict[str, Any]], fps: Fraction, server: Server
    ) -> dict[str, dict[str, Any]]:
        """Frames of the library clips the graphics show, at the reel's frame rate (JPEG): only the
        part of each clip the graphics use. The page loads them as it draws."""
        if not clips:
            return {}
        lengths = {aid: self._length_ms(ctx, path) for aid, path in clips.items()}
        out: dict[str, dict[str, Any]] = {}
        for n, (aid, (lo, hi)) in enumerate(clip_spans(items, lengths).items()):
            ctx.check_cancelled()
            ctx.progress(0.01, f"Klatki klipu {n + 1}/{len(clips)}")
            folder = ctx.output_path(f"clip_{n:02d}")
            folder.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [ctx.tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                 "-ss", f"{lo / 1000:.3f}", "-i", str(clips[aid]), "-t", f"{(hi - lo) / 1000:.3f}",
                 "-vf", f"fps={fps.numerator}/{fps.denominator}", "-q:v", "3", "-start_number", "0",
                 str(folder / "%05d.jpg")],
                check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                creationflags=_NO_WINDOW,
            )  # fmt: skip
            count = len(list(folder.glob("*.jpg")))
            if count == 0:
                ctx.log(f"Klip {clips[aid].name}: brak klatek w zakresie {lo}-{hi} ms")
                continue
            out[aid] = {"base": server.dir_url(folder), "first_ms": lo, "length_ms": lengths[aid],
                        "fps": float(fps), "count": count}  # fmt: skip
        return out

    @staticmethod
    def _length_ms(ctx: Context, path: Path) -> int:
        res = subprocess.run(
            [ctx.tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            check=False, capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW,
        )  # fmt: skip
        try:
            return int(float(res.stdout.strip()) * 1000)
        except ValueError:
            return 0

    def _render_item(
        self,
        ctx: Context,
        page: Any,
        index: int,
        item: dict[str, Any],
        bounds: dict[str, int] | None,
        fps: Fraction,
        out_w: int,
        out_h: int,
        dest: Path,
        total: int,
    ) -> dict[str, Any]:
        start_ms = int(item["start_ms"])
        start_f, frames = frame_span(start_ms, int(item["end_ms"]), fps)
        b = bounds or {"x": 0, "y": 0, "w": 2, "h": 2}
        empty = _empty_png(b["w"], b["h"])
        prev = empty
        rate = f"{fps.numerator}/{fps.denominator}"
        args = [
            ctx.tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
            "-f", "image2pipe", "-c:v", "png", "-framerate", rate, "-i", "-",
            "-vf", f"pad={int(out_w)}:{int(out_h)}:{b['x']}:{b['y']}:color=black@0.0",
            # prores_aw: same ProRes 4444 with alpha, ~9x faster than prores_ks (full-frame clips).
            "-c:v", "prores_aw", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-vendor", "apl0",
            str(dest),
        ]  # fmt: skip
        with tempfile.TemporaryFile() as err:
            proc = subprocess.Popen(
                args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err, creationflags=_NO_WINDOW
            )
            assert proc.stdin is not None
            try:
                for f0 in range(0, frames, BATCH):
                    if ctx.cancelled:
                        raise Cancelled()
                    times = [start_ms + float(Fraction(i) / fps * 1000) for i in range(f0, min(frames, f0 + BATCH))]
                    encoded = (
                        [""] * len(times)
                        if bounds is None
                        else page.evaluate("([i, ts]) => window.sfMotion.frames(i, ts)", [index, times])
                    )
                    for s in encoded:
                        # "=" repeats the previous frame (a graphic holding still), "" is empty.
                        # Each frame is a PNG of the graphic's area; FFmpeg pads it to the full frame.
                        prev = prev if s == "=" else base64.b64decode(s) if s else empty
                        proc.stdin.write(prev)
                    ctx.progress(
                        (index + min(1.0, (f0 + BATCH) / frames)) / total,
                        f"Grafika {index + 1}/{total}: {item.get('template', 'image')}",
                    )
                proc.stdin.close()
                proc.wait()
            except (Cancelled, BrokenPipeError, OSError) as exc:
                proc.kill()
                proc.wait()
                if isinstance(exc, Cancelled):
                    raise
            if proc.returncode != 0:
                err.seek(0)
                raise PluginError(
                    "Nie udało się wyrenderować grafiki",
                    code="ffmpeg_failed",
                    details=err.read().decode("utf-8", "replace")[-2000:],
                )
        return {"id": item["id"], "path": str(dest), "start_frame": start_f, "frames": frames}
