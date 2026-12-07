"""Child process running faster-whisper. Output: Transcript@1 (times in integer milliseconds)."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from fractions import Fraction


def add_cuda_dll_dirs() -> None:
    """pip-installed CUDA libraries live in site-packages/nvidia/*/bin on Windows."""
    for pkg in ("nvidia.cublas", "nvidia.cudnn", "nvidia.cuda_runtime"):
        try:
            spec = importlib.util.find_spec(pkg)
        except (ImportError, ValueError):
            spec = None
        if not spec or not spec.submodule_search_locations:
            continue
        for loc in spec.submodule_search_locations:
            bin_dir = os.path.join(loc, "bin")
            if os.path.isdir(bin_dir):
                os.add_dll_directory(bin_dir)
                os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")


def read_wav_16k(path: str):  # -> numpy float32 array
    """Read the 16 kHz mono PCM WAV made by ffmpeg (no PyAV: avoids version clashes)."""
    import wave

    import numpy as np

    with wave.open(path, "rb") as w:
        if w.getframerate() != 16000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError("expected 16 kHz mono 16-bit WAV")
        data = w.readframes(w.getnframes())
    return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0


def cuda_compute_type() -> str:
    """Best quantized type the GPU supports (RTX 4060: int8_float16; older cards: float16/int8)."""
    import ctranslate2

    supported = ctranslate2.get_supported_compute_types("cuda")
    for ct in ("int8_float16", "float16", "int8", "float32"):
        if ct in supported:
            return ct
    return "float32"


def ms(seconds: float) -> int:
    """ASR float seconds -> exact integer milliseconds (rational time, rate 1000)."""
    return round(Fraction(str(seconds)) * 1000)


def main() -> int:
    job = json.loads(open(sys.argv[1], encoding="utf-8").read())
    if job["device"] == "cuda":
        add_cuda_dll_dirs()
    from faster_whisper import WhisperModel

    compute = cuda_compute_type() if job["device"] == "cuda" else "int8"
    print(f"Urządzenie: {job['device']}, typ obliczeń: {compute}", flush=True)
    kwargs = {"device": job["device"], "compute_type": compute}
    if job["device"] == "cpu":
        kwargs["cpu_threads"] = job["threads"]
    model = WhisperModel(job["model"], **kwargs)
    audio = read_wav_16k(job["audio"])
    duration = len(audio) / 16000 or 1.0
    full_ms = ms(duration)
    # Only these parts of the recording (Clip Radar: candidates), else the whole file.
    parts = [(max(0, int(a)), min(full_ms, int(b))) for a, b in job.get("ranges") or [(0, full_ms)]]
    parts = [(a, b) for a, b in parts if b - a >= 500]
    total = sum(b - a for a, b in parts) or 1
    words, segs = [], []
    language = job["language"] or None
    done = 0
    for a, b in parts:
        segments, info = model.transcribe(
            audio[a * 16 : b * 16],  # 16 samples per millisecond
            language=language,
            word_timestamps=True,
            beam_size=5,
            vad_filter=True,
            initial_prompt=job["glossary"] or None,
            condition_on_previous_text=False,
        )
        language = language or info.language
        for seg in segments:
            for w in seg.words or []:
                text = w.word.strip()
                if not text:
                    continue
                start = a + ms(w.start)
                words.append({"text": text, "start_ms": start, "end_ms": max(a + ms(w.end), start + 1),
                              "p": round(w.probability, 3)})  # fmt: skip
            segs.append({"start_ms": a + ms(seg.start), "end_ms": a + ms(seg.end), "text": seg.text.strip()})
            print(f"PROGRESS {min(1.0, (done + ms(seg.end)) / total):.4f}", flush=True)
        done += b - a
    result = {
        "schema": "Transcript@1",
        "language": language or "",
        "duration_ms": full_ms,
        "ranges": [[a, b] for a, b in parts] if job.get("ranges") else None,
        "model": job["model"],
        "device": job["device"],
        "words": words,
        "segments": segs,
    }
    with open(job["out"], "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
