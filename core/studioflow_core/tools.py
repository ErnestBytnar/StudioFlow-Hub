"""Bundled external tools (FFmpeg, ffprobe, yt-dlp, Deno), downloaded on first start.

Kept out of the system PATH; plugins receive absolute paths through the SDK Context.
"""

from __future__ import annotations

import logging
import shutil
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    exes: tuple[str, ...]
    url: str
    is_zip: bool
    fallback: str | None = None


# FFmpeg 8.1 stable (NVENC needs NVIDIA driver >= 570); master build needs >= 610.
SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "ffmpeg",
        ("ffmpeg.exe", "ffprobe.exe"),
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n8.1-latest-win64-gpl-8.1.zip",
        True,
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    ),
    ToolSpec("yt-dlp", ("yt-dlp.exe",), "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe", False),
    ToolSpec(
        "deno",
        ("deno.exe",),
        "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip",
        True,
    ),
)


class ToolManager:
    def __init__(self, tools_dir: Path) -> None:
        self.tools_dir = tools_dir

    def _find(self, spec: ToolSpec, exe: str) -> Path | None:
        d = self.tools_dir / spec.name
        if not d.exists():
            return None
        return next(iter(sorted(d.rglob(exe))), None)

    def paths(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for spec in SPECS:
            for exe in spec.exes:
                p = self._find(spec, exe)
                if p:
                    out[exe.removesuffix(".exe")] = str(p)
        return out

    def missing(self) -> list[ToolSpec]:
        have = self.paths()
        return [s for s in SPECS if any(e.removesuffix(".exe") not in have for e in s.exes)]

    def install(self, spec: ToolSpec, progress: Callable[[float, str], None]) -> None:
        target = self.tools_dir / spec.name
        tmp = self.tools_dir / f".{spec.name}.download"
        if tmp.exists():
            shutil.rmtree(tmp)
        tmp.mkdir(parents=True)
        urls = [spec.url] + ([spec.fallback] if spec.fallback else [])
        last_exc: Exception | None = None
        for url in urls:
            try:
                dest = tmp / ("download.zip" if spec.is_zip else spec.exes[0])
                self._download(url, dest, lambda f: progress(f * 0.9, f"Pobieranie {spec.name}"))
                if spec.is_zip:
                    with zipfile.ZipFile(dest) as zf:
                        zf.extractall(tmp)
                    dest.unlink()
                if target.exists():
                    shutil.rmtree(target)
                tmp.rename(target)
                progress(1.0, f"{spec.name} gotowe")
                return
            except Exception as exc:  # noqa: BLE001 - try the fallback URL
                last_exc = exc
                log.warning("download %s failed: %s", url, exc)
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"Nie udało się pobrać {spec.name}: {last_exc}")

    @staticmethod
    def _download(url: str, dest: Path, progress: Callable[[float], None]) -> None:
        req = urllib.request.Request(url, headers={"User-Agent": "StudioFlow-Hub"})  # noqa: S310 - fixed https URLs
        with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as f:  # noqa: S310
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while chunk := resp.read(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    progress(done / total)
