import json
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest
from motion_plugin import MotionPlugin, Server, frame_span
from studioflow_sdk.testing import RecordingContext, find_tools, invoke

ENGINE = Path(__file__).resolve().parents[3] / "apps" / "desktop" / "dist" / "motion.html"


def test_frame_span_is_exact():
    assert frame_span(1000, 3000, Fraction(25)) == (25, 50)
    assert frame_span(0, 1001, Fraction(30000, 1001)) == (0, 30)


def test_server_serves_only_the_build_and_job_files(tmp_path):
    web = tmp_path / "dist"
    web.mkdir()
    (web / "motion.html").write_text("x", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("no", encoding="utf-8")
    logo = tmp_path / "Łódź logo ąę.png"
    logo.write_bytes(b"png")
    s = Server(web)
    url = s.asset_url(str(logo))
    assert s.resolve(url) == logo
    assert s.resolve("https://sf.render/motion.html") == (web / "motion.html").resolve()
    assert s.resolve("https://sf.render/../secret.txt") is None
    assert s.resolve("https://sf.render/sf-asset/7.png") is None


@pytest.mark.skipif(not ENGINE.is_file(), reason="UI not built (pnpm run build)")
def test_renders_templates_to_prores_with_alpha(tmp_path):
    tools = find_tools()
    if "ffmpeg" not in tools:
        pytest.skip("no ffmpeg")
    data = tmp_path / "prices ąę.json"
    data.write_text(json.dumps({"prices": [[i, 100 + (i % 7) * 3 + i] for i in range(60)], "days": "30"}), "utf-8")
    items = [
        {"id": "a1", "template": "big_number", "params": {"value": "82k", "label": "BTC"},
         "start_ms": 0, "end_ms": 1200, "x": 0.5, "y": 0.6, "w": 0.6, "anim_in": "zoom_blur", "anim_out": "pop"},
        {"id": "b2", "template": "chart", "asset_id": "c1", "files": {"data": str(data)}, "params": {},
         "start_ms": 400, "end_ms": 1600, "x": 0.5, "y": 0.7, "w": 0.84, "anim_in": "slide_up", "anim_out": "fade"},
    ]  # fmt: skip
    ctx = RecordingContext(tmp_path / "out", tools=tools)
    out = invoke(MotionPlugin(), "motion.render@1", ctx, items=items, fps={"num": 25, "den": 1},
                 out_w=1080, out_h=1920, engine=str(ENGINE), brand={"accent": "#FFD400"})  # fmt: skip
    clips = out["clips"]
    assert [(c["start_frame"], c["frames"]) for c in clips] == [(0, 30), (10, 30)]
    probe = subprocess.run(
        [tools["ffprobe"], "-v", "error", "-show_entries", "stream=width,height,pix_fmt,nb_frames", "-of", "json",
         clips[0]["path"]], capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    st = json.loads(probe.stdout)["streams"][0]
    assert (st["width"], st["height"]) == (1080, 1920)
    assert st["pix_fmt"].startswith("yuva444")
    # Middle frame has visible pixels where the number is, and transparency elsewhere.
    raw = subprocess.run(
        [tools["ffmpeg"], "-v", "error", "-i", clips[0]["path"], "-vf", r"select=eq(n\,20),scale=108:192",
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True,
        stdin=subprocess.DEVNULL,
    ).stdout  # fmt: skip
    alpha = raw[3::4]
    assert max(alpha) > 200
    assert alpha[0] == 0
