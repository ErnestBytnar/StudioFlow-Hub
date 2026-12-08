import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from reel_plugin import ReelPlugin
from studioflow_sdk import reel_otio
from studioflow_sdk.testing import RecordingContext, find_tools, invoke

TOOLS = find_tools()
needs_ffmpeg = pytest.mark.skipif("ffmpeg" not in TOOLS, reason="ffmpeg not downloaded")

# Shared with apps/desktop/src/lib/camera.test.ts: (move in ms at 25 fps, reel ms, zoom).
MOVE = {"start_ms": 400, "end_ms": 2600, "zoom": 1.5, "ease_in_ms": 480, "ease_out_ms": 400}
VECTORS = [(0, 1.0), (400, 1.0), (520, 1.0781), (640, 1.25), (880, 1.5), (2000, 1.5), (2400, 1.25), (2600, 1.0)]


@pytest.mark.parametrize(("ms", "zoom"), VECTORS)
def test_camera_curve_vectors(ms, zoom):
    move = reel_otio.camera_frames([MOVE], Fraction(25))[0]
    assert reel_otio.camera_zoom(move, ms * 25 / 1000) == pytest.approx(zoom, abs=1e-4)


def test_short_move_shares_its_time_between_easing_in_and_out():
    move = reel_otio.camera_frames([{**MOVE, "end_ms": 800}], Fraction(25))[0]
    assert (move["frames"], move["in"] + move["out"]) == (10, 10)


def _src(dest: Path) -> Path:
    """Vertical test pattern with fine detail, so a wrong crop shows."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "testsrc2=s=1080x1920:r=25:d=3", "-f", "lavfi", "-i", "sine=d=3",
         "-c:v", "libx264", "-crf", "10", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(dest)],
        check=True,
    )  # fmt: skip
    return dest


def _gray(video: str, vf: str) -> bytes:
    return subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-i", video, "-vf", f"{vf},scale=108:192:flags=area",
         "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip


def _diff(a: bytes, b: bytes) -> float:
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


@needs_ffmpeg
def test_smooth_zoom_matches_a_static_crop_frame_by_frame(tmp_path: Path):
    src = _src(tmp_path / "Łódź kamera" / "ujęcie 1.mp4")
    media = {"width": 1080, "height": 1920, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    plugin = ReelPlugin()
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "compose", tools=TOOLS), title="Kamera",
        source_path=str(src), media=media, in_ms=0, out_ms=3000, spec={"layout": "full"},
        segments=[[0, 1500], [1500, 3000]], camera=[{**MOVE, "target": "speaker"}],
    )  # fmt: skip
    plan = reel_otio.read_plan(comp["otio_path"])
    parts = [(p["record_frame"], p["frames"], bool(p.get("camera"))) for p in plan["video"][0]["segments"]]
    # the move (frames 10..65) cuts both pieces: still, moving, moving, still
    assert parts == [(0, 10, False), (10, 28, True), (38, 27, True), (65, 10, False)]
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "render", tools=TOOLS),
                 otio_path=comp["otio_path"], encoder="libx264")  # fmt: skip
    move = reel_otio.camera_frames([MOVE], Fraction(25))[0]
    for n in (5, 13, 22, 40, 62, 70):
        crop = reel_otio.zoom_crop({"x": 0, "y": 0, "w": 1080, "h": 1920}, reel_otio.camera_zoom(move, n))
        ref = _gray(str(src), f"select='eq(n,{n})',crop={crop['w']}:{crop['h']}:{crop['x']}:{crop['y']}")
        got = _gray(out["path"], f"select='eq(n,{n})'")
        assert _diff(got, ref) < 6, n  # same picture (encoding noise only)
    wrong = _gray(str(src), "select='eq(n,40)'")  # no zoom at the peak: clearly different
    assert _diff(_gray(out["path"], "select='eq(n,40)'"), wrong) > 12
