"""B-roll from stock services and background cut-out through the API (fake providers)."""

import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from studioflow_sdk.testing import find_tools

from studioflow_core.api.app import create_app
from studioflow_core.config import Config
from studioflow_core.hub import Hub

FIXTURES = Path(__file__).parent / "fixtures" / "plugins"
pytestmark = pytest.mark.skipif("ffmpeg" not in find_tools(), reason="tools not downloaded")


@pytest.fixture
def client(tmp_path):
    cfg = Config(
        data_dir=tmp_path / "data",
        token="t",  # noqa: S106 - test session token
        extra_plugin_dirs=[FIXTURES],
        provider_preferences={
            "broll.search@1": "test.fake-radar",
            "broll.fetch@1": "test.fake-radar",
            "image.cutout@1": "test.fake-radar",
        },
    )
    hub = Hub(cfg)
    with TestClient(create_app(hub), headers={"Authorization": "Bearer t"}) as c:
        yield c


def finished(client, job_id, timeout=300):
    end = time.monotonic() + timeout
    while (j := client.get(f"/api/jobs/{job_id}").json())["status"] not in ("done", "failed"):
        assert time.monotonic() < end, j
        time.sleep(0.3)
    return j


def test_search_pick_and_reuse_a_stock_clip(client):
    job = client.post("/api/stock/search", json={"query": "miasto nocą", "kind": "video"})
    assert job.status_code == 200, job.text
    j = finished(client, job.json()["id"])
    assert j["status"] == "done", j["error"]
    res = j["result"]["steps"]["search"]
    assert res["status"] == {"pexels": "ok", "pixabay": "no_key"}
    hit = res["results"][0]
    pick = {"provider": hit["provider"], "id": hit["id"], "kind": "video", "file_url": hit["file"]["url"],
            "name": hit["title"], "page_url": hit["page_url"], "author": hit["author"], "license": hit["license"],
            "client": "Klient Ż"}  # fmt: skip
    first = client.post("/api/stock/pick", json=pick).json()
    assert first["job"] and finished(client, first["job"]["id"])["status"] == "done"
    assets = client.get("/api/assets?kind=video").json()
    assert len(assets) == 1
    a = assets[0]
    assert (a["name"], a["client"], a["width"], a["height"]) == ("miasto nocą z drona", "Klient Ż", 1280, 720)
    assert a["source"]["provider"] == "pexels" and a["source"]["license"] == "Pexels License"
    assert a["source"]["author"] == "Jan Kowalski" and a["source"]["url"] == hit["page_url"]
    # The same file again: the library already has it, nothing is downloaded.
    again = client.post("/api/stock/pick", json=pick).json()
    assert again["asset"]["id"] == a["id"] and again["job"] is None
    # Only pexels.com / pixabay.com style input is validated by the plugin; the API checks the shape.
    assert client.post("/api/stock/pick", json={**pick, "provider": "evil"}).status_code == 422


def test_cutout_makes_a_copy_without_background(client, tmp_path):
    png = tmp_path / "Prezes ąę.png"
    subprocess.run([find_tools()["ffmpeg"], "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=120x80", "-frames:v",
                    "1", str(png)], check=True, stdin=subprocess.DEVNULL)  # fmt: skip
    up = client.post(
        "/api/assets/upload?name=Prezes%20%C4%85%C4%99.png&client=Klient%20%C5%BB", content=png.read_bytes()
    )
    assert finished(client, up.json()["job"]["id"])["status"] == "done"
    orig = client.get("/api/assets").json()[0]
    res = client.post(f"/api/assets/{orig['id']}/cutout").json()
    assert finished(client, res["job"]["id"])["status"] == "done"
    copy = next(a for a in client.get("/api/assets").json() if a["id"] != orig["id"])
    assert (copy["name"], copy["client"], copy["width"], copy["height"]) == ("Prezes ąę (bez tła)", "Klient Ż", 120, 80)
    again = client.post(f"/api/assets/{orig['id']}/cutout").json()
    assert again["asset"]["id"] == copy["id"]
