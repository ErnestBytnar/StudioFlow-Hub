import pytest
from resolve_math import project_point, transform_for


@pytest.mark.parametrize("src", [(1920, 1080), (2560, 1440), (3840, 2160)])
def test_crop_lands_exactly_in_slot(src):
    sw, sh = src
    crop = {"x": int(sw * 0.7), "y": int(sh * 0.6), "w": int(sw * 0.2), "h": int(sw * 0.2 / (1080 / 806))}
    slot = {"x": 0, "y": 0, "w": 1080, "h": 806}
    props = transform_for(crop, slot, sw, sh, 1080, 1920)
    x0, y0 = project_point(crop["x"], crop["y"], props, sw, sh, 1080, 1920)
    x1, y1 = project_point(crop["x"] + crop["w"], crop["y"] + crop["h"], props, sw, sh, 1080, 1920)
    assert (x0, y0) == pytest.approx((0, 0), abs=1.5)
    assert (x1, y1) == pytest.approx((1080, 806), abs=1.5)
