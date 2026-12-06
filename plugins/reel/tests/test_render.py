import json
import subprocess
from pathlib import Path

import pytest
from reel_plugin import ReelPlugin
from studioflow_sdk.testing import RecordingContext, find_tools, invoke, make_test_video

TOOLS = find_tools()
pytestmark = pytest.mark.skipif("ffmpeg" not in TOOLS, reason="ffmpeg not downloaded")


def probe(path):
    out = subprocess.run(
        [TOOLS["ffprobe"], "-v", "error", "-show_streams", "-of", "json", str(path)], capture_output=True, check=True
    ).stdout
    return json.loads(out)["streams"]


def test_compose_and_express_render_with_polish_path(tmp_path):
    src = make_test_video(tmp_path / "Łódź ąęśćż" / "VOD klienta.mp4", seconds=3)
    media = {"width": 1920, "height": 1080, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    spec = {
        "layout": "face_chart",
        "split": 0.42,
        "regions": {
            "face": {"x": 0.75, "y": 0.65, "w": 0.2, "h": 0.3},
            "chart": {"x": 0.05, "y": 0.05, "w": 0.6, "h": 0.9},
        },
    }
    captions = [
        {
            "id": "c1",
            "start_ms": 0,
            "end_ms": 1500,
            "words": [
                {"text": "Zażółć", "start_ms": 0, "end_ms": 700},
                {"text": "jaźń", "start_ms": 700, "end_ms": 1500},
            ],
        }
    ]
    plugin = ReelPlugin()
    ctx = RecordingContext(tmp_path / "compose", tools=TOOLS)
    comp = invoke(
        plugin,
        "reel.compose@1",
        ctx,
        title="Test",
        source_path=str(src),
        media=media,
        in_ms=500,
        out_ms=2500,
        spec=spec,
        captions=captions,
    )
    rctx = RecordingContext(tmp_path / "render ż", tools=TOOLS)
    out = invoke(plugin, "reel.render@1", rctx, otio_path=comp["otio_path"], file_name="rolka.mp4")
    streams = probe(out["path"])
    v = next(s for s in streams if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in streams)
    assert abs(float(v["duration"]) - 2.0) < 0.1
    assert any(m == "progress" for m, _ in rctx.events)

    octx = RecordingContext(tmp_path / "overlay", tools=TOOLS)
    ov = invoke(plugin, "captions.overlay@1", octx, otio_path=comp["otio_path"])
    ovs = probe(ov["path"])[0]
    assert ovs["codec_name"] == "prores" and ovs["pix_fmt"].startswith("yuva")


def _alpha_box(dest: Path, seconds: float) -> Path:
    graph = (
        f"color=c=black@0.0:s=1080x1920:d={seconds}:r=25,format=rgba,"
        "geq=r=255:g=0:b=0:a='255*between(X,100,399)*between(Y,100,399)'"
    )
    subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", graph,
         "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", str(dest)],
        check=True,
    )  # fmt: skip
    return dest


def _pixel(video: str, t: float, x: int, y: int) -> tuple[int, int, int]:
    raw = subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-ss", f"{t}", "-i", video, "-frames:v", "1",
         "-vf", f"crop=1:1:{x}:{y},format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return raw[0], raw[1], raw[2]


def test_graphics_overlay_timing_and_lanes(tmp_path: Path):
    from studioflow_sdk import reel_otio

    src = make_test_video(tmp_path / "src.mp4", seconds=3)
    media = {"width": 1920, "height": 1080, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    box = _alpha_box(tmp_path / "g ą.mov", 0.8)
    graphics = [
        {"id": "a", "path": str(box), "start_frame": 25, "frames": 20},
        {"id": "b", "path": str(box), "start_frame": 30, "frames": 10},  # overlaps "a" -> second lane
    ]
    plugin = ReelPlugin()
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "c", tools=TOOLS), title="G", source_path=str(src),
        media=media, in_ms=0, out_ms=3000, spec={"layout": "full"}, captions=[], graphics=graphics,
    )  # fmt: skip
    plan = reel_otio.read_plan(comp["otio_path"])
    assert sorted((g["id"], g["record_frame"], g["lane"]) for g in plan["graphics"]) == [("a", 25, 1), ("b", 30, 2)]
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "r", tools=TOOLS), otio_path=comp["otio_path"])
    r_before = _pixel(out["path"], 0.6, 250, 250)
    r_during = _pixel(out["path"], 1.4, 250, 250)
    r_after = _pixel(out["path"], 2.2, 250, 250)
    assert r_during[0] > 200 and r_during[1] < 60, r_during
    assert not (r_before[0] > 200 and r_before[1] < 60), r_before
    assert not (r_after[0] > 200 and r_after[1] < 60), r_after
