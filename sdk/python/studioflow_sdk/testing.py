"""Harness for testing plugins in-process (``sf plugin test`` uses the same code)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from studioflow_sdk.plugin import Context, Plugin


class RecordingContext(Context):
    def __init__(
        self, work_dir: Path, settings: dict[str, Any] | None = None, tools: dict[str, str] | None = None
    ) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        super().__init__(
            work_dir=work_dir,
            settings=settings or {},
            tools=tools or {},
            emit=lambda m, p: self.events.append((m, p)),
            cancel_event=threading.Event(),
        )

    def cancel(self) -> None:
        self._cancel.set()


def invoke(plugin: Plugin, capability: str, ctx: Context, **inputs: Any) -> Any:
    method = type(plugin).capabilities()[capability]
    plugin.warmup(ctx)
    return getattr(plugin, method)(ctx, **inputs)


def find_tools() -> dict[str, str]:
    """Locate tools downloaded by the core (``%LOCALAPPDATA%/StudioFlow/tools`` or ``SF_TOOLS_DIR``)."""
    import os

    base = Path(os.environ.get("SF_TOOLS_DIR") or Path(os.environ.get("LOCALAPPDATA", "")) / "StudioFlow" / "tools")
    found: dict[str, str] = {}
    for exe in ("ffmpeg.exe", "ffprobe.exe", "yt-dlp.exe", "deno.exe"):
        hit = next(iter(sorted(base.rglob(exe))), None) if base.exists() else None
        if hit:
            found[exe.removesuffix(".exe")] = str(hit)
    return found


def make_test_video(
    dest: Path, *, seconds: int = 4, size: str = "1920x1080", fps: str = "25", tools: dict[str, str] | None = None
) -> Path:
    """Synthetic clip (test pattern + tone) for plugin tests."""
    import subprocess

    tools = tools or find_tools()
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            tools["ffmpeg"],
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=s={size}:r={fps}:d={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=48000:d={seconds}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(dest),
        ],
        check=True,
    )
    return dest
