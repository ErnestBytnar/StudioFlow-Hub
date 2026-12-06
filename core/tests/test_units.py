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
