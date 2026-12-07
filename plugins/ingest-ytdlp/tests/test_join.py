import json
import subprocess
from pathlib import Path

import pytest
from ingest_plugin import IngestPlugin
from studioflow_sdk import PluginError
from studioflow_sdk.testing import RecordingContext, find_tools, invoke

TOOLS = find_tools()
pytestmark = pytest.mark.skipif("ffmpeg" not in TOOLS, reason="ffmpeg not downloaded")


def clip(dest: Path, seconds: float, rate: int = 25, rotation: int = 90) -> Path:
    """Landscape-coded clip marked as portrait (like the ZV-E10 II), with a tone."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", f"testsrc2=s=640x360:r={rate}:d={seconds}",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-shortest", str(dest)],
        check=True,
    )  # fmt: skip
    if rotation:
        rotated = dest.with_name(f"rot {dest.name}")
        subprocess.run(
            [TOOLS["ffmpeg"], "-hide_banner", "-loglevel", "error", "-y", "-display_rotation", str(rotation),
             "-i", str(dest), "-c", "copy", str(rotated)],
            check=True,
        )  # fmt: skip
        rotated.replace(dest)
    return dest


def probe(path: str) -> dict:
    out = subprocess.run(
        [TOOLS["ffprobe"], "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return json.loads(out)


def test_takes_are_joined_in_order_without_reencoding(tmp_path: Path):
    folder = tmp_path / "Karta Marek's ąę"
    a, b = clip(folder / "C0001.MP4", 2), clip(folder / "C0002 ż.MP4", 3)
    out = invoke(
        IngestPlugin(), "ingest.source@1", RecordingContext(tmp_path / "ctx", tools=TOOLS),
        source={"kind": "files", "paths": [str(a), str(b)], "start": "0:00.5"},
    )  # fmt: skip
    assert out["original"] is False and out["parts"] == [str(a), str(b)]
    assert (out["in_ms"], out["trim_in_ms"]) == (0, 500)  # 10 s handle stops at the file start
    data = probe(out["path"])
    assert abs(float(data["format"]["duration"]) - 5.0) < 0.15
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    assert video["codec_name"] == "h264"  # copied, not re-encoded to something else
    rotation = [sd["rotation"] for sd in video.get("side_data_list", []) if "rotation" in sd]
    assert rotation and abs(rotation[0]) == 90, video.get("side_data_list")
    assert any(s["codec_type"] == "audio" for s in data["streams"])
    assert a.is_file() and b.is_file()  # originals untouched


def test_files_with_different_settings_are_refused(tmp_path: Path):
    a, b = clip(tmp_path / "a.mp4", 1), clip(tmp_path / "b.mp4", 1, rate=50)
    with pytest.raises(PluginError) as err:
        invoke(
            IngestPlugin(), "ingest.source@1", RecordingContext(tmp_path / "ctx", tools=TOOLS),
            source={"kind": "files", "paths": [str(a), str(b)]},
        )  # fmt: skip
    assert err.value.code == "join_mismatch" and "liczba klatek" in err.value.message
