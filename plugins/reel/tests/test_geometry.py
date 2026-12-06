import pytest
from geometry import fit_crop, layers


def test_face_chart_slots_cover_output():
    ls = layers(
        {
            "layout": "face_chart",
            "split": 0.4,
            "regions": {
                "face": {"x": 0.7, "y": 0.6, "w": 0.25, "h": 0.3},
                "chart": {"x": 0.0, "y": 0.0, "w": 0.7, "h": 1.0},
            },
        },
        1920,
        1080,
    )
    assert [x["role"] for x in ls] == ["chart", "face"]
    total = sum(x["slot"]["h"] for x in ls)
    assert total == 1920
    for x in ls:
        c, s = x["crop"], x["slot"]
        assert c["x"] >= 0 and c["y"] >= 0 and c["x"] + c["w"] <= 1920 and c["y"] + c["h"] <= 1080
        assert c["w"] / c["h"] == pytest.approx(s["w"] / s["h"], rel=0.02)


def test_crop_without_region_is_centered_cover():
    c = fit_crop(None, 1920, 1080, 1080 / 1920)
    assert c["h"] == 1080 and abs(c["x"] + c["w"] / 2 - 960) <= 2


def test_crop_is_clamped_inside_frame():
    c = fit_crop({"x": 0.9, "y": 0.9, "w": 0.3, "h": 0.3}, 1920, 1080, 1.0)
    assert c["x"] + c["w"] <= 1920 and c["y"] + c["h"] <= 1080
