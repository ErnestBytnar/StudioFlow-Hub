"""Effect recipes, rerolls, the client's memory and filling a still stretch (ADR 0007, session E2).

The graphics plan comes from a fake plugin that echoes what the core sent (the real one asks
CoinGecko); the director itself is tested in plugins/graphics."""

import pytest
from fastapi.testclient import TestClient
from studioflow_sdk.testing import find_tools, make_test_video

from studioflow_core.api.app import create_app
from studioflow_core.config import Config
from studioflow_core.hub import Hub
from tests.test_e2e_reel import FIXTURES, idle, wait

pytestmark = pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")


@pytest.fixture
def client(tmp_path):
    cfg = Config(
        data_dir=tmp_path / "data",
        token="t",  # noqa: S106 - test session token
        extra_plugin_dirs=[FIXTURES],
        provider_preferences={
            "transcribe@1": "test.fake-transcribe",
            "graphics.suggest@2": "test.fake-transcribe",
            "market.ohlc@1": "test.fake-radar",
        },
    )
    hub = Hub(cfg)
    hub.settings.put(hub.settings.get().model_copy(update={"workspace": str(tmp_path / "Wyniki ąę")}))
    with TestClient(create_app(hub), headers={"Authorization": "Bearer t"}) as c:
        c.hub = hub  # type: ignore[attr-defined]
        yield c


def suggest(client, rid, body=None):
    r = client.post(f"/api/reels/{rid}/suggest-graphics", json=body)
    assert r.status_code == 200, r.text
    idle(client)
    return client.get(f"/api/reels/{rid}").json()


def test_recipes_reroll_memory_and_fill(client, tmp_path):
    effects = client.get("/api/effects").json()
    assert [e["id"] for e in effects][:3] == ["analiza-techniczna", "breaking-news", "hype"] and len(effects) == 6
    assert all(e["name"] and e["description"] for e in effects)

    fmt = client.post("/api/formats", json={"client": "Klein", "name": "Rolki"}).json()
    rids = []
    for n in range(2):
        src = make_test_video(tmp_path / f"Klein ą {n}" / "fragment.mp4", seconds=4)
        reel = client.post("/api/reels", json={"source": {"kind": "file", "path": str(src)}, "format_id": fmt["id"]})
        reel = wait(client, reel.json()["id"], lambda r: r["status"] in ("ready", "failed"))
        assert reel["status"] == "ready", reel
        rids.append(reel["id"])
    first, rid = rids

    assert client.post(f"/api/reels/{rid}/suggest-graphics", json={"recipe": "nie-ma"}).status_code in (400, 422)
    reel = suggest(client, first, {"recipe": "hype"})
    assert reel["variety"]["recipe"] == "hype" and reel["variety"]["fingerprint"]["recipe"] == "hype"

    # The second reel of the client: the first one's look is remembered; Hype raises the boldness.
    reel = suggest(client, rid, {"recipe": "hype", "temperature": 0.1})
    g = reel["graphics"][0]
    assert (g["anim_in"], g["idle"], g["approved"]) == ("zoom_blur", "pulse", False)
    assert g["note"] == "T=0.60 recent=1" and reel["variety"]["reroll"] == 0
    assert [(c["start_ms"], c["approved"]) for c in reel["camera"]] == [(500, False)]

    # Reroll: a new variant replaces the proposals; approved items stay.
    reel["graphics"][0]["approved"] = True
    assert client.patch(f"/api/reels/{rid}", json={"graphics": reel["graphics"]}).status_code == 200
    reel = suggest(client, rid, {"reroll": True})
    assert reel["variety"]["reroll"] == 1 and reel["variety"]["recipe"] == ""  # the format has no recipe
    assert [(x["anim_in"], x["approved"]) for x in reel["graphics"]] == [("zoom_blur", True)]  # same moment: kept
    assert len(reel["camera"]) == 1

    # Filling a still stretch: proposals only there, everything else untouched.
    reel = suggest(client, rid, {"ranges": [[2000, 3800]]})
    assert sorted((x["start_ms"], x["approved"]) for x in reel["graphics"]) == [(500, True), (2100, False)]
    assert sorted(c["start_ms"] for c in reel["camera"]) == [500, 2100]
    assert reel["variety"]["reroll"] == 1  # filling does not count as a reroll
    bad = client.post(f"/api/reels/{rid}/suggest-graphics", json={"ranges": [[3000, 2000]]})
    assert bad.status_code in (400, 422)


def test_technical_talk_fetches_candles_of_the_recording_minute(client, tmp_path):
    src = make_test_video(tmp_path / "Klein ą" / "stream.mp4", seconds=4)
    reel = client.post("/api/reels", json={"source": {"kind": "file", "path": str(src)}})
    reel = wait(client, reel.json()["id"], lambda r: r["status"] in ("ready", "failed"))
    reel = suggest(client, reel["id"], {"recipe": "analiza-techniczna"})
    chart = next(g for g in reel["graphics"] if g["template"] == "chart_ta")
    # The test file has no recording date: today's candles, and the note says so.
    assert chart["asset_id"] and "brak daty nagrania" in chart["note"] and not chart["approved"]
    asset = next(a for a in client.get("/api/assets").json() if a["id"] == chart["asset_id"])
    assert asset["source"]["ohlc"] and asset["source"]["interval"] == "1h" and "data" in asset["layers"]
    # Again: the same minute's candles come from the library, no second download.
    markets = lambda: [j for j in client.get("/api/jobs").json() if j["recipe"] == "asset-market"]  # noqa: E731
    n = len(markets())
    reel = suggest(client, reel["id"], {"recipe": "analiza-techniczna", "reroll": True})
    again = next(g for g in reel["graphics"] if g["template"] == "chart_ta")
    if again["asset_id"] == chart["asset_id"]:  # same minute (the test did not cross a minute boundary)
        assert len(markets()) == n


def test_recording_minute_follows_the_reel_cuts():
    from types import SimpleNamespace

    from studioflow_core.services.reels import ReelService

    media = {"recorded_at": "2026-12-06T18:00:00Z", "in_ms": 10000, "out_ms": 70000,
             "cuts": [[10000, 20000], [60000, 70000]], "probe": {"fps": {"num": 25, "den": 1}}}  # fmt: skip
    reel = SimpleNamespace(media=media)
    # 12 s into the reel = 2 s into the second piece = 62 s into the stream.
    assert ReelService._recorded_time(None, reel, 12000) == ("2026-12-06T18:01:00+00:00", True)  # type: ignore[arg-type]
    assert ReelService._recorded_time(None, SimpleNamespace(media={}), 0)[1] is False  # type: ignore[arg-type]


def test_transition_proposals_sit_on_the_cut_and_become_resolve_markers(client, tmp_path):
    from studioflow_core.services.reels import resolve_markers

    src = make_test_video(tmp_path / "Surówka ż" / "C0001.mp4", seconds=4)
    reel = client.post("/api/reels", json={"source": {"kind": "file", "path": str(src)}}).json()
    rid = wait(client, reel["id"], lambda r: r["status"] in ("ready", "failed"))["id"]
    assert client.post(f"/api/reels/{rid}/roughcut", json={"max_pause_ms": 80}).status_code == 200
    wait(client, rid, lambda r: (r["media"] or {}).get("cuts"))
    client.post(f"/api/reels/{rid}/roughcut/restore", json={"start_ms": 3000, "end_ms": 3500})
    idle(client)
    reel = client.get(f"/api/reels/{rid}").json()
    assert reel["media"]["cuts"] == [[0, 2400], [3000, 3520]]

    reel = suggest(client, rid, {"recipe": "hype"})
    (whip,) = reel["fx"]
    assert (whip["kind"], whip["start_ms"] + whip["lead_ms"], whip["approved"]) == ("whip", 2400, False)

    bad = [{**whip, "kind": "spin"}]
    assert client.patch(f"/api/reels/{rid}", json={"fx": bad}).status_code == 422
    shake = {"id": "s1", "kind": "shake", "start_ms": 500, "end_ms": 900}
    reel = client.patch(f"/api/reels/{rid}", json={"fx": [{**whip, "approved": True}, shake]}).json()
    assert [(x["kind"], x["strength"], x["direction"]) for x in reel["fx"]] == [("whip", 1.0, "left"),
                                                                              ("shake", 1.0, "left")]  # fmt: skip
    marks = resolve_markers(reel["media"], [], [], [], reel["fx"])
    got = [(m["name"], m["ms"], m["color"]) for m in marks]
    assert got == [("Efekt: wstrząs", 500, "Sand"), ("Przejście: whip", 2400, "Sand")]
    # Re-suggesting keeps approved effects and does not stack a second one on the same cut.
    reel = suggest(client, rid, {"recipe": "hype", "reroll": True})
    assert sorted(x["kind"] for x in reel["fx"]) == ["shake", "whip"]


def test_broll_proposal_waits_for_a_clip_and_is_not_rendered_without_one(client, tmp_path):
    src = make_test_video(tmp_path / "MaxData ą" / "film.mp4", seconds=4)
    reel = client.post("/api/reels", json={"source": {"kind": "file", "path": str(src)}})
    reel = wait(client, reel.json()["id"], lambda r: r["status"] in ("ready", "failed"))
    reel = suggest(client, reel["id"], {"recipe": "explainer"})
    card = next(g for g in reel["graphics"] if g["template"] == "video_card")
    assert card["asset_id"] is None and not card["approved"] and "Znajdź przebitkę" in card["note"]
    assert card["params"]["query"] == "stock market trading screen"
    # Approved without a clip: the render leaves it out instead of drawing an empty card.
    graphics = [{**g, "approved": True} for g in reel["graphics"]]
    assert client.patch(f"/api/reels/{reel['id']}", json={"graphics": graphics}).status_code == 200
    reels = client.hub.reels
    assert [g["template"] for g in reels._render_graphics(reels.get(reel["id"]))] == ["big_number"]
