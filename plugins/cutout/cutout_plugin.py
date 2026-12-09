"""sf.cutout: cuts the background out of a library picture (ADR 0007 §8, §11).

Model: BiRefNet-general-lite (MIT) as ONNX, the same file and pre/post-processing as rembg's
``birefnet-general-lite`` session. Runs on the CPU with a few threads, so Resolve keeps the GPU
and most of the processor while editing.
"""

from __future__ import annotations

import hashlib
import os
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from studioflow_sdk import Context, Plugin, PluginError, capability

try:  # TLS through the Windows certificate store
    import truststore

    truststore.inject_into_ssl()
except ImportError:  # pragma: no cover
    pass

MODEL_URL = (
    "https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-bb_swin_v1_tiny-epoch_232.onnx"
)
MODEL_MD5 = "4fab47adc4ff364be1713e97b7e66334"
MODEL_FILE = "birefnet-general-lite.onnx"
MODEL_BYTES = 224_005_088
SIZE = 1024
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
THREADS = 4


def model_path() -> Path:
    root = os.environ.get("SF_MODELS_DIR") or str(Path.home() / ".studioflow-models")
    return Path(root) / "cutout" / MODEL_FILE


def preprocess(img: Image.Image) -> np.ndarray:
    """NCHW float32 at 1024x1024, scaled by the brightest value and normalised (as rembg)."""
    im = img.convert("RGB").resize((SIZE, SIZE), Image.Resampling.LANCZOS)
    px = np.asarray(im)
    levels = np.arange(256, dtype=np.float64) / max(float(px.max()), 1e-6)
    out = np.empty((1, 3, SIZE, SIZE), dtype=np.float32)
    for c in range(3):
        out[0, c] = ((levels - MEAN[c]) / STD[c]).astype(np.float32)[px[:, :, c]]
    return out


def postprocess(raw: np.ndarray, size: tuple[int, int]) -> Image.Image:
    """Model output (logits) -> alpha mask of the picture's size. Near-empty and near-full
    values are snapped, so flat backgrounds do not keep a faint haze."""
    pred = 1 / (1 + np.exp(-raw[:, 0, :, :].astype(np.float64)))
    lo, hi = float(pred.min()), float(pred.max())
    pred = np.squeeze((pred - lo) / max(hi - lo, 1e-6))
    mask = Image.fromarray((pred * 255).astype("uint8"), mode="L").resize(size, Image.Resampling.LANCZOS)
    a = np.asarray(mask).astype(np.int32)
    a = np.clip((a - 12) * 255 // (243 - 12), 0, 255).astype("uint8")
    return Image.fromarray(a, mode="L")


def ensure_model(ctx: Context) -> Path:
    path = model_path()
    if path.is_file() and path.stat().st_size == MODEL_BYTES:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    md5 = hashlib.md5()  # noqa: S324 - integrity check against the published hash, not security
    ctx.progress(0.02, "Pobieranie modelu do wycinania tła (jednorazowo, ok. 224 MB)")
    req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "StudioFlow-Hub/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, part.open("wb") as out:  # noqa: S310 - fixed https URL
            done = 0
            while chunk := resp.read(1 << 20):
                ctx.check_cancelled()
                out.write(chunk)
                md5.update(chunk)
                done += len(chunk)
                ctx.progress(0.02 + 0.6 * done / MODEL_BYTES, f"Pobieranie modelu: {done >> 20}/{MODEL_BYTES >> 20} MB")
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise PluginError(
            "Nie udało się pobrać modelu (brak internetu?)", code="network", details=type(exc).__name__
        ) from exc
    if md5.hexdigest() != MODEL_MD5:
        part.unlink(missing_ok=True)
        raise PluginError("Pobrany model jest uszkodzony. Spróbuj jeszcze raz.", code="bad_model")
    part.replace(path)
    return path


class CutoutPlugin(Plugin):
    def __init__(self) -> None:
        super().__init__()
        self._session: Any = None

    def _model(self, ctx: Context) -> Any:
        if self._session is None:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = THREADS
            opts.inter_op_num_threads = 1
            self._session = ort.InferenceSession(str(ensure_model(ctx)), opts, providers=["CPUExecutionProvider"])
        return self._session

    @capability("image.cutout@1")
    def cutout(self, ctx: Context, source: str) -> dict[str, Any]:
        """PNG with the background made transparent (same size as the picture)."""
        if not Path(source).is_file():
            raise PluginError(f"Nie znaleziono pliku: {source}", code="not_found")
        try:
            img = Image.open(source)
            img.load()
        except OSError as exc:
            raise PluginError("To nie jest obraz", code="bad_image") from exc
        img = img.convert("RGBA")
        session = self._model(ctx)
        ctx.progress(0.7, "Wycinanie tła")
        raw = session.run(None, {session.get_inputs()[0].name: preprocess(img)})[0]
        mask = postprocess(raw, img.size)
        # Keep transparency the picture already had (e.g. a PNG logo).
        alpha = np.minimum(np.asarray(mask), np.asarray(img.getchannel("A")))
        img.putalpha(Image.fromarray(alpha, mode="L"))
        dest = ctx.output_path("cutout.png")
        img.save(dest)
        ctx.progress(1.0, "Gotowe")
        return {"path": str(dest), "width": img.width, "height": img.height}
