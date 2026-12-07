"""transcribe@1 with faster-whisper.

GPU policy (ARCHITEKTURA §2.6, measured in Etap 0): Resolve uses up to 7.1 GB of the
8 GB VRAM, so while Resolve runs we transcribe on the CPU. The GPU is used only when
Resolve is closed and enough VRAM is free. ASR runs in a child process, so a native
crash on the GPU (seen once in Etap 0) falls back to the CPU instead of failing.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.procs import run_tool

NEED_VRAM_MB = 2500
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def resolve_running() -> bool:
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Resolve.exe", "/NH"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=_NO_WINDOW,
            check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "resolve.exe" in out.lower()


def free_vram_mb() -> int | None:
    try:
        import pynvml

        pynvml.nvmlInit()
        try:
            info = pynvml.nvmlDeviceGetMemoryInfo(pynvml.nvmlDeviceGetHandleByIndex(0))
            return int(info.free / 1024**2)
        finally:
            pynvml.nvmlShutdown()
    except Exception:  # noqa: BLE001 - no NVIDIA / no NVML
        return None


def choose_device(setting: str, ctx: Context) -> str:
    if setting in ("cpu", "cuda"):
        return setting
    if resolve_running():
        ctx.log("Resolve jest uruchomiony: transkrypcja na CPU, żeby nie zabierać mu pamięci karty")
        return "cpu"
    free = free_vram_mb()
    if free is not None and free >= 2 * NEED_VRAM_MB:
        return "cuda"
    ctx.log(f"Za mało wolnej pamięci karty ({free} MB) albo brak NVIDIA: CPU")
    return "cpu"


class WhisperPlugin(Plugin):
    @capability("transcribe@1")
    def transcribe(
        self,
        ctx: Context,
        path: str,
        in_ms: int = 0,
        out_ms: int | None = None,
        language: str = "pl",
        glossary: str = "",
        ranges: list[list[int]] | None = None,  # only these [start_ms, end_ms] parts (relative to in_ms)
    ) -> dict[str, Any]:
        audio = ctx.output_path("audio_16k.wav")
        args = [ctx.tool("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-ss", f"{in_ms / 1000:.3f}"]
        if out_ms is not None:
            args += ["-t", f"{(out_ms - in_ms) / 1000:.3f}"]
        args += ["-i", path, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(audio)]
        ctx.progress(0.02, "Wyodrębnianie dźwięku")
        run_tool(ctx, args, error_message="Nie udało się wyodrębnić dźwięku")

        device = choose_device(str(ctx.settings.get("device", "auto")), ctx)
        model = str(ctx.settings.get("model", "large-v3-turbo"))
        result = self._run_child(ctx, audio, device, model, language, glossary, ranges)
        if result is None and device == "cuda":
            ctx.log("Transkrypcja na GPU nie powiodła się – ponawiam na CPU", level="warning")
            device = "cpu"
            result = self._run_child(ctx, audio, device, model, language, glossary, ranges)
        if result is None:
            raise PluginError("Transkrypcja nie powiodła się (szczegóły w logu zadania)", code="asr_failed")
        transcript = ctx.output_path("transcript.json")
        transcript.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        audio.unlink(missing_ok=True)
        return {
            "transcript_path": str(transcript),
            "language": result["language"],
            "device": device,
            "model": model,
            "words": len(result["words"]),
        }

    def _run_child(
        self,
        ctx: Context,
        audio: Path,
        device: str,
        model: str,
        language: str,
        glossary: str,
        ranges: list[list[int]] | None = None,
    ) -> dict[str, Any] | None:
        job = ctx.output_path(f"asr_{device}.json")
        out = ctx.output_path(f"asr_{device}_result.json")
        job.write_text(
            json.dumps(
                {
                    "audio": str(audio),
                    "out": str(out),
                    "device": device,
                    "model": model,
                    "language": language,
                    "glossary": glossary,
                    "threads": int(ctx.settings.get("threads", 8)),
                    "ranges": ranges,
                }
            ),
            encoding="utf-8",
        )
        ctx.progress(
            0.05,
            f"Ładowanie modelu {model} ({'karta' if device == 'cuda' else 'CPU'})"
            " – za pierwszym razem pobieranie ~1,5 GB",
        )
        # stdin=DEVNULL: inheriting the worker's stdin pipe (read by another thread) blocks the
        # child's startup on Windows (synchronous pipe handles serialize I/O).
        proc = subprocess.Popen(
            [sys.executable, "-m", "asr_child", str(job)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=_NO_WINDOW,
        )
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("PROGRESS "):
                try:
                    frac = float(line.split()[1])
                except (IndexError, ValueError):
                    continue
                ctx.progress(0.1 + 0.88 * frac, "Transkrypcja")
            elif line:
                ctx.log(line)
            if ctx.cancelled:
                proc.kill()
                ctx.check_cancelled()
        proc.wait()
        if proc.returncode != 0 or not out.exists():
            ctx.log(f"Proces ASR ({device}) zakończył się kodem {proc.returncode}", level="warning")
            return None
        return json.loads(out.read_text(encoding="utf-8"))
