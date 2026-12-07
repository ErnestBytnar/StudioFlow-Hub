import json

import roughcut
from roughcut_plugin import RoughCutPlugin
from studioflow_sdk.testing import RecordingContext, invoke


def words(*items):
    """("text", start_ms, end_ms) triples."""
    return [{"text": t, "start_ms": a, "end_ms": b} for t, a, b in items]


def test_long_pauses_are_tightened_and_short_ones_kept():
    w = words(("Bitcoin", 1000, 1400), ("rośnie", 1500, 1900), ("dziś.", 3500, 3900))
    p = roughcut.plan(w, 6000)
    assert p.keep == [(930, 1970), (3430, 3970)]
    assert [r["reason"] for r in p.removed] == ["silence", "silence", "silence"]


def test_fillers_are_cut():
    w = words(("To", 0, 200), ("yyy", 300, 900), ("jest", 1000, 1200), ("ważne.", 1250, 1600))
    p = roughcut.plan(w, 1700)
    assert any(r["reason"] == "filler" and r["text"] == "yyy" for r in p.removed)
    assert p.keep == [(0, 270), (930, 1670)]


def test_false_start_keeps_the_later_take():
    w = words(
        ("Dzisiaj", 0, 400), ("pokażę", 450, 800), ("wam", 850, 1000),  # cut off, no punctuation
        ("Dzisiaj", 2200, 2600), ("pokażę", 2650, 3000), ("wam", 3050, 3200), ("trzy", 3250, 3500),
        ("coiny.", 3550, 3900),
    )  # fmt: skip
    p = roughcut.plan(w, 4000)
    assert [r["reason"] for r in p.removed if r["reason"] == "retake"] == ["retake"]
    assert p.keep == [(2130, 3970)]


def test_different_sentences_are_not_retakes():
    w = words(("Bitcoin", 0, 300), ("rośnie.", 350, 700), ("Ethereum", 800, 1100), ("spada.", 1150, 1500))
    p = roughcut.plan(w, 1600)
    assert not [r for r in p.removed if r["reason"] == "retake"]
    assert p.keep == [(0, 1570)]


def test_plugin_reads_transcript_with_polish_path(tmp_path):
    path = tmp_path / "Łódź ąę" / "transkrypt.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"schema": "Transcript@1", "duration_ms": 6000, "words": words(
        ("Bitcoin", 1000, 1400), ("eee", 1500, 1900), ("rośnie.", 2000, 2400))}), encoding="utf-8")  # fmt: skip
    out = invoke(RoughCutPlugin(), "roughcut.plan@1", RecordingContext(tmp_path / "ctx"), transcript_path=str(path))
    assert out["keep"] == [[930, 1470], [1930, 2470]]
    assert out["kept_ms"] == 1080 and out["source_ms"] == 6000
    assert {r["reason"] for r in out["removed"]} == {"filler", "silence"}
