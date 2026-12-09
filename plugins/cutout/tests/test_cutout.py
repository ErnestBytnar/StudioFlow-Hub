import numpy as np
import pytest
from cutout_plugin import SIZE, CutoutPlugin, model_path, postprocess, preprocess
from PIL import Image
from studioflow_sdk.testing import RecordingContext, invoke


def test_preprocess_matches_the_model_input():
    img = Image.new("RGB", (300, 200), (255, 0, 0))
    t = preprocess(img)
    assert t.shape == (1, 3, SIZE, SIZE) and t.dtype == np.float32
    assert t[0, 0, 0, 0] == pytest.approx((1 - 0.485) / 0.229)
    assert t[0, 1, 0, 0] == pytest.approx((0 - 0.456) / 0.224)


def test_postprocess_snaps_haze_and_keeps_the_size():
    raw = np.full((1, 1, 8, 8), -8.0, dtype=np.float32)
    raw[0, 0, 2:6, 2:6] = 8.0
    raw[0, 0, 0, 0] = -3.5  # faint haze in the background
    mask = np.asarray(postprocess(raw, (8, 8)))
    assert mask.shape == (8, 8)
    assert mask[4, 4] == 255 and mask[7, 7] == 0 and mask[0, 0] == 0


class FakeSession:
    def get_inputs(self):
        return [type("I", (), {"name": "input_image"})()]

    def run(self, _out, feed):
        x = feed["input_image"]
        raw = np.full((1, 1, SIZE, SIZE), -8.0, dtype=np.float32)
        raw[:, :, SIZE // 4 : 3 * SIZE // 4, SIZE // 4 : 3 * SIZE // 4] = 8.0
        assert x.shape == (1, 3, SIZE, SIZE)
        return [raw]


def test_cutout_makes_the_background_transparent_and_keeps_existing_alpha(tmp_path):
    src = tmp_path / "Zdjęcie ąę.png"
    img = Image.new("RGBA", (400, 200), (10, 200, 30, 255))
    img.putpixel((200, 100), (10, 200, 30, 0))  # already transparent pixel inside the subject
    img.save(src)
    plugin = CutoutPlugin()
    plugin._session = FakeSession()
    out = invoke(plugin, "image.cutout@1", RecordingContext(tmp_path / "out"), source=str(src))
    res = Image.open(out["path"])
    assert res.mode == "RGBA" and res.size == (400, 200)
    a = res.getchannel("A")
    assert a.getpixel((5, 5)) == 0 and a.getpixel((200, 60)) == 255 and a.getpixel((200, 100)) == 0


@pytest.mark.skipif(not model_path().is_file(), reason="model not downloaded (SF_MODELS_DIR)")
def test_real_model_separates_a_subject(tmp_path):
    src = tmp_path / "subject.png"
    img = Image.new("RGB", (640, 480), (235, 235, 235))
    from PIL import ImageDraw

    ImageDraw.Draw(img).ellipse((220, 120, 420, 360), fill=(200, 30, 40))
    img.save(src)
    out = invoke(CutoutPlugin(), "image.cutout@1", RecordingContext(tmp_path / "out"), source=str(src))
    a = Image.open(out["path"]).getchannel("A")
    assert a.getpixel((320, 240)) > 200 and a.getpixel((20, 20)) < 40
