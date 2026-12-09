from fractions import Fraction
from pathlib import Path

import pytest
from reel_plugin import ReelPlugin
from studioflow_sdk import reel_otio
from studioflow_sdk.testing import RecordingContext, invoke
from test_camera import TOOLS, _diff, _gray, _src, needs_ffmpeg

# Shared with apps/desktop/src/lib/fx.test.ts: (effect in ms at 25 fps, reel frame, values).
WHIP = {"id": "w", "kind": "whip", "start_ms": 1200, "end_ms": 1800, "lead_ms": 280, "strength": 1}
SLIDE = {"id": "s", "kind": "slide", "start_ms": 1000, "end_ms": 4000, "offset": 0.35}
FX_VECTORS = [
    (WHIP, 29, None),
    (WHIP, 30, {"dx": 0.0, "blur": 0.06}),
    (WHIP, 33, {"dx": -0.183673, "blur": 0.06}),
    (WHIP, 37, {"dx": 1.0, "blur": 0.06}),
    (WHIP, 40, {"dx": 0.390625, "blur": 0.06}),
    (WHIP, 45, None),
    ({**WHIP, "kind": "zoom", "strength": 2}, 35, {"zoom": 1.357143}),
    ({**WHIP, "kind": "flash", "direction": "right"}, 36, {"flash": 0.771429}),
    ({**WHIP, "kind": "shake", "lead_ms": 0}, 32, {"dx": -0.013258, "dy": -0.014853}),
    ({**WHIP, "kind": "glitch", "lead_ms": 0}, 33, {"dx": -0.024, "rgb": 14}),
    (SLIDE, 24, None),
    (SLIDE, 25, {"dy": 0.0}),
    (SLIDE, 28, {"dy": 0.0378}),
    (SLIDE, 33, {"dy": 0.3388}),
    (SLIDE, 60, {"dy": 0.35}),
    (SLIDE, 95, {"dy": 0.317347}),
    (SLIDE, 98, {"dy": 0.032653}),
    (SLIDE, 100, None),
]


@pytest.mark.parametrize(("item", "frame", "want"), FX_VECTORS)
def test_fx_curve_vectors(item, frame, want):
    fx = reel_otio.fx_frames([item], Fraction(25))[0]
    got = reel_otio.fx_values(fx, frame)
    if want is None:
        assert got is None
        return
    assert got is not None
    for key, value in want.items():
        assert got[key] == pytest.approx(value, abs=1e-4), key


def test_fx_snap_and_unknown_kinds():
    fps = Fraction(25)
    fx = reel_otio.fx_frames([WHIP, {**WHIP, "kind": "spin"}, {**WHIP, "end_ms": 1200}], fps)
    assert [(x["start"], x["frames"], x["peak"]) for x in fx] == [(30, 15, 37)]


def _expr(e: str, t: float) -> float:
    """Evaluate one of our ffmpeg expressions in Python (same functions, same names)."""
    import math

    env = {"t": t, "lt": lambda a, b: float(a < b), "floor": math.floor, "sin": math.sin, "cos": math.cos,
           "mod": lambda a, b: a % b, "if": None, "pow": pow, "min": min,
           "clip": lambda x, a, b: min(max(x, a), b)}  # fmt: skip
    src = e.replace("if(", "iff(")
    env["iff"] = lambda c, a, b: a if c else b
    return eval(src, {"__builtins__": {}}, env)  # noqa: S307 - our own expression strings


@pytest.mark.parametrize(("item", "frame", "want"), [v for v in FX_VECTORS if v[2] is not None])
def test_ffmpeg_expressions_follow_the_same_curves(item, frame, want):
    fps = Fraction(25)
    fx = reel_otio.fx_frames([item], fps)[0]
    exprs = reel_otio.fx_exprs(fx, fps)
    for key, value in want.items():
        if key in exprs:
            assert _expr(exprs[key], frame / 25) == pytest.approx(value, abs=1e-4), key


@needs_ffmpeg
def test_transitions_are_burnt_in_only_on_their_frames(tmp_path: Path):
    src = _src(tmp_path / "Łódź fx" / "ujęcie 1.mp4")
    media = {"width": 1080, "height": 1920, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    plugin = ReelPlugin()
    zoom = {**WHIP, "id": "z", "kind": "zoom", "start_ms": 400, "end_ms": 1000, "lead_ms": 280}
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "compose", tools=TOOLS), title="Efekty",
        source_path=str(src), media=media, in_ms=0, out_ms=3000, spec={"layout": "full"},
        segments=[[0, 1480], [1480, 3000]], fx=[WHIP, zoom],
    )  # fmt: skip
    plan = reel_otio.read_plan(comp["otio_path"])
    assert [x["kind"] for x in plan["fx"]] == ["zoom", "whip"]
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "render", tools=TOOLS),
                 otio_path=comp["otio_path"], encoder="libx264")  # fmt: skip
    for n in (5, 25, 50, 70):  # outside the effects: the plain picture
        assert _diff(_gray(out["path"], f"select='eq(n,{n})'"), _gray(str(src), f"select='eq(n,{n})'")) < 6, n
    # Zoom at its peak (frame 17): the centre crop of the same frame.
    fx = reel_otio.fx_frames([zoom], Fraction(25))[0]
    z = reel_otio.fx_values(fx, 17)["zoom"]  # type: ignore[index]
    cw, ch = 2 * round(1080 / z / 2), 2 * round(1920 / z / 2)
    ref = _gray(str(src), f"select='eq(n,17)',crop={cw}:{ch}:{(1080 - cw) // 2}:{(1920 - ch) // 2}")
    assert _diff(_gray(out["path"], "select='eq(n,17)'"), ref) < 8
    # Whip just before the cut: the picture is shifted and blurred, clearly not the plain frame.
    assert _diff(_gray(out["path"], "select='eq(n,35)'"), _gray(str(src), "select='eq(n,35)'")) > 12


@needs_ffmpeg
def test_split_slide_moves_the_whole_picture_down(tmp_path: Path):
    src = _src(tmp_path / "Łódź podział" / "ujęcie 1.mp4")
    media = {"width": 1080, "height": 1920, "fps": {"num": 25, "den": 1}, "duration_ms": 3000, "has_audio": True}
    plugin = ReelPlugin()
    slide = {**SLIDE, "start_ms": 400, "end_ms": 2600, "offset": 0.25}
    comp = invoke(
        plugin, "reel.compose@1", RecordingContext(tmp_path / "compose", tools=TOOLS), title="Podział",
        source_path=str(src), media=media, in_ms=0, out_ms=3000, spec={"layout": "full"}, fx=[slide],
    )  # fmt: skip
    out = invoke(plugin, "reel.render@1", RecordingContext(tmp_path / "render", tools=TOOLS),
                 otio_path=comp["otio_path"], encoder="libx264")  # fmt: skip
    assert _diff(_gray(out["path"], "select='eq(n,5)'"), _gray(str(src), "select='eq(n,5)'")) < 6
    # Held: the lower part of the frame is the source's top part, 480 px (a quarter) lower.
    got = _gray(out["path"], "select='eq(n,35)',crop=1080:1440:0:480")
    ref = _gray(str(src), "select='eq(n,35)',crop=1080:1440:0:0")
    assert _diff(got, ref) < 8
