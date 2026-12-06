import pytest
from media_plugin import MediaPlugin
from studioflow_sdk.testing import RecordingContext, find_tools, invoke, make_test_video

TOOLS = find_tools()
pytestmark = pytest.mark.skipif("ffmpeg" not in TOOLS, reason="ffmpeg not downloaded")


def test_probe_and_frame(tmp_path):
    src = make_test_video(tmp_path / "Kraków ćwiczenie.mp4", seconds=2, fps="30000/1001")
    ctx = RecordingContext(tmp_path / "out", tools=TOOLS)
    info = invoke(MediaPlugin(), "media.probe@1", ctx, path=str(src))
    assert (info["width"], info["height"]) == (1920, 1080)
    assert info["fps"] == {"num": 30000, "den": 1001}
    assert info["has_audio"] and isinstance(info["duration_ms"], int)
    frame = invoke(MediaPlugin(), "media.frame@1", ctx, path=str(src), at_ms=500)
    assert frame["path"].endswith("frame.jpg")
