import json
from fractions import Fraction
from pathlib import Path

import anim
import chart
import images
import keywords
import pytest
from graphics_plugin import GraphicsPlugin
from PIL import Image
from studioflow_sdk.testing import RecordingContext, find_tools, invoke

# Shared with apps/desktop/src/lib/anim.test.ts: keep identical.
VECTORS = [
    (0, 2000, "pop", "fade", {"scale": 0.0, "alpha": 0.0}),
    (175, 2000, "pop", "fade", {"scale": 1.0877, "alpha": 1.0}),
    (1000, 2000, "pop", "fade", {"scale": 1.0, "alpha": 1.0}),
    (1875, 2000, "pop", "fade", {"scale": 1.0, "alpha": 0.5}),
    (100, 2000, "slide_up", "none", {"dy": 0.0437, "alpha": 0.1983}),
    (700, 3000, "draw", "none", {"reveal": 0.5, "alpha": 1.0}),
    (100, 400, "fade", "pop", {"alpha": 0.5, "scale": 1.0}),
]


@pytest.mark.parametrize(("t", "d", "ain", "aout", "expect"), VECTORS)
def test_anim_vectors(t, d, ain, aout, expect):
    st = anim.state(t, d, ain, aout)
    for k, v in expect.items():
        assert getattr(st, k) == pytest.approx(v, abs=1e-3), (k, st)


def test_frame_span_is_exact():
    assert keywords.norm("Bitcoina!") == "bitcoina"
    from items import frame_span

    assert frame_span(1000, 3000, Fraction(25)) == (25, 50)
    assert frame_span(0, 1001, Fraction(30000, 1001)) == (0, 30)


def coins():
    return [
        keywords.Coin("bitcoin", "btc", "Bitcoin", "https://x/btc.png"),
        keywords.Coin("ethereum", "eth", "Ethereum", "https://x/eth.png"),
        keywords.Coin("solana", "sol", "Solana", "https://x/sol.png"),
        keywords.Coin("render-token", "render", "Render", "https://x/r.png"),
        keywords.Coin("chainlink", "link", "Chainlink", "https://x/l.png"),
    ]


def words(*pairs):
    return [{"text": t, "start_ms": ms, "end_ms": ms + 300} for t, ms in pairs]


def test_proposals_polish_inflection_and_spacing():
    w = words(("Bitcoina", 500), ("i", 900), ("eth", 1500), ("solany", 5000), ("render", 10000),
              ("link", 15000), ("rakieta", 20000), ("bitcoin", 25000))  # fmt: skip
    got = keywords.propose(w, coins())
    assert [(p["key"], p["at_ms"]) for p in got] == [
        ("coin:bitcoin", 500),  # eth at 1500 is too close (min gap)
        ("coin:solana", 5000),  # "solany" (Polish inflection)
        ("icon:noto:rocket", 20000),  # "render"/"link" are ordinary words; bitcoin only once
    ]


def test_chart_render_layers():
    prices = [(1_700_000_000_000 + i * 3_600_000, 100 + i * (1 if i < 50 else -0.5)) for i in range(100)]
    base, reveal, meta = chart.render(prices, name="Bitcoin", symbol="btc", days="7", lang="pl")
    assert base.size == reveal.size == (chart.W, chart.H)
    assert meta["change_pct"] == pytest.approx(-49.5, abs=0.1)
    assert meta["line"] == chart.DOWN
    assert reveal.getchannel("A").getbbox() is not None
    assert chart.fmt_price(75842.4, "pl") == "75 842 $"
    assert chart.fmt_price(0.5123, "en") == "$0.5123"
    assert chart.fmt_change(-3.24, "pl") == "-3,2%"


def test_svg_and_trim(tmp_path: Path):
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        b'<rect x="2" y="2" width="6" height="3" fill="red"/></svg>'
    )
    im = images.load_rgba(svg)
    assert im.mode == "RGBA" and im.width == pytest.approx(2 * im.height, rel=0.05)


def test_render_items_full_frame_alpha(tmp_path: Path):
    tools = find_tools()
    src = tmp_path / "logo ąę.png"
    Image.new("RGBA", (200, 100), (255, 200, 0, 255)).save(src)
    chart_base = tmp_path / "b.png"
    chart_rev = tmp_path / "r.png"
    Image.new("RGBA", (300, 200), (0, 0, 0, 120)).save(chart_base)
    Image.new("RGBA", (300, 200), (0, 255, 0, 255)).save(chart_rev)
    items = [
        {"id": "a1", "start_ms": 400, "end_ms": 1600, "x": 0.5, "y": 0.3, "w": 0.4, "anim_in": "pop",
         "anim_out": "fade", "files": {"main": str(src)}},
        {"id": "b2", "start_ms": 0, "end_ms": 1000, "x": 0.9, "y": 0.9, "w": 0.5, "anim_in": "draw",
         "anim_out": "none", "files": {"base": str(chart_base), "reveal": str(chart_rev), "main": str(chart_rev)}},
    ]  # fmt: skip
    ctx = RecordingContext(tmp_path / "work", tools=tools)
    res = invoke(GraphicsPlugin(), "graphics.render_items@1", ctx, items=items, fps={"num": 25, "den": 1},
                 out_w=540, out_h=960)  # fmt: skip
    clips = res["clips"]
    assert [(c["start_frame"], c["frames"]) for c in clips] == [(10, 30), (0, 25)]
    import subprocess

    probe = subprocess.run(
        [tools["ffprobe"], "-v", "error", "-show_streams", "-of", "json", clips[0]["path"]],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    st = json.loads(probe.stdout)["streams"][0]
    # ProRes 4444 decodes as 12-bit
    assert (st["width"], st["height"], st["pix_fmt"], int(st["nb_frames"])) == (540, 960, "yuva444p12le", 30)
