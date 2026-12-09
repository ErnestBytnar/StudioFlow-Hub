"""The editing assistant (ADR 0007 §1, §4): change sets from ReelOps and the AI request."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from studioflow_sdk.testing import find_tools, make_test_video

from studioflow_core.api.app import create_app
from studioflow_core.config import Config
from studioflow_core.hub import Hub
from tests.test_e2e_reel import FIXTURES, idle, wait

pytestmark = pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
CATALOG = Path(__file__).parent / "fixtures" / "motion-catalog.json"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SF_MEMORY_SECRETS", "1")
    cfg = Config(
        data_dir=tmp_path / "data",
        token="t",  # noqa: S106 - test session token
        extra_plugin_dirs=[FIXTURES],
        provider_preferences={"transcribe@1": "test.fake-transcribe"},
        memory_secrets=True,
    )
    hub = Hub(cfg)
    st = hub.settings.get().model_copy(update={"workspace": str(tmp_path / "Rolki ż"), "ai_provider": "claude",
                                               "claude_model": "claude-opus-5-5", "usd_pln": 4.0})  # fmt: skip
    hub.settings.put(st)
    hub.router.preferences["llm.structured@1"] = "test.fake-radar"  # instead of the real Claude plugin
    hub.router.preferences["market.ohlc@1"] = "test.fake-radar"  # no network in tests
    hub.reels.catalog_path = CATALOG
    with TestClient(create_app(hub), headers={"Authorization": "Bearer t"}) as c:
        yield c


def test_change_sets_and_the_ai_assistant(client, tmp_path):
    src = make_test_video(tmp_path / "Marek ą" / "kamera.mp4", seconds=4)
    reel = client.post("/api/reels", json={"source": {"kind": "file", "path": str(src)}}).json()
    reel = wait(client, reel["id"], lambda r: r["status"] in ("ready", "failed"))
    assert reel["status"] == "ready", reel
    rid = reel["id"]
    assert client.get("/api/catalog").json()["version"] == 1

    # Words: Bitcoin dzisiaj wybił w górę patrzcie na wykres (300 ms apart).
    ops = {"ops": [{"op": "add_graphic", "template": "word_stamp", "at": {"phrase": "w górę"},
                    "params": {"text": "W GÓRĘ", "color": "up"}},
                   {"op": "caption", "at": {"word": 4}},
                   {"op": "remove_graphic", "target": {"template": "ranking"}}]}  # fmt: skip
    r = client.post(f"/api/reels/{rid}/changes", json={"title": "dodaj pieczątkę", "ops": ops})
    assert r.status_code == 200, r.text
    reel = r.json()
    change = reel["changes"][-1]
    assert (change["status"], change["items"], change["errors"]) == ("proposed", 2, ["3. Nie ma grafiki „ranking”"])
    stamp = reel["graphics"][0]
    assert (stamp["template"], stamp["start_ms"], stamp["approved"], stamp["change"]) == (
        "word_stamp", 900 - 120, False, change["id"])  # fmt: skip
    assert [w["text"] for c in reel["captions"] for w in c["words"] if w.get("emph")] == ["górę"]

    reel = client.post(f"/api/reels/{rid}/changes/{change['id']}/approve").json()
    assert reel["graphics"][0]["approved"] and reel["changes"][-1]["status"] == "approved"
    reel = client.post(f"/api/reels/{rid}/changes/undo").json()  # Ctrl+Z: also an approved set
    assert reel["graphics"] == [] and not any(w.get("emph") for c in reel["captions"] for w in c["words"])
    assert client.post(f"/api/reels/{rid}/changes/undo").status_code == 409  # nothing left to undo
    bad = {"title": "x", "ops": {"ops": [{"op": "camera", "at": {"ms": 99000}}]}}
    assert client.post(f"/api/reels/{rid}/changes", json=bad).status_code == 422

    # A hand-drawn circle over the picture: lands in its default place, the summary says what to do.
    mark = {"title": "narysuj kółko na cenie", "ops": {"summary": "Odręczne kółko (przeciągnij na podglądzie)",
            "ops": [{"op": "add_graphic", "template": "draw_mark", "at": {"ms": 1200},
                     "params": {"shape": "circle", "color": "down"}}]}}  # fmt: skip
    reel = client.post(f"/api/reels/{rid}/changes", json=mark).json()
    drawn = next(g for g in reel["graphics"] if g["template"] == "draw_mark")
    assert (drawn["x"], drawn["y"], drawn["params"]["shape"]) == (0.5, 0.45, "circle")
    assert reel["changes"][-1]["summary"] == "Odręczne kółko (przeciągnij na podglądzie)"
    client.post(f"/api/reels/{rid}/changes/{reel['changes'][-1]['id']}/reject")

    # AI: a paid provider needs the estimate confirmed; the answer becomes a proposed set.
    ask = {"text": "pokaż +40% na wykresie i zbliżenie na bitcoina", "clock_ms": 1200}
    est = client.post(f"/api/reels/{rid}/assist/estimate", json=ask).json()
    assert est["provider"] == "claude" and not est["free"] and est["cost_pln"] > 0
    assert client.post(f"/api/reels/{rid}/assist", json=ask).status_code == 409
    assert client.post(f"/api/reels/{rid}/assist", json={**ask, "confirm_cost": True}).status_code == 200
    idle(client)
    reel = client.get(f"/api/reels/{rid}").json()
    assert reel["outputs"]["assist"]["status"] == "done", reel["outputs"]
    change = reel["changes"][-1]
    assert (change["source"], change["items"], change["errors"]) == ("ai", 2, ["3. Nie znam szablonu „hologram”"])
    num = next(g for g in reel["graphics"] if g["template"] == "big_number")
    assert (num["start_ms"], num["params"]["value"], num["approved"]) == (2100 - 120, "+40%", False)
    assert [(c["zoom"], c["approved"]) for c in reel["camera"]] == [(1.25, False)]
    usage = client.get("/api/ai").json()
    assert usage["month_spent_pln"] > 0
    reel = client.post(f"/api/reels/{rid}/changes/{change['id']}/reject").json()
    assert reel["graphics"] == [] and reel["camera"] == []


def test_market_candles_become_a_library_chart(client):
    body = {"symbol": "btc", "name": "Bitcoin", "coin_id": "bitcoin", "end": "2026-12-06T19:37:00+01:00",
            "interval": "1h", "count": 48}  # fmt: skip
    assert client.post("/api/assets/market", json=body).status_code == 200
    idle(client)
    asset = next(a for a in client.get("/api/assets").json() if a["source"].get("ohlc"))
    assert asset["kind"] == "chart" and "data" in asset["layers"]
    assert asset["source"]["interval"] == "1h" and asset["source"]["symbol"] == "BTC"
    assert asset["name"] == "Bitcoin – świece 1h do 2026-12-06 19:37"
    bad = {**body, "interval": "2h"}
    assert client.post("/api/assets/market", json=bad).status_code == 422
