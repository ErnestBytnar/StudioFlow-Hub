from urllib.parse import parse_qs, urlparse

import net
import providers
import pytest
from stock_plugin import StockPlugin
from studioflow_sdk import PluginError
from studioflow_sdk.testing import RecordingContext, invoke

PEXELS_VIDEOS = {
    "videos": [
        {"id": 123, "width": 3840, "height": 2160, "duration": 12, "url": "https://www.pexels.com/video/drone-shot-of-a-city-123/",
         "image": "https://images.pexels.com/videos/123/pic.jpg", "user": {"name": "Jan Kowalski", "url": "https://www.pexels.com/@jan"},
         "video_files": [
             {"quality": "uhd", "file_type": "video/mp4", "width": 3840, "height": 2160, "link": "https://videos.pexels.com/video-files/123/uhd.mp4"},
             {"quality": "hd", "file_type": "video/mp4", "width": 1920, "height": 1080, "link": "https://videos.pexels.com/video-files/123/hd.mp4"},
             {"quality": "sd", "file_type": "video/mp4", "width": 640, "height": 360, "link": "https://videos.pexels.com/video-files/123/sd.mp4"},
             {"quality": "hls", "file_type": "video/hls", "width": None, "height": None, "link": "https://player.vimeo.com/x.m3u8"},
         ]},
        {"id": 5, "width": 100, "height": 100, "duration": 3, "url": "", "video_files": []},  # nothing usable
    ]
}  # fmt: skip
PIXABAY_VIDEOS = {
    "hits": [
        {"id": 77, "pageURL": "https://pixabay.com/videos/city-77/", "tags": "city, night", "duration": 9,
         "user": "anna", "user_id": 42,
         "videos": {"large": {"url": "", "width": 0, "height": 0, "size": 0, "thumbnail": ""},
                    "medium": {"url": "https://cdn.pixabay.com/video/77/m.mp4", "width": 1920, "height": 1080,
                               "thumbnail": "https://cdn.pixabay.com/video/77/m.jpg"},
                    "small": {"url": "https://cdn.pixabay.com/video/77/s.mp4", "width": 1280, "height": 720}}},
    ]
}  # fmt: skip


def test_picks_full_hd_files_and_maps_both_providers():
    pex = providers.parse_pexels(PEXELS_VIDEOS, "video")
    assert len(pex) == 1
    v = pex[0]
    assert v["file"] == {"url": "https://videos.pexels.com/video-files/123/hd.mp4", "width": 1920, "height": 1080}
    assert (v["title"], v["duration_ms"], v["author"], v["license"]) == (
        "Drone shot of a city",
        12000,
        "Jan Kowalski",
        "Pexels License",
    )
    pix = providers.parse_pixabay(PIXABAY_VIDEOS, "video")
    assert pix[0]["file"]["url"].endswith("/m.mp4") and pix[0]["thumb"].endswith("/m.jpg")
    assert pix[0]["author_url"] == "https://pixabay.com/users/anna-42/"
    assert [r["provider"] for r in providers.interleave(pex + pex, pix)] == ["pexels", "pixabay", "pexels"]
    # Only files bigger than Full HD: the smallest of them.
    assert providers.pick_file([{"url": "a", "width": 3840, "height": 2160},
                                {"url": "b", "width": 2560, "height": 1440}])["url"] == "b"  # fmt: skip


def test_request_urls():
    u = urlparse(providers.pexels_url("miasto nocą", "video", "vertical", "pl", 2, 24))
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    assert u.path == "/v1/videos/search"
    assert q == {"query": "miasto nocą", "page": "2", "per_page": "24", "orientation": "portrait", "locale": "pl-PL"}
    u = urlparse(providers.pixabay_url("K", "miasto", "photo", "horizontal", "pl", 1, 2))
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    assert u.path == "/api/" and q["per_page"] == "3" and q["orientation"] == "horizontal" and q["lang"] == "pl"
    assert q["safesearch"] == "true" and q["image_type"] == "photo"


def test_downloads_only_from_the_providers():
    assert providers.host_allowed("pexels", "https://videos.pexels.com/video-files/1/hd.mp4")
    assert providers.host_allowed("pixabay", "https://cdn.pixabay.com/video/1/m.mp4")
    assert not providers.host_allowed("pixabay", "https://videos.pexels.com/x.mp4")
    assert not providers.host_allowed("pexels", "https://evilpexels.com/x.mp4")
    assert not providers.host_allowed("pexels", "http://videos.pexels.com/x.mp4")


def test_search_uses_keys_it_has_and_reports_the_rest(tmp_path, monkeypatch):
    calls = []

    def fake_get_json(url, headers=None, **_):
        calls.append((urlparse(url).netloc, headers))
        return PEXELS_VIDEOS

    monkeypatch.setattr(net, "get_json", fake_get_json)
    monkeypatch.setenv("SF_SECRET_PEXELS_API_KEY", "pk")
    monkeypatch.delenv("SF_SECRET_PIXABAY_API_KEY", raising=False)
    ctx = RecordingContext(tmp_path / "out")
    out = invoke(StockPlugin(), "broll.search@1", ctx, query="  miasto   nocą ", kind="video", day="2026-12-09")
    assert out["status"] == {"pexels": "ok", "pixabay": "no_key"}
    assert out["query"] == "miasto nocą" and len(out["results"]) == 1
    assert calls == [("api.pexels.com", {"Authorization": "pk"})]

    monkeypatch.delenv("SF_SECRET_PEXELS_API_KEY")
    with pytest.raises(PluginError) as err:
        invoke(StockPlugin(), "broll.search@1", ctx, query="x")
    assert err.value.code == "missing_api_key"


def test_fetch_refuses_foreign_links(tmp_path):
    ctx = RecordingContext(tmp_path / "out")
    with pytest.raises(PluginError) as err:
        invoke(StockPlugin(), "broll.fetch@1", ctx, provider="pexels", id="1", kind="video",
               url="https://example.com/a.mp4")  # fmt: skip
    assert err.value.code == "bad_url"
