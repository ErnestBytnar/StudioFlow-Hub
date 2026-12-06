"""StudioFlow Hub - Etap 0 - benchmark transkrypcji (faster-whisper) na RTX 4060.

Mierzy dla kilku konfiguracji: czas ladowania, czas transkrypcji, szybkosc wzgledem
czasu rzeczywistego, szczytowe zuzycie VRAM (NVML) i zapisuje transkrypty z czasami slow.

  python whisper_bench.py --audio audio_16k.wav --out DIR
"""

from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import os
import platform
import threading
import time
import traceback
from pathlib import Path


def add_cuda_dll_dirs() -> list[str]:
    """pip-installed CUDA libs (nvidia-cublas-cu12, nvidia-cudnn-cu12) live in site-packages/nvidia/*/bin."""
    added = []
    for pkg in ("nvidia.cublas", "nvidia.cudnn", "nvidia.cuda_runtime", "nvidia.cuda_nvrtc"):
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
                added.append(bin_dir)
    return added


DLL_DIRS = add_cuda_dll_dirs()

import ctranslate2  # noqa: E402
from faster_whisper import WhisperModel, decode_audio  # noqa: E402

try:
    import pynvml  # from nvidia-ml-py

    pynvml.nvmlInit()
    NVML = pynvml.nvmlDeviceGetHandleByIndex(0)
except Exception:  # noqa: BLE001
    pynvml = None
    NVML = None


def vram_used_mb() -> float | None:
    if NVML is None:
        return None
    return round(pynvml.nvmlDeviceGetMemoryInfo(NVML).used / 1024**2)


class VramPeak:
    def __init__(self) -> None:
        self.peak = vram_used_mb() or 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self) -> None:
        while not self._stop.is_set():
            used = vram_used_mb()
            if used:
                self.peak = max(self.peak, used)
            time.sleep(0.2)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=2)


CONFIGS = [
    # name, model, device, compute_type, audio_limit_s, extra transcribe kwargs
    ("turbo_cuda_int8", "large-v3-turbo", "cuda", "int8_float16", None, {}),
    ("large-v3_cuda_int8", "large-v3", "cuda", "int8_float16", None, {}),
    ("turbo_cuda_fp16", "large-v3-turbo", "cuda", "float16", None, {}),
    ("turbo_cuda_int8_prompt_wypelniacze", "large-v3-turbo", "cuda", "int8_float16", None,
     {"initial_prompt": "Yyy, no więc, eee, jakby, wiesz, yyy, mmm, no i tak."}),
    ("turbo_cpu_int8_8watkow", "large-v3-turbo", "cpu", "int8", 120, {}),
]


def run_config(name, model_name, device, compute_type, limit_s, extra, audio, out_dir: Path) -> dict:
    result = {"nazwa": name, "model": model_name, "urzadzenie": device, "typ_obliczen": compute_type}
    print(f"\n== {name} ==", flush=True)
    if limit_s:
        audio = audio[: int(limit_s * 16000)]
    duration = len(audio) / 16000
    result["audio_s"] = round(duration, 1)
    baseline = vram_used_mb()
    result["vram_przed_mb"] = baseline
    try:
        with VramPeak() as peak:
            t0 = time.perf_counter()
            kwargs = {"device": device, "compute_type": compute_type}
            if device == "cpu":
                kwargs["cpu_threads"] = 8
            model = WhisperModel(model_name, **kwargs)
            result["ladowanie_s"] = round(time.perf_counter() - t0, 1)
            print(f"  model zaladowany w {result['ladowanie_s']} s", flush=True)

            t0 = time.perf_counter()
            segments, info = model.transcribe(audio, language="pl", word_timestamps=True, beam_size=5, **extra)
            segs = []
            for seg in segments:
                segs.append({
                    "start": round(seg.start, 2), "end": round(seg.end, 2), "tekst": seg.text.strip(),
                    "slowa": [{"s": round(w.start, 2), "e": round(w.end, 2), "w": w.word, "p": round(w.probability, 3)} for w in (seg.words or [])],
                })
                print(f"  {seg.end:7.1f}s / {duration:.0f}s  {seg.text.strip()[:70]}", flush=True)
            elapsed = time.perf_counter() - t0
        result["transkrypcja_s"] = round(elapsed, 1)
        result["x_czasu_rzeczywistego"] = round(duration / elapsed, 1) if elapsed else None
        result["vram_szczyt_mb"] = peak.peak
        result["vram_przyrost_mb"] = (peak.peak - baseline) if baseline is not None else None
        words = [w for s in segs for w in s["slowa"]]
        result["liczba_slow"] = len(words)
        result["srednia_pewnosc_slow"] = round(sum(w["p"] for w in words) / len(words), 3) if words else None
        fillers = [w["w"].strip(" ,.").lower() for w in words if w["w"].strip(" ,.").lower() in {"yyy", "eee", "yy", "ee", "mmm", "hmm", "eh", "ehm", "y", "e"}]
        result["wykryte_wypelniacze"] = len(fillers)
        result["ok"] = True
        (out_dir / f"transkrypt_{name}.json").write_text(json.dumps(segs, ensure_ascii=False, indent=1), encoding="utf-8")
        (out_dir / f"transkrypt_{name}.txt").write_text("\n".join(s["tekst"] for s in segs), encoding="utf-8")
        del model
    except Exception as exc:  # noqa: BLE001
        result["ok"] = False
        result["blad"] = f"{type(exc).__name__}: {exc}"
        result["trace"] = traceback.format_exc(limit=4)
        print(f"  BLAD: {result['blad']}", flush=True)
    gc.collect()
    time.sleep(2)
    print(f"  -> {result.get('x_czasu_rzeczywistego')}x RT, VRAM szczyt {result.get('vram_szczyt_mb')} MB "
          f"(+{result.get('vram_przyrost_mb')} MB)", flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = {
        "python": platform.python_version(),
        "ctranslate2": ctranslate2.__version__,
        "cuda_urzadzenia": ctranslate2.get_cuda_device_count(),
        "dll_dirs": len(DLL_DIRS),
        "nvml": NVML is not None,
    }
    try:
        env["typy_obliczen_cuda"] = sorted(ctranslate2.get_supported_compute_types("cuda"))
    except Exception as exc:  # noqa: BLE001
        env["typy_obliczen_cuda"] = f"blad: {exc}"
    if NVML is not None:
        gpu_name = pynvml.nvmlDeviceGetName(NVML)
        env["gpu"] = gpu_name.decode() if isinstance(gpu_name, bytes) else gpu_name
        env["vram_calkowity_mb"] = round(pynvml.nvmlDeviceGetMemoryInfo(NVML).total / 1024**2)
    print(json.dumps(env, ensure_ascii=False, indent=1), flush=True)

    audio = decode_audio(args.audio, sampling_rate=16000)
    results = {"srodowisko": env, "audio_s": round(len(audio) / 16000, 1), "wyniki": []}
    out_file = out_dir / "whisper_wyniki.json"
    for cfg in CONFIGS:
        if cfg[2] == "cuda" and not env["cuda_urzadzenia"]:
            results["wyniki"].append({"nazwa": cfg[0], "ok": False, "blad": "brak CUDA"})
            continue
        results["wyniki"].append(run_config(*cfg, audio=audio, out_dir=out_dir))
        out_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n  Test transkrypcji zakonczony.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
