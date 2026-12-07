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
    )
    rctx = RecordingContext(tmp_path / "render ż", tools=TOOLS)
    out = invoke(plugin, "reel.render@1", rctx, otio_path=comp["otio_path"], file_name="rolka.mp4")
    streams = probe(out["path"])
    v = next(s for s in streams if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in streams)
    assert abs(float(v["duration"]) - 2.0) < 0.1
    assert any(m == "progress" for m, _ in rctx.events)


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
        {"id": "captions", "path": str(box), "start_frame": 0, "frames": 10},  # caption layer -> top track
    ]
    plugin = ReelPlugin()
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "c", tools=TOOLS), title="G", source_path=str(src),
        media=media, in_ms=0, out_ms=3000, spec={"layout": "full"}, graphics=graphics,
    )  # fmt: skip
    plan = reel_otio.read_plan(comp["otio_path"])
    assert sorted((g["id"], g["record_frame"], g["lane"]) for g in plan["graphics"]) == [
        ("a", 25, 1),
        ("b", 30, 2),
        ("captions", 0, 3),
    ]
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "r", tools=TOOLS), otio_path=comp["otio_path"])
    r_before = _pixel(out["path"], 0.6, 250, 250)
    r_during = _pixel(out["path"], 1.4, 250, 250)
    r_after = _pixel(out["path"], 2.2, 250, 250)
    assert r_during[0] > 200 and r_during[1] < 60, r_during
    assert not (r_before[0] > 200 and r_before[1] < 60), r_before
    assert not (r_after[0] > 200 and r_after[1] < 60), r_after


def _color_thirds(dest: Path) -> Path:
    """3 s at 25 fps: red, then green, then blue (one second each), with a tone."""
    graph = (
        "color=c=red:s=1920x1080:r=25:d=1[a];color=c=lime:s=1920x1080:r=25:d=1[b];"
        "color=c=blue:s=1920x1080:r=25:d=1[c];[a][b][c]concat=n=3:v=1:a=0[v]"
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-filter_complex", graph,
         "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-map", "[v]", "-map", "0:a",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dest)],
        check=True,
    )  # fmt: skip
    return dest


def test_rough_cut_keeps_only_the_kept_pieces(tmp_path: Path):
    from studioflow_sdk import reel_otio

    src = _color_thirds(tmp_path / "surówka ą" / "Marek 01.mp4")
    media = {"width": 1920, "height": 1080, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    plugin = ReelPlugin()
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "c", tools=TOOLS), title="Cięcia", source_path=str(src),
        media=media, in_ms=0, out_ms=3000, spec={"layout": "full"}, segments=[[0, 1000], [2000, 3000]],
    )  # fmt: skip
    assert comp["duration_ms"] == 2000
    plan = reel_otio.read_plan(comp["otio_path"])
    assert [(p["start_frame"], p["frames"], p["record_frame"]) for p in plan["video"][0]["segments"]] == [
        (0, 25, 0),
        (50, 25, 25),
    ]
    assert plan["video"][0]["frames"] == 50 and len(plan["audio"]["segments"]) == 2
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "r", tools=TOOLS), otio_path=comp["otio_path"])
    v = next(s for s in probe(out["path"]) if s["codec_type"] == "video")
    assert abs(float(v["duration"]) - 2.0) < 0.1
    # The green middle second is cut: red until 1 s, then blue.
    red, blue = _pixel(out["path"], 0.5, 540, 960), _pixel(out["path"], 1.5, 540, 960)
    assert red[0] > 200 and red[2] < 60, red
    assert blue[2] > 200 and blue[1] < 60, blue
    last_red, first_blue = _pixel(out["path"], 0.96, 540, 960), _pixel(out["path"], 1.0, 540, 960)
    assert last_red[0] > 200 and first_blue[2] > 200, (last_red, first_blue)


def test_punch_in_on_every_other_piece(tmp_path: Path):
    from studioflow_sdk import reel_otio

    # Black frame with a white square in the middle: zooming in makes the square bigger.
    src = tmp_path / "kwadrat ż.mp4"
    graph = "color=c=black:s=1080x1920:r=25:d=3,drawbox=x=440:y=860:w=200:h=200:color=white:t=fill"
    subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", graph,
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(src)],
        check=True,
    )  # fmt: skip
    media = {"width": 1080, "height": 1920, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": False}
    plugin = ReelPlugin()
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "c", tools=TOOLS), title="Zoom", source_path=str(src),
        media=media, in_ms=0, out_ms=3000, spec={"layout": "full", "cut_zoom": 1.5},
        segments=[[0, 800], [1000, 1800], [2000, 2800]],
    )  # fmt: skip
    plan = reel_otio.read_plan(comp["otio_path"])
    crops = [p["crop"] for p in plan["video"][0]["segments"]]
    assert crops[0] == crops[2] == {"x": 0, "y": 0, "w": 1080, "h": 1920}
    assert crops[1] == {"x": 180, "y": 256, "w": 720, "h": 1280}
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "r", tools=TOOLS), otio_path=comp["otio_path"])
    # 120 px right of the square's edge: black at 100 %, white when zoomed in (square is 300 px wide).
    probe_x = 540 + 130
    assert _pixel(out["path"], 0.4, probe_x, 960)[0] < 60
    assert _pixel(out["path"], 1.2, probe_x, 960)[0] > 200  # second piece: zoomed
    assert _pixel(out["path"], 2.0, probe_x, 960)[0] < 60
