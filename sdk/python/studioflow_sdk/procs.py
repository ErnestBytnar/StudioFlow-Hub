"""Run external tools (FFmpeg, yt-dlp) with argument lists, progress and cancellation."""

from __future__ import annotations

import subprocess
import threading
from collections import deque
from collections.abc import Callable, Sequence
from pathlib import Path

from studioflow_sdk.plugin import Cancelled, Context, PluginError

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_tool(
    ctx: Context,
    args: Sequence[str],
    *,
    on_line: Callable[[str], None] | None = None,
    on_err_line: Callable[[str], None] | None = None,
    cwd: Path | None = None,
    error_message: str = "Narzędzie zakończyło się błędem",
) -> str:
    """Run ``args`` (never through a shell). ``on_line`` receives stdout lines and
    ``on_err_line`` stderr lines (e.g. reports a filter prints to the log).

    Returns the stdout text. Raises PluginError with the stderr tail on failure.
    """
    ctx.log("$ " + " ".join(f'"{a}"' if " " in a else a for a in args), level="debug")
    proc = subprocess.Popen(
        list(args),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        cwd=str(cwd) if cwd else None,
        creationflags=_NO_WINDOW,
    )
    err_tail: deque[str] = deque(maxlen=40)
    out_lines: list[str] = []

    def read_err() -> None:
        assert proc.stderr is not None
        for raw in proc.stderr:
            line = raw.decode("utf-8", "replace").rstrip()
            err_tail.append(line)
            if on_err_line:
                on_err_line(line)

    t = threading.Thread(target=read_err, daemon=True)
    t.start()
    assert proc.stdout is not None
    try:
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            out_lines.append(line)
            if on_line:
                on_line(line)
            if ctx.cancelled:
                proc.kill()
                raise Cancelled()
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
        t.join(timeout=2)
    if ctx.cancelled:
        raise Cancelled()
    if proc.returncode != 0:
        tail = "\n".join(list(err_tail)[-12:])
        raise PluginError(f"{error_message} (kod {proc.returncode})", code="tool_failed", details=tail)
    return "\n".join(out_lines)


def run_ffmpeg(
    ctx: Context,
    args: Sequence[str],
    *,
    duration_s: float,
    label: str,
    cwd: Path | None = None,
    base: float = 0.0,
    span: float = 1.0,
    on_err_line: Callable[[str], None] | None = None,
) -> None:
    """Run ffmpeg with ``-progress pipe:1`` and map its progress to [base, base+span]."""
    full = [ctx.tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *args]

    def on_line(line: str) -> None:
        if line.startswith("out_time_us=") and duration_s > 0:
            try:
                done = int(line.split("=", 1)[1]) / 1_000_000
            except ValueError:
                return
            ctx.progress(base + span * min(1.0, done / duration_s), label)

    run_tool(
        ctx, full, on_line=on_line, on_err_line=on_err_line, cwd=cwd, error_message=f"FFmpeg: {label} nie powiodło się"
    )
