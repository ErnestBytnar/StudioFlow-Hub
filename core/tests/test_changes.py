"""ReelOps@1 applied as change sets (ADR 0007 §1): anchors, targets, approve, reject."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from studioflow_core.schemas import ReelOps
from studioflow_core.services import changes

CATALOG = json.loads((Path(__file__).parent / "fixtures" / "motion-catalog.json").read_text(encoding="utf-8"))
TEXT = "Bitcoin ma wsparcie na 64 tysiącach a ATH było w marcu no więc uwaga na spadki"


def layers():
    words = [
        {"text": w, "start_ms": 1000 + i * 500, "end_ms": 1000 + i * 500 + 400} for i, w in enumerate(TEXT.split())
    ]
    caps = [{"id": f"c{k}", "start_ms": words[k * 4]["start_ms"], "end_ms": words[min(k * 4 + 3, 15)]["end_ms"],
             "words": words[k * 4 : k * 4 + 4], "approved": True} for k in range(4)]  # fmt: skip
    badge = {"id": "g1", "template": "coin_badge", "params": {"symbol": "BTC", "name": "Bitcoin"}, "start_ms": 900,
             "end_ms": 3000, "x": 0.26, "y": 0.14, "w": 0.34, "approved": True}  # fmt: skip
    badge2 = {**badge, "id": "g2", "start_ms": 6000, "end_ms": 8000}
    return changes.Layers([badge, badge2], [], caps, 12000)


def ops(*items):
    return ReelOps.model_validate({"ops": list(items)})


def test_add_level_line_on_a_phrase_with_catalog_defaults():
    res = changes.apply(layers(), ops({"op": "add_graphic", "template": "level_line", "at": {"phrase": "wsparcie"},
                                       "params": {"text": "WSPARCIE 64K", "kind": "support", "bogus": 1}}),
                        CATALOG, "ch1")  # fmt: skip
    g = next(x for x in res.layers.graphics if x["template"] == "level_line")
    assert (g["start_ms"], g["end_ms"], g["approved"], g["change"]) == (2000 - 120, 2000 - 120 + 3500, False, "ch1")
    assert g["params"] == {"text": "WSPARCIE 64K", "kind": "support", "side": "left", "dashed": True}
    assert (g["x"], g["y"], g["w"]) == (0.46, 0.56, 0.86)
    assert res.notes == ["Linia poziomu: pominięto nieznane pole „bogus”"] and res.items == 1


def test_targets_edits_removal_and_reject_restore_everything():
    before = layers()
    res = changes.apply(before, ops(
        {"op": "remove_graphic", "target": {"template": "coin_badge", "nth": 2}},
        {"op": "edit_graphic", "target": {"nth": 1}, "duration_ms": 4000, "params": {"symbol": "ETH"}},
        {"op": "camera", "at": {"phrase": "ath"}},
        {"op": "fx", "at": {"ms": 9000}},
        {"op": "caption", "at": {"phrase": "no więc"}, "words": 2},
        {"op": "remove_graphic", "target": {"template": "ranking"}},
    ), CATALOG, "ch2")  # fmt: skip
    lay = res.layers
    assert [g["id"] for g in lay.graphics if g["template"] == "coin_badge"] == ["g1"]
    g1 = lay.graphics[0]
    assert (g1["end_ms"] - g1["start_ms"], g1["params"]["symbol"], g1["approved"]) == (4000, "ETH", False)
    cam = lay.camera[0]
    assert (cam["start_ms"], cam["zoom"], cam["approved"]) == (4500 - 260, 1.18, False)  # in when "ATH" starts
    assert any(g["template"] == "flash" and g["start_ms"] == 8940 for g in lay.graphics)
    assert [w["text"] for c in lay.captions for w in c["words"] if w.get("emph")] == ["no", "więc"]
    assert res.errors == ["6. Nie ma grafiki „ranking”"]
    assert before.graphics[0]["params"]["symbol"] == "BTC"  # the input is not changed

    change = {"id": "ch2", "before": res.before}
    undone = changes.reject(lay, change)
    assert undone.graphics == before.graphics and undone.camera == [] and undone.captions == before.captions


def test_approve_marks_only_this_change():
    res = changes.apply(layers(), ops({"op": "camera", "kind": "push", "at": {"edge": "start"}}), CATALOG, "ch3")
    lay = changes.approve(res.layers, {"id": "ch3", "before": res.before})
    assert [(c["approved"], c["zoom"], c["ease_in_ms"]) for c in lay.camera] == [(True, 1.08, 2000)]
    assert all(g["approved"] for g in lay.graphics)


def test_bad_anchors_and_templates_are_reported_not_applied():
    res = changes.apply(layers(), ops(
        {"op": "add_graphic", "template": "hologram", "at": {"ms": 100}},
        {"op": "camera", "at": {"ms": 50000}},
        {"op": "camera", "at": {"phrase": "ethereum"}},
        {"op": "add_graphic", "template": "big_number", "at": {"word": 99}},
    ), CATALOG, "ch4")  # fmt: skip
    assert res.items == 0
    assert res.errors == ["1. Nie znam szablonu „hologram”", "2. 0:50 jest po końcu rolki (0:12)",
                          "3. Nie ma w rolce słów „ethereum”", "4. Nie ma słowa nr 99"]  # fmt: skip


def test_schema_rejects_unknown_ops():
    with pytest.raises(ValidationError):
        ReelOps.model_validate({"ops": [{"op": "explode"}]})


def test_caption_decorations_keep_emphasis_unless_asked():
    from studioflow_core.services.assist import from_flat

    lay = layers()
    flat = {"ops": [{"op": "caption", "phrase": "ATH", "decor": "circle"},
                    {"op": "caption", "phrase": "no więc", "words": 2, "decor": "🔥", "emph": True}]}  # fmt: skip
    res = changes.apply(lay, from_flat(flat), CATALOG, "ch1")
    words = {w["text"]: w for c in res.layers.captions for w in c["words"]}
    assert (words["ATH"].get("decor"), words["ATH"].get("emph")) == ("circle", None)
    assert (words["no"].get("decor"), words["więc"]["decor"], words["więc"]["emph"]) == (None, "🔥", True)
    cleared = changes.apply(res.layers, ops({"op": "caption", "at": {"phrase": "ATH"}, "emph": None, "decor": ""}),
                            CATALOG, "ch2")  # fmt: skip
    assert next(w for c in cleared.layers.captions for w in c["words"] if w["text"] == "ATH")["decor"] is None
    assert changes.reject(cleared.layers, {"id": "ch2", "before": cleared.before}).captions == res.layers.captions
