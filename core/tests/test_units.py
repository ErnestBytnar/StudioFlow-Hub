from fractions import Fraction
from pathlib import Path

from studioflow_core.artifacts import cache_key, result_files_exist
from studioflow_core.plugins.registry import Registry
from studioflow_core.plugins.router import Router
from studioflow_core.recipes import load_recipes, resolve_refs
from studioflow_core.services.reels import _clock_ms, shift_captions

REPO = Path(__file__).resolve().parents[2]


def test_resolve_refs_nested():
    scope = {"params": {"a": {"b": 3}}, "steps": {"x": {"path": "p"}}}
    assert resolve_refs({"k": "$params.a.b", "l": ["$steps.x.path", 1]}, scope) == {"k": 3, "l": ["p", 1]}
    assert resolve_refs("$steps.missing.path", scope) is None


def test_cache_key_changes_with_file_content(tmp_path):
    f = tmp_path / "Łódź ż.mp4"
    f.write_bytes(b"a")
    k1 = cache_key(capability="c@1", plugin_id="p", plugin_version="1", inputs={"path": str(f)}, settings={})
    f.write_bytes(b"ab")
    k2 = cache_key(capability="c@1", plugin_id="p", plugin_version="1", inputs={"path": str(f)}, settings={})
    k3 = cache_key(capability="c@1", plugin_id="p", plugin_version="2", inputs={"path": str(f)}, settings={})
    assert len({k1, k2, k3}) == 3
    assert result_files_exist({"path": str(f)}) and not result_files_exist({"out_path": str(tmp_path / "x")})


def test_all_recipe_capabilities_have_providers():
    reg = Registry(REPO / "plugins")
    reg.scan()
    assert not reg.errors
    router = Router(reg)
    for recipe in load_recipes(REPO / "recipes").values():
        for step in recipe.steps:
            router.resolve(step.capability)


def test_clock_parsing_is_exact():
    assert _clock_ms("1:02:03.5") == 3_723_500
    assert _clock_ms("12:30") == 750_000
    assert _clock_ms("0,1") == 100


def test_shift_captions_drops_outside_range():
    caps = [
        {"id": "c1", "start_ms": 0, "end_ms": 1000, "words": [{"text": "a", "start_ms": 0, "end_ms": 1000}]},
        {"id": "c2", "start_ms": 2000, "end_ms": 3000, "words": [{"text": "b", "start_ms": 2000, "end_ms": 3000}]},
    ]
    out = shift_captions(caps, 1500, 1000)
    assert [c["id"] for c in out] == ["c2"] and out[0]["start_ms"] == 500


def test_resolve_markers_show_cuts_hook_and_unchecked_captions():
    from studioflow_core.services import timemap
    from studioflow_core.services.reels import resolve_markers

    media = {
        "probe": {"fps": {"num": 25, "den": 1}}, "in_ms": 0, "out_ms": 6000,
        "cuts": [[0, 2000], [3000, 6000]],
        "cut_removed": [
            {"start_ms": 2000, "end_ms": 2400, "reason": "silence", "text": ""},
            {"start_ms": 2400, "end_ms": 3000, "reason": "retake", "text": "no to Bitcoin"},
            {"start_ms": 5000, "end_ms": 5200, "reason": "filler", "text": "yyy"},  # restored: inside a piece
        ],
    }  # fmt: skip
    ps = timemap.pieces(media["cuts"], Fraction(25))
    assert timemap.seam(2000, 3000, ps) == 2000 and timemap.seam(5000, 5200, ps) is None
    w = lambda t, a, b: {"text": t, "start_ms": a, "end_ms": b}  # noqa: E731
    captions = [
        {"id": "c1", "start_ms": 0, "end_ms": 900, "approved": True, "words": [w("Hej", 0, 900)]},
        {"id": "c2", "start_ms": 1000, "end_ms": 1500, "approved": False, "words": [w("toncoin", 1000, 1500)]},
        {"id": "c3", "start_ms": 1600, "end_ms": 2500, "approved": False, "words": [w("w", 1600, 1700),
                                                                                 w("górę", 1700, 2500)]},
    ]  # fmt: skip
    graphics = [{"id": "hook", "template": "hook_title", "start_ms": 0, "end_ms": 2400, "params": {"text": "FOMC!"}}]
    out = resolve_markers(media, captions, graphics)
    assert [(m["name"], m["ms"], m["duration_ms"], m["color"]) for m in out] == [
        ("Hook", 0, 2400, "Pink"),
        ("Sprawdź napisy", 1000, 1500, "Cyan"),
        ("Cięcie: dubel", 2000, 0, "Red"),  # the pause and the retake at one seam: one marker, worst reason
    ]
    assert out[1]["note"] == "toncoin w górę" and out[2]["note"] == "Wycięto 1.0 s: no to Bitcoin"
    assert resolve_markers({**media, "cuts": None}, [], []) == []  # no rough cut, nothing to show
    cam = resolve_markers({**media, "cuts": None}, [], [], [{"id": "c", "start_ms": 900, "end_ms": 2100, "zoom": 1.18}])
    assert [(m["name"], m["ms"], m["duration_ms"], m["color"]) for m in cam] == [
        ("Kamera: zbliżenie", 900, 1200, "Lavender")
    ]
    assert cam[0]["note"] == "prowadzący, 118%: tu skok, w MP4 płynny najazd"
