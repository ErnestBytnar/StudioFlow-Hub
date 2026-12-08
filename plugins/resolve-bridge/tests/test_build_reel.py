"""build_reel against a fake Resolve API (the real one needs Resolve Studio running)."""

from fractions import Fraction
from pathlib import Path

import bridge_plugin
import pytest
from studioflow_sdk import reel_otio
from studioflow_sdk.testing import RecordingContext, invoke


class FakeItem:
    def __init__(self, info):
        self.info = info
        self.props = {}

    def GetTrackTypeAndIndex(self):
        return ["video", self.info["trackIndex"]]

    def SetProperty(self, key, value):
        self.props[key] = value
        return True

    def SetLUT(self, node, path):
        self.lut = (node, path)
        return True


class FakeClip:
    def __init__(self, path):
        self.path = path

    def GetClipProperty(self, key):
        return self.path if key == "File Path" else ""

    def SetThirdPartyMetadata(self, meta):
        return True


class FakeFolder:
    def __init__(self, name):
        self.name, self.clips, self.subs = name, [], []

    def GetName(self):
        return self.name

    def GetSubFolderList(self):
        return self.subs

    def GetClipList(self):
        return self.clips


class FakeTimeline:
    def __init__(self, name):
        self.name, self.tracks, self.settings, self.markers = name, 1, {}, []

    def GetName(self):
        return self.name

    def SetSetting(self, key, value):
        self.settings[key] = value
        return True

    def GetStartFrame(self):
        return 90000

    def GetTrackCount(self, kind):
        return self.tracks

    def AddTrack(self, kind):
        self.tracks += 1

    def AddMarker(self, *args):
        if any(m[0] == args[0] for m in self.markers):
            return False  # like Resolve: one marker per frame
        self.markers.append(args)
        return True


class FakeMediaPool:
    def __init__(self):
        self.root, self.appended, self.placed, self.timeline = FakeFolder("root"), [], [], None

    def GetRootFolder(self):
        return self.root

    def AddSubFolder(self, parent, name):
        f = FakeFolder(name)
        parent.subs.append(f)
        return f

    def SetCurrentFolder(self, folder):
        self.folder = folder

    def ImportMedia(self, paths):
        clips = [FakeClip(p) for p in paths]
        self.folder.clips.extend(clips)
        return clips

    def CreateEmptyTimeline(self, name):
        self.timeline = FakeTimeline(name)
        return self.timeline

    def AppendToTimeline(self, infos):
        self.appended.extend(infos)
        items = [FakeItem(i) for i in infos]
        self.placed.extend(items)
        return items


class FakeProject:
    def __init__(self):
        self.mp, self.timelines = FakeMediaPool(), []

    def GetMediaPool(self):
        return self.mp

    def GetName(self):
        return "Projekt"

    def GetTimelineCount(self):
        return len(self.timelines)

    def SetCurrentTimeline(self, tl):
        if tl not in self.timelines:
            self.timelines.append(tl)
        return True


class FakeResolve:
    def __init__(self):
        self.project = FakeProject()

    def GetProjectManager(self):
        return self

    def GetCurrentProject(self):
        return self.project

    def OpenPage(self, page):
        return True


def test_rough_cut_pieces_become_separate_clips(tmp_path: Path, monkeypatch):
    import opentimelineio as otio

    src = tmp_path / "Łódź surówka" / "Marek 01.mp4"
    src.parent.mkdir()
    src.write_bytes(b"x")
    layer = {
        "role": "main",
        "crop": {"x": 0, "y": 0, "w": 1080, "h": 1920},
        "slot": {"x": 0, "y": 0, "w": 1080, "h": 1920},
    }
    tl = reel_otio.build_timeline(
        title="Cięcia", source=str(src), fps=Fraction(25), in_ms=0, out_ms=3000, layers=[layer], has_audio=True,
        out_w=1080, out_h=1920, extra={}, segments=[[0, 1000], [2000, 2600]], cut_zoom=1.2,
    )  # fmt: skip
    otio_path = tmp_path / "reel.otio"
    otio.adapters.write_to_file(tl, str(otio_path))
    fake = FakeResolve()
    monkeypatch.setattr(bridge_plugin, "connect", lambda: fake)
    out = invoke(
        bridge_plugin.ResolveBridge(), "resolve.build_reel@1", RecordingContext(tmp_path / "ctx"),
        otio_path=str(otio_path), timeline_name="Cięcia · SF 1", sf_id="r1", src_width=1080, src_height=1920,
    )  # fmt: skip
    assert out["created"] and not out["warnings"]
    placed = [(i["startFrame"], i["endFrame"], i["recordFrame"]) for i in fake.project.mp.appended]
    assert placed == [(0, 24, 90000), (50, 64, 90025)]
    assert all("mediaType" not in i for i in fake.project.mp.appended)  # audio comes with the video clips
    zooms = [item.props.get("ZoomX") for item in fake.project.mp.placed]
    assert zooms[0] is not None and zooms[1] > zooms[0] * 1.15  # second piece punched in


def test_slog3_lut_goes_on_every_camera_clip(tmp_path: Path, monkeypatch):
    import opentimelineio as otio

    src = tmp_path / "C0001.MP4"
    src.write_bytes(b"x")
    cube = tmp_path / "cache" / "slog3_to_rec709.cube"
    cube.parent.mkdir()
    cube.write_text("LUT_3D_SIZE 2", encoding="ascii")
    layer = {"role": "main", "crop": {"x": 0, "y": 0, "w": 1080, "h": 1920},
             "slot": {"x": 0, "y": 0, "w": 1080, "h": 1920}}  # fmt: skip
    tl = reel_otio.build_timeline(
        title="Kolor", source=str(src), fps=Fraction(25), in_ms=0, out_ms=3000, layers=[layer], has_audio=True,
        out_w=1080, out_h=1920, extra={"color": {"input": "slog3", "lut": str(cube)}},
        segments=[[0, 1000], [2000, 2600]],
    )  # fmt: skip
    otio_path = tmp_path / "reel.otio"
    otio.adapters.write_to_file(tl, str(otio_path))
    fake = FakeResolve()
    monkeypatch.setattr(bridge_plugin, "connect", lambda: fake)
    media_dir = tmp_path / "Marek" / "Resolve" / "Kolor"
    out = invoke(
        bridge_plugin.ResolveBridge(), "resolve.build_reel@1", RecordingContext(tmp_path / "ctx"),
        otio_path=str(otio_path), timeline_name="Kolor · SF 1", sf_id="r2", src_width=1080, src_height=1920,
        media_dir=str(media_dir),
    )  # fmt: skip
    assert not out["warnings"]
    luts = {item.lut for item in fake.project.mp.placed}
    assert luts == {(1, str(media_dir / "slog3_to_rec709.cube"))}  # the copy next to the media, not the cache
    assert (media_dir / "slog3_to_rec709.cube").exists()


def test_notes_become_markers_one_per_frame(tmp_path: Path, monkeypatch):
    import opentimelineio as otio

    src = tmp_path / "Klein stream.mp4"
    src.write_bytes(b"x")
    layer = {"role": "main", "crop": {"x": 0, "y": 0, "w": 1080, "h": 1920},
             "slot": {"x": 0, "y": 0, "w": 1080, "h": 1920}}  # fmt: skip
    notes = [
        {"id": "graphic-hook", "ms": 0, "duration_ms": 2400, "name": "Hook", "note": "Bitcoin w górę", "color": "Pink"},
        {"id": "cut-1000", "ms": 1000, "duration_ms": 0, "name": "Cięcie: dubel", "note": "Wycięto 1.0 s: no to",
         "color": "Red"},
        {"id": "check-c2", "ms": 1000, "duration_ms": 600, "name": "Sprawdź napisy", "note": "toncoin",
         "color": "Cyan"},
    ]  # fmt: skip
    tl = reel_otio.build_timeline(
        title="Markery", source=str(src), fps=Fraction(25), in_ms=0, out_ms=3000, layers=[layer], has_audio=True,
        out_w=1080, out_h=1920, extra={}, segments=[[0, 1000], [2000, 2600]], markers=notes,
    )  # fmt: skip
    otio_path = tmp_path / "reel.otio"
    otio.adapters.write_to_file(tl, str(otio_path))
    fake = FakeResolve()
    monkeypatch.setattr(bridge_plugin, "connect", lambda: fake)
    out = invoke(
        bridge_plugin.ResolveBridge(), "resolve.build_reel@1", RecordingContext(tmp_path / "ctx"),
        otio_path=str(otio_path), timeline_name="Markery · SF 1", sf_id="r3", src_width=1080, src_height=1920,
    )  # fmt: skip
    assert not out["warnings"]
    placed = fake.project.mp.timeline.markers
    # the reel marker keeps frame 0; the hook and the second marker on frame 25 move one frame on
    assert [(m[0], m[1], m[2], m[4], m[5]) for m in placed] == [
        (0, "Purple", "StudioFlow", 1, "sf:r3"),
        (1, "Pink", "Hook", 60, "sf:r3:graphic-hook"),
        (25, "Red", "Cięcie: dubel", 1, "sf:r3:cut-1000"),
        (26, "Cyan", "Sprawdź napisy", 15, "sf:r3:check-c2"),
    ]
    assert placed[2][3] == "Wycięto 1.0 s: no to"


def test_camera_move_is_a_jump_zoom_on_its_own_clip(tmp_path: Path, monkeypatch):
    import opentimelineio as otio

    src = tmp_path / "Marek ujęcie.mp4"
    src.write_bytes(b"x")
    layer = {"role": "main", "crop": {"x": 0, "y": 0, "w": 1080, "h": 1920},
             "slot": {"x": 0, "y": 0, "w": 1080, "h": 1920}}  # fmt: skip
    move = {"id": "cam1", "start_ms": 1000, "end_ms": 2000, "zoom": 1.25, "ease_in_ms": 300, "ease_out_ms": 300}
    tl = reel_otio.build_timeline(
        title="Kamera", source=str(src), fps=Fraction(25), in_ms=0, out_ms=3000, layers=[layer], has_audio=True,
        out_w=1080, out_h=1920, extra={}, camera=[move],
    )  # fmt: skip
    otio_path = tmp_path / "reel.otio"
    otio.adapters.write_to_file(tl, str(otio_path))
    fake = FakeResolve()
    monkeypatch.setattr(bridge_plugin, "connect", lambda: fake)
    out = invoke(
        bridge_plugin.ResolveBridge(), "resolve.build_reel@1", RecordingContext(tmp_path / "ctx"),
        otio_path=str(otio_path), timeline_name="Kamera · SF 1", sf_id="r4", src_width=1080, src_height=1920,
    )  # fmt: skip
    assert out["created"] and not out["warnings"]
    placed = [(i["startFrame"], i["endFrame"], i["recordFrame"]) for i in fake.project.mp.appended]
    assert placed == [(0, 24, 90000), (25, 49, 90025), (50, 74, 90050)]  # the move is its own clip
    zooms = [item.props.get("ZoomX") for item in fake.project.mp.placed]
    assert zooms[1] == pytest.approx(zooms[0] * 1.25, rel=0.01) and zooms[2] == pytest.approx(zooms[0])
