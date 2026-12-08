"""Full flow through the API with real plugins (uv venvs) and a fake transcription."""

import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from studioflow_sdk.testing import find_tools, make_test_video

from studioflow_core.api.app import create_app
from studioflow_core.config import Config
from studioflow_core.hub import Hub

FIXTURES = Path(__file__).parent / "fixtures" / "plugins"


@pytest.fixture
def client(tmp_path):
    cfg = Config(
        data_dir=tmp_path / "data",
        token="t",  # noqa: S106 - test session token
        extra_plugin_dirs=[FIXTURES],
        provider_preferences={"transcribe@1": "test.fake-transcribe"},
    )
    hub = Hub(cfg)
    hub.settings.put(hub.settings.get().model_copy(update={"workspace": str(tmp_path / "Wyniki ąę")}))
    with TestClient(create_app(hub), headers={"Authorization": "Bearer t"}) as c:
        yield c


def wait(client, reel_id, cond, timeout=600):
    end = time.monotonic() + timeout
    reel = None
    while time.monotonic() < end:
        reel = client.get(f"/api/reels/{reel_id}").json()
        if cond(reel):
            return reel
        time.sleep(0.5)
    jobs = client.get("/api/jobs").json()
    logs = {j["id"]: client.get(f"/api/jobs/{j['id']}/log").text[-2000:] for j in jobs}
    raise AssertionError(f"timeout: {reel}\n{logs}")


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_reel_from_local_file_to_express_mp4(client, tmp_path):
    assert client.get("/api/system", headers={"Authorization": "Bearer zly"}).status_code == 401
    src = make_test_video(tmp_path / "Materiał Łódź" / "nagranie ekranu.mp4", seconds=4)
    fmt = client.post(
        "/api/formats",
        json={
            "client": "Klient Ż",
            "name": "Rolka z VOD",
            "spec": {
                "layout": "face_chart",
                "regions": {
                    "face": {"x": 0.7, "y": 0.6, "w": 0.25, "h": 0.3},
                    "chart": {"x": 0, "y": 0, "w": 0.7, "h": 1},
                },
            },
        },
    ).json()
    reel = client.post(
        "/api/reels",
        json={"format_id": fmt["id"], "source": {"kind": "file", "path": str(src), "start": "0:00.5", "end": "0:03.5"}},
    ).json()
    reel = wait(client, reel["id"], lambda r: r["status"] in ("ready", "failed"))
    assert reel["status"] == "ready", reel
    assert reel["media"]["in_ms"] == 500 and reel["media"]["out_ms"] == 3500
    assert reel["captions"] and reel["spec"]["regions"]["face"]["x"] == 0.7
    assert client.get(f"/api/reels/{reel['id']}/files/frame").status_code == 200

    caps = reel["captions"]
    caps[0]["words"][0]["text"] = "BTC"
    assert client.patch(f"/api/reels/{reel['id']}", json={"captions": caps}).status_code == 200

    job = client.post(f"/api/reels/{reel['id']}/render", json={"target": "express"}).json()
    assert job["status"] == "queued"
    reel = wait(client, reel["id"], lambda r: "express" in r["outputs"])
    out = Path(reel["outputs"]["express"]["path"])
    assert out.is_file() and out.parent.name == "Klient Ż" and out.stat().st_size > 10_000
    jobs = client.get("/api/jobs").json()
    assert all(j["status"] == "done" for j in jobs), [(j["recipe"], j["status"], j["error"]) for j in jobs]

    # Same render again: compose step comes from the artifact cache.
    client.post(f"/api/reels/{reel['id']}/render", json={"target": "express"})
    time.sleep(1)
    wait(client, reel["id"], lambda r: all(j["status"] == "done" for j in client.get("/api/jobs").json()))
    latest = client.get("/api/jobs").json()[0]
    assert latest["steps"][0].get("cached") is True

    # Graphics: upload a picture to the library, place it on the reel, render again.
    png = tmp_path / "logo ą.png"
    subprocess.run(
        [
            find_tools()["ffmpeg"],
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=120x60",
            "-frames:v",
            "1",
            str(png),
        ],
        check=True,
    )
    res = client.post("/api/assets/upload?name=logo%20%C4%85.png&client=Klient%20%C5%BB", content=png.read_bytes())
    assert res.status_code == 200, res.text
    assert client.post("/api/assets/upload?name=x.exe", content=b"MZ").status_code == 422
    end = time.monotonic() + 300
    while not (assets := client.get("/api/assets?client=Klient Ż").json()) and time.monotonic() < end:
        time.sleep(0.5)
    assert assets and assets[0]["name"] == "logo ą" and assets[0]["width"] == 120, assets
    assert client.get(f"/api/assets/{assets[0]['id']}/files/thumb").status_code == 200
    item = {"asset_id": assets[0]["id"], "start_ms": 500, "end_ms": 2000, "x": 0.5, "y": 0.2, "w": 0.3}
    graphics = [
        {**item, "id": "g1", "anim_in": "pop", "anim_out": "fade"},
        {**item, "id": "g2", "approved": False},  # proposal: not rendered
    ]
    assert client.patch(f"/api/reels/{reel['id']}", json={"graphics": graphics}).status_code == 200
    job = client.post(f"/api/reels/{reel['id']}/render", json={"target": "express"}).json()
    end = time.monotonic() + 600
    while (j := client.get(f"/api/jobs/{job['id']}").json())["status"] not in ("done", "failed"):
        assert time.monotonic() < end
        time.sleep(0.5)
    assert j["status"] == "done", j["error"]
    steps = j["result"]["steps"]
    clips = steps["graphics"]["clips"] + steps["captions"]["clips"]
    # 25 fps; the caption layer (own step, own cache) spans the whole 3 s reel on top
    assert [(c["id"], c["start_frame"], c["frames"]) for c in clips] == [("g1", 12, 38), ("captions", 0, 75)]


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_rough_cut_of_raw_footage(client, tmp_path):
    src = make_test_video(tmp_path / "Surówka Marek" / "C0001 ą.mp4", seconds=4)
    reel = client.post("/api/reels", json={"source": {"kind": "file", "path": str(src)}}).json()
    reel = wait(client, reel["id"], lambda r: r["status"] in ("ready", "failed"))
    assert reel["status"] == "ready", reel
    rid = reel["id"]
    # Fake transcript: 8 words from 0 to 2.38 s, no duration, so the reel ends with the last word
    # (2.38 s = 59.5 frames -> frame 60, 2400 ms).
    assert client.post(f"/api/reels/{rid}/roughcut", json={"max_pause_ms": 80}).status_code == 200
    reel = wait(client, rid, lambda r: (r["media"] or {}).get("cuts"))
    cuts = reel["media"]["cuts"]
    assert cuts == [[0, 2400]], cuts
    words = [w for c in reel["captions"] for w in c["words"]]
    assert len(words) == 8 and words[-1]["end_ms"] <= 2400

    # Camera: an approved punch-in goes to the render, a proposal does not.
    camera = [
        {"id": "c1", "start_ms": 500, "end_ms": 1500, "zoom": 1.2},
        {"id": "c2", "start_ms": 1800, "end_ms": 2300, "zoom": 1.3, "approved": False},
    ]
    bad = [{"id": "x", "start_ms": 900, "end_ms": 900}]
    assert client.patch(f"/api/reels/{rid}", json={"camera": bad}).status_code in (400, 422)
    reel = client.patch(f"/api/reels/{rid}", json={"camera": camera}).json()
    got = [(c["id"], c["ease_in_ms"], c["target"]) for c in reel["camera"]]
    assert got == [("c1", 350, "speaker"), ("c2", 350, "speaker")]
    job = client.post(f"/api/reels/{rid}/render", json={"target": "express"}).json()
    end = time.monotonic() + 600
    while (j := client.get(f"/api/jobs/{job['id']}").json())["status"] not in ("done", "failed"):
        assert time.monotonic() < end
        time.sleep(0.5)
    assert j["status"] == "done", j["error"]
    assert j["result"]["steps"]["compose"]["duration_ms"] == 2400  # 60 frames at 25 fps
    assert [c["id"] for c in j["params"]["camera"]] == ["c1"]

    # Restore a cut-out fragment: a second piece; edited captions survive the merge relayout.
    caps = reel["captions"]
    caps[0]["words"][0]["text"] = "BTC"
    assert client.patch(f"/api/reels/{rid}", json={"captions": caps}).status_code == 200
    assert client.post(f"/api/reels/{rid}/roughcut/restore", json={"start_ms": 10, "end_ms": 5}).status_code == 422
    reel = client.post(f"/api/reels/{rid}/roughcut/restore", json={"start_ms": 3000, "end_ms": 3500}).json()
    assert reel["media"]["cuts"] == [[0, 2400], [3000, 3520]], reel["media"]["cuts"]
    end = time.monotonic() + 300
    while any(j["status"] in ("queued", "running") for j in client.get("/api/jobs").json()):
        assert time.monotonic() < end
        time.sleep(0.5)
    reel = client.get(f"/api/reels/{rid}").json()
    assert reel["captions"][0]["words"][0]["text"] == "BTC"
    # the first piece is kept as it was: the camera moves stay where they were
    assert [(c["start_ms"], c["end_ms"]) for c in reel["camera"]] == [(500, 1500), (1800, 2300)]
    assert len([w for c in reel["captions"] for w in c["words"]]) == 8

    reel = client.delete(f"/api/reels/{rid}/roughcut").json()
    assert "cuts" not in reel["media"]
    end = time.monotonic() + 300  # the restored range gets its captions back (relayout job)
    while any(j["status"] in ("queued", "running") for j in client.get("/api/jobs").json()):
        assert time.monotonic() < end
        time.sleep(0.5)


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_reel_from_several_camera_files(client, tmp_path):
    folder = tmp_path / "Karta Marek ąę"
    a = make_test_video(folder / "C0001.MP4", seconds=2)
    b = make_test_video(folder / "C0002.MP4", seconds=3)
    assert client.post("/api/reels", json={"source": {"kind": "files", "paths": [str(a)]}}).status_code == 422
    reel = client.post("/api/reels", json={"source": {"kind": "files", "paths": [str(a), f" {b} ", ""]}}).json()
    assert reel["title"] == "C0001"
    reel = wait(client, reel["id"], lambda r: r["status"] in ("ready", "failed"))
    assert reel["status"] == "ready", reel
    m = reel["media"]
    assert abs(m["probe"]["duration_ms"] - 5000) < 150 and m["original"] is False
    assert Path(m["source_path"]).is_file() and a.is_file() and b.is_file()


def idle(client, timeout=300):
    end = time.monotonic() + timeout
    while any(j["status"] in ("queued", "running") for j in client.get("/api/jobs").json()):
        assert time.monotonic() < end
        time.sleep(0.5)


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_handles_widening_hook_and_automatic_cut(client, tmp_path):
    src = make_test_video(tmp_path / "Stream Klein ą" / "fragment.mp4", seconds=4)
    # A moment from the radar: its hook comes with it; the range has 10 s handles around it.
    source = {"kind": "file", "path": str(src), "start": "0:01", "end": "0:03"}
    reel = client.post("/api/reels", json={"source": source, "hook": "Patrz na to"}).json()
    reel = wait(client, reel["id"], lambda r: r["status"] in ("ready", "failed"))
    assert reel["status"] == "ready", reel
    rid, m = reel["id"], reel["media"]
    assert (m["in_ms"], m["out_ms"], m["transcribed_in_ms"]) == (1000, 3000, 0)
    hook = next(g for g in reel["graphics"] if g["id"] == "hook")
    assert hook["template"] == "hook_title" and hook["params"]["text"] == "Patrz na to" and not hook["approved"]
    # captions are in reel time: words from 0.9 s of the source on (the first 3 are before the start)
    words = [w for c in reel["captions"] for w in c["words"]]
    assert [w["text"] for w in words][:2] == ["w", "górę"] and len(words) == 5

    # Widen the start into the handle: the new second gets its captions; the caption cut by the
    # old edge is chunked again, so no word is lost or doubled.
    reel = client.patch(f"/api/reels/{rid}", json={"in_ms": 0}).json()
    assert reel["media"]["in_ms"] == 0
    idle(client)
    reel = client.get(f"/api/reels/{rid}").json()
    words = [w["text"] for c in reel["captions"] for w in c["words"]]
    assert words == ["Bitcoin", "dzisiaj", "wybił", "w", "górę", "patrzcie", "na", "wykres"], words
    # "Zaproponuj" keeps the hook proposal
    assert any(g["id"] == "hook" for g in client.get(f"/api/reels/{rid}").json()["graphics"])

    # Format with the automatic cut (streams: pauses and fillers, no retakes)
    fmt = client.post("/api/formats", json={"client": "Klein", "name": "Stream", "spec": {"auto_cut": "pauses"}}).json()
    reel = client.post("/api/reels", json={"format_id": fmt["id"], "source": {"kind": "file", "path": str(src)}}).json()
    reel = wait(client, reel["id"], lambda r: (r["media"] or {}).get("cuts"))
    assert reel["media"]["cuts"] == [[0, 2400]]
    cut_jobs = [j for j in client.get("/api/jobs").json() if j["recipe"] == "reel-roughcut"]
    assert cut_jobs and cut_jobs[0]["params"]["auto"] is True and cut_jobs[0]["params"]["retakes"] is False
    idle(client)


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_video_clip_goes_into_the_library(client, tmp_path):
    src = make_test_video(tmp_path / "Przebitka ąę.mov", seconds=2)
    res = client.post("/api/assets/upload?name=Przebitka%20%C4%85%C4%99.mov&tags=stock", content=src.read_bytes())
    assert res.status_code == 200, res.text
    end = time.monotonic() + 300
    while not (assets := client.get("/api/assets?kind=video").json()) and time.monotonic() < end:
        time.sleep(0.5)
    assert assets, client.get("/api/jobs").json()
    a = assets[0]
    assert (a["name"], a["kind"], a["width"], a["height"]) == ("Przebitka ąę", "video", 1920, 1080)
    assert abs(a["source"]["duration_ms"] - 2000) < 150 and not a["source"]["cut"]
    assert client.get(f"/api/assets/{a['id']}/files/thumb").status_code == 200
    main = client.get(f"/api/assets/{a['id']}/files/main")
    assert main.status_code == 200 and main.content[4:8] == b"ftyp"
    # The editor's <video> seeks with byte ranges.
    part = client.get(f"/api/assets/{a['id']}/files/main", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
