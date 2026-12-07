import re
import subprocess
from pathlib import Path

import audio
import color
import pytest
from reel_plugin import ReelPlugin
from studioflow_sdk.testing import RecordingContext, find_tools, invoke, make_test_video

TOOLS = find_tools()
needs_ffmpeg = pytest.mark.skipif("ffmpeg" not in TOOLS, reason="ffmpeg not downloaded")

# Shared with apps/desktop/src/lib/color.test.ts: the preview must match the LUT.
VECTORS = [
    ((0.0, 0.0, 0.0), 0.0, (0.0, 0.0, 0.0)),
    ((0.406393, 0.406393, 0.406393), 0.0, (0.4361, 0.4361, 0.4361)),  # 18 % grey (code value 420)
    ((0.155251, 0.155251, 0.155251), 0.0, (0.1053, 0.1053, 0.1053)),
    ((1.0, 1.0, 1.0), 0.0, (1.0, 1.0, 1.0)),
    ((0.55, 0.40, 0.35), 0.0, (0.7361, 0.3522, 0.2956)),  # skin-like: S-Gamut3.Cine matrix
    ((0.4064, 0.4064, 0.4064), 1.0, (0.5753, 0.5753, 0.5753)),  # +1 EV
]


@pytest.mark.parametrize(("rgb", "ev", "expected"), VECTORS)
def test_slog3_vectors(rgb, ev, expected):
    assert color.convert(rgb, ev) == pytest.approx(expected, abs=2e-4)


def test_cube_file_shape():
    text = color.cube_text(size=5)
    rows = [line for line in text.splitlines() if re.match(r"^[0-9.]+ [0-9.]+ [0-9.]+$", line)]
    assert "LUT_3D_SIZE 5" in text and len(rows) == 125
    assert rows[0] == "0.000000 0.000000 0.000000" and rows[-1] == "1.000000 1.000000 1.000000"


def test_loudnorm_report_parsing():
    log = [
        "[Parsed_loudnorm_0 @ 0000] ",
        "{",
        '\t"input_i" : "-27.31",',
        '\t"input_tp" : "-9.02",',
        '\t"input_lra" : "3.10",',
        '\t"input_thresh" : "-37.60",',
        '\t"output_i" : "-14.10",',
        '\t"target_offset" : "0.10"',
        "}",
    ]
    m = audio.parse_report(log)
    assert m == {"input_i": -27.31, "input_tp": -9.02, "input_lra": 3.1, "input_thresh": -37.6, "target_offset": 0.1}
    assert "measured_I=-27.31" in audio.normalize_filters(-14, m)[0]
    silent = [line.replace("-27.31", "-inf") for line in log]
    assert audio.parse_report(silent) is None


def _integrated(path: str) -> float:
    err = subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    ).stderr  # fmt: skip
    return float(re.findall(r"I:\s+(-?[0-9.]+) LUFS", err)[-1])


def _pixel(video: str, t: float, x: int, y: int) -> tuple[int, int, int]:
    raw = subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-ss", f"{t}", "-i", video, "-frames:v", "1",
         "-vf", f"crop=1:1:{x}:{y},format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return raw[0], raw[1], raw[2]


def _grey_clip(dest: Path) -> Path:
    """Flat S-Log3-like grey (8-bit 0x68 = 18 % grey) with a quiet tone, vertical like the camera."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "color=c=0x686868:s=1080x1920:r=25:d=3",
         "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=48000:d=3,volume=-14dB",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(dest)],
        check=True,
    )  # fmt: skip
    return dest


@needs_ffmpeg
def test_slog3_grade_and_loudness_in_express_render(tmp_path: Path):
    src = _grey_clip(tmp_path / "Łódź surówka" / "C0001 S-Log3.mp4")
    media = {"width": 1080, "height": 1920, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    spec = {
        "layout": "full",
        "color": {"input": "slog3", "exposure": 0.0},
        "audio": {"loudness": -14.0, "voice": True},
    }
    plugin = ReelPlugin()
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "compose", tools=TOOLS),
        title="Kolor", source_path=str(src), media=media, in_ms=0, out_ms=3000, spec=spec,
        segments=[[0, 1200], [1800, 3000]],
    )  # fmt: skip
    assert _integrated(str(src)) < -24  # the source really is quiet
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "render", tools=TOOLS),
                 otio_path=comp["otio_path"], encoder="libx264")  # fmt: skip
    assert out["graded"] and out["loudness"]["target"] == -14.0
    assert abs(_integrated(out["path"]) - -14.0) < 1.0
    expected = round(color.convert((0x68 / 255,) * 3)[0] * 255)
    r, g, b = _pixel(out["path"], 0.5, 540, 300)
    assert abs(r - expected) <= 4 and abs(g - expected) <= 4 and abs(b - expected) <= 4


@needs_ffmpeg
def test_no_settings_keep_the_old_render(tmp_path: Path):
    src = make_test_video(tmp_path / "src.mp4", seconds=2)
    media = {"width": 1920, "height": 1080, "fps": {"num": 25, "den": 1}, "duration_ms": 2000, "has_audio": True}
    plugin = ReelPlugin()
    comp = invoke(plugin, "reel.compose@1", RecordingContext(tmp_path / "c", tools=TOOLS), title="T",
                  source_path=str(src), media=media, in_ms=0, out_ms=2000, spec={"layout": "full"})  # fmt: skip
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "r", tools=TOOLS), otio_path=comp["otio_path"],
                 encoder="libx264")  # fmt: skip
    assert out["loudness"] is None and not out["graded"]
