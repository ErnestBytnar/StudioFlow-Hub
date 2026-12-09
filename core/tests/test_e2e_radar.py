"""Clip Radar through the API: scan -> paid AI estimate -> autopilot reel -> MP4, and the budget guard."""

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
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SF_MEMORY_SECRETS", "1")
    cfg = Config(
        data_dir=tmp_path / "data",
        token="t",  # noqa: S106 - test session token
        extra_plugin_dirs=[FIXTURES],
        provider_preferences={"transcribe@1": "test.fake-radar"},
        memory_secrets=True,
    )
    hub = Hub(cfg)
    st = hub.settings.get().model_copy(
        update={"workspace": str(tmp_path / "Rolki ż"), "ai_provider": "claude", "claude_model": "claude-opus-5-5",
                "ai_autorun_max_pln": 5, "usd_pln": 4.0}
    )  # fmt: skip
    hub.settings.put(st)
    hub.router.preferences["llm.structured@1"] = "test.fake-radar"  # instead of the real Claude plugin
    with TestClient(create_app(hub), headers={"Authorization": "Bearer t"}) as c:
        c.hub = hub  # type: ignore[attr-defined]
        yield c


def wait(get, cond, what: str, timeout: float = 600, client=None):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        last = get()
        if cond(last):
            return last
        time.sleep(0.5)
    logs = ""
    if client is not None:
        for j in client.get("/api/jobs").json():
            log = client.get(f"/api/jobs/{j['id']}/log").text[-1500:]
            logs += f"\n--- {j['title']} {j['status']} {j.get('error')}\n{log}"
    raise AssertionError(f"timeout waiting for {what}: {last}{logs}")


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_radar_autopilot_to_mp4_and_budget(client, tmp_path):
    src = make_test_video(tmp_path / "Stream Łódź" / "zapis live.mp4", seconds=40, size="640x360")
    res = client.post(
        "/api/radars",
        json={"source": {"kind": "file", "path": str(src)},
              "options": {"count": 1, "min_s": 8, "max_s": 20, "autopilot": True, "deliver": "express",
                          "min_score": 0, "graphics": False}},
    )  # fmt: skip
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    radar = wait(
        lambda: client.get(f"/api/radars/{rid}").json(),
        lambda r: r["status"] in ("done", "failed"),
        "radar",
        300,
        client,
    )
    assert radar["status"] == "done", radar
    assert radar["used_ai"] and radar["estimate"]["provider"] == "claude" and not radar["estimate"]["free"]
    assert radar["scan"]["transcript_source"] == "whisper" and radar["scan"]["sentences"] == 10
    best = radar["moments"][0]
    assert best["title"] == "Najlepszy moment" and best["hook"] == "Patrz na to"
    assert best["start_ms"] == 7800 and 8000 <= best["end_ms"] - best["start_ms"] <= 20_500

    # autopilot: the best moment became a reel that rendered itself
    reel_id = wait(lambda: client.get(f"/api/radars/{rid}").json()["moments"][0], lambda m: m["reel_id"], "reel")[
        "reel_id"
    ]
    reel = wait(
        lambda: client.get(f"/api/reels/{reel_id}").json(),
        lambda r: (r["outputs"].get("autopilot") or {}).get("stage") in ("done", "error") or r["status"] == "failed",
        "autopilot render",
    )
    assert reel["outputs"]["autopilot"]["stage"] == "done", reel["outputs"]
    assert reel["title"] == "Najlepszy moment" and Path(reel["outputs"]["express"]["path"]).is_file()
    assert reel["media"]["in_ms"] == 7800

    # the paid call was logged: 100k in * $4 + 10k out * $20 = $0.60 = 2.40 zł
    ai = client.get("/api/ai").json()
    assert ai["month_spent_pln"] == pytest.approx(2.4) and ai["provider"] == "claude"

    # a manual re-run of a paid step needs confirmation, and the monthly budget is enforced
    assert client.post(f"/api/radars/{rid}/rank", json={"again": True}).status_code == 409
    hub = client.hub  # type: ignore[attr-defined]
    hub.settings.put(hub.settings.get().model_copy(update={"ai_budget_pln": 2.0}))
    over = client.post(f"/api/radars/{rid}/rank", json={"again": True, "confirm_cost": True})
    assert over.status_code == 402 and "budżet" in over.json()["detail"]

    # free Gemini without a key: the AI step fails, the radar still ranks by signals and says why
    settings = client.get("/api/settings").json()
    assert client.put("/api/settings", json={**settings, "ai_provider": "gemini"}).status_code == 200
    assert client.post(f"/api/radars/{rid}/rank", json={"again": True}).status_code == 200
    radar = wait(lambda: client.get(f"/api/radars/{rid}").json(), lambda r: r["status"] in ("done", "failed"), "rerank")
    assert radar["status"] == "done" and not radar["used_ai"] and "Brak klucza API Gemini" in radar["error"]
    assert radar["moments"] and radar["moments"][0]["reel_id"]  # earlier decisions are kept

    # rejecting / restoring a moment, keys are write-only
    assert client.post(f"/api/radars/{rid}/moments/{best['id']}/reject").json()["moments"][0]["status"] == "rejected"
    assert client.put("/api/ai/secrets/gemini_api_key", json={"value": "AIza-test-key-123"}).status_code == 200
    status = client.get("/api/ai").json()
    assert {s["name"]: s["is_set"] for s in status["secrets"]}["gemini_api_key"] is True
    assert "AIza" not in client.get("/api/ai").text and "AIza" not in client.get("/api/settings").text
    assert client.put("/api/ai/secrets/whatever", json={"value": "x" * 10}).status_code == 404


def test_optional_step_failure_does_not_fail_the_job(client, tmp_path):
    from studioflow_core.recipes import Recipe, Step

    hub = client.hub  # type: ignore[attr-defined]
    src = make_test_video(tmp_path / "a.mp4", seconds=12, size="320x180")
    hub.router.preferences["llm.video@1"] = "test.fake-radar"

    def recipe(optional: bool) -> Recipe:
        return Recipe(id=f"t-{optional}", title="t", steps=(
            Step(id="watch", capability="llm.video@1", optional=optional,
                 inputs={"video_url": "$params.url", "prompt_path": "x", "schema": {}}),
            Step(id="tr", capability="transcribe@1", inputs={"path": "$params.path"}),
        ))  # fmt: skip

    for optional in (True, False):
        hub.engine.recipes[f"t-{optional}"] = recipe(optional)
        job = hub.engine.submit(
            f"t-{optional}", title="t", params={"url": "https://youtu.be/private", "path": str(src)}
        )
        done = wait(lambda j=job: client.get(f"/api/jobs/{j['id']}").json(),
                    lambda j: j["status"] in ("done", "failed"), "job", 120)  # fmt: skip
        if optional:
            assert done["status"] == "done" and done["steps"][0]["status"] == "skipped"
            assert "prywatny" in done["steps"][0]["error"]
        else:
            assert done["status"] == "failed" and "prywatny" in done["error"]["message"]


def test_next_retry_waits_longer_each_time_and_for_the_daily_reset():
    from datetime import UTC, datetime

    from studioflow_core.services.radar import RETRY_MIN, next_retry

    now = datetime(2026, 12, 9, 13, 0, tzinfo=UTC)
    assert next_retry("overloaded", 0, now) == datetime(2026, 12, 9, 13, 3, tzinfo=UTC)
    assert next_retry("rate_limit", 3, now) == datetime(2026, 12, 9, 13, 15, tzinfo=UTC)
    assert next_retry("overloaded", len(RETRY_MIN), now) is None
    assert next_retry("missing_api_key", 0, now) is None
    daily = next_retry("daily_limit", 0, now)
    assert daily is not None and daily > now
    local = daily.astimezone()
    assert (local.hour, local.minute) == (9, 10) and (daily - now).total_seconds() <= 24 * 3600


@pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")
def test_busy_free_ai_is_tried_again_and_gemini_judges_the_short_list(client, tmp_path, monkeypatch):
    hub = client.hub  # type: ignore[attr-defined]
    busy = tmp_path / "gemini-busy.flag"
    busy.write_text("503", encoding="utf-8")
    monkeypatch.setenv("SF_FAKE_BUSY", str(busy))
    hub.router.preferences["llm.video@1"] = "test.fake-radar"
    settings = client.get("/api/settings").json()
    assert client.put("/api/settings", json={**settings, "ai_provider": "gemini"}).status_code == 200
    hub.router.preferences["llm.structured@1"] = "test.fake-radar"  # free Gemini, played by the fake
    src = make_test_video(tmp_path / "Stream Kraków" / "live ą.mp4", seconds=40, size="640x360")
    res = client.post("/api/radars", json={"source": {"kind": "file", "path": str(src)},
                                           "options": {"count": 1, "min_s": 8, "max_s": 20}})  # fmt: skip
    rid = res.json()["id"]
    radar = wait(lambda: client.get(f"/api/radars/{rid}").json(), lambda r: r["status"] in ("done", "failed"),
                 "radar", 300, client)  # fmt: skip
    # Busy Gemini: moments from the signals now, another try planned (no job waits meanwhile).
    assert radar["status"] == "done" and radar["moments"] and not radar["used_ai"]
    assert "przeciążone" in radar["error"] and "Spróbuję sam o" in radar["error"] and "próba 1 z 8" in radar["error"]
    retry = radar["scan"]["ai_retry"]
    assert retry["attempt"] == 1 and retry["code"] == "overloaded" and retry["at"]
    assert not [j for j in client.get("/api/jobs").json() if j["status"] in ("queued", "running")]
    # Not due yet: nothing happens.
    assert hub.radar.retry_due() == []

    # Gemini is free again and the recording turns out to be on YouTube: the retry also judges.
    busy.unlink()
    hub.radar._update(rid, scan={**radar["scan"], "url": "https://www.youtube.com/watch?v=abc"})
    from datetime import UTC, datetime, timedelta

    assert hub.radar.retry_due(datetime.now(UTC) + timedelta(hours=1)) == [rid]
    radar = wait(lambda: client.get(f"/api/radars/{rid}").json(), lambda r: r["status"] in ("done", "failed"),
                 "retry", 300, client)  # fmt: skip
    assert radar["status"] == "done" and radar["used_ai"] and radar["error"] is None, radar["error"]
    assert "ai_retry" not in radar["scan"] and radar["scan"]["judged"] >= 1
    best = radar["moments"][0]
    assert best["title"] == "Gemini: K2" and best["judge"]["visual"] == 9 and "obejrzane przez Gemini" in best["tags"]
    rank = next(j for j in client.get("/api/jobs").json() if j["id"] == radar["scan"]["rank_job"])
    assert [s["status"] for s in rank["steps"]] == ["done", "done", "done", "done"]

    # Stopping a planned retry by hand.
    hub.radar._update(rid, scan={**radar["scan"], "ai_retry": {"at": "2030-01-01T00:00:00+00:00", "attempt": 2}})
    stopped = client.delete(f"/api/radars/{rid}/ai-retry")
    assert stopped.status_code == 200 and "ai_retry" not in stopped.json()["scan"]
