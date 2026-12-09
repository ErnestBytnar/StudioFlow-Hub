"""Picture effects in ReelOps change sets: transitions snap to a cut, undo takes them away."""

from studioflow_core.schemas import ReelOps
from studioflow_core.services import changes as change_ops
from studioflow_core.services.assist import from_flat


def layers(seams=(4000,), fx=()):
    words = [{"text": t, "start_ms": i * 500, "end_ms": i * 500 + 400} for i, t in enumerate("a b c d e f g h".split())]
    return change_ops.Layers([], [], [{"id": "c1", "words": words}], 10000, list(fx), list(seams))


def ops(*items):
    return ReelOps.model_validate({"ops": list(items)})


def test_transition_snaps_to_the_nearest_cut_and_undo_removes_it():
    res = change_ops.apply(layers(), ops({"op": "fx", "kind": "whip", "at": {"ms": 3200}, "direction": "right"}),
                           None, "ch1")  # fmt: skip
    (fx,) = res.layers.fx
    assert fx["start_ms"] + fx["lead_ms"] == 4000 and fx["kind"] == "whip" and fx["direction"] == "right"
    assert not fx["approved"] and fx["change"] == "ch1" and "na cięciu" in fx["note"]
    change = {"id": "ch1", "before": res.before}
    assert change_ops.approve(res.layers, change).fx[0]["approved"]
    assert change_ops.reject(res.layers, change).fx == []


def test_transition_without_a_cut_nearby_and_overlaps_are_refused():
    res = change_ops.apply(layers(seams=()), ops({"op": "fx", "kind": "zoom", "at": {"ms": 3000}}), None, "c")
    assert res.layers.fx == [] and "cięcia" in res.errors[0]
    taken = {"id": "x", "kind": "shake", "start_ms": 5000, "end_ms": 5420, "lead_ms": 0}
    res = change_ops.apply(layers(fx=[taken]), ops({"op": "fx", "kind": "glitch", "at": {"ms": 5100}}), None, "c")
    assert len(res.layers.fx) == 1 and "już efekt" in res.errors[0]


def test_glitch_and_shake_stay_where_asked_and_the_flash_is_still_a_graphic():
    res = change_ops.apply(layers(), ops({"op": "fx", "kind": "shake", "at": {"word": 2}},
                                         {"op": "fx", "kind": "glitch", "at": {"ms": 3900}},
                                         {"op": "fx", "kind": "flash", "at": {"ms": 7000}}), None, "c")  # fmt: skip
    shake, glitch = res.layers.fx
    assert shake["start_ms"] == 1000 and shake["lead_ms"] == 0
    assert glitch["start_ms"] + glitch["lead_ms"] == 4000  # close to the cut: on it
    assert [g["template"] for g in res.layers.graphics] == ["flash"]


def test_the_ai_flat_answer_carries_the_effect_fields():
    got = from_flat({"ops": [{"op": "fx", "kind": "whip", "word": 3, "direction": "left", "strength": 1.3}]})
    op = got.ops[0]
    assert op.op == "fx" and op.kind == "whip" and op.strength == 1.3 and op.at.word == 3


def test_ai_b_roll_waits_for_a_clip_with_its_stock_phrase():
    import json
    from pathlib import Path

    from studioflow_core.services.assist import catalog_text

    catalog = json.loads((Path(__file__).parent / "fixtures" / "motion-catalog.json").read_text(encoding="utf-8"))
    assert "query" in catalog_text(catalog) and "czekającą na klip" in catalog_text(catalog)
    got = from_flat({"ops": [{"op": "add_graphic", "template": "video_card", "word": 4,
                              "params": [{"key": "query", "value": "empty supermarket shelves"}]}]})  # fmt: skip
    res = change_ops.apply(layers(), got, catalog, "c")
    (card,) = res.layers.graphics
    assert card["template"] == "video_card" and card["asset_id"] is None and not card["approved"]
    assert card["params"]["query"] == "empty supermarket shelves"


def test_a_split_screen_moves_the_speaker_into_the_other_half():
    from studioflow_core.services.reels import split_slide

    # Same numbers as lib/fx.test.ts.
    assert split_slide({"half": "top", "ratio": 0.5}) == 0.35
    assert split_slide({"half": "bottom", "ratio": 0.5}) == -0.15
    assert split_slide({"half": "top", "ratio": 0.25}) == 0.225
    assert split_slide({"half": "bottom", "ratio": 0.75}) == -0.275
