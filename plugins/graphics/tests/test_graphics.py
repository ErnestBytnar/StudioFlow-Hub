from pathlib import Path

import chart
import director
import images
import keywords
import pytest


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


def test_spoken_numbers_polish():
    w = words(("Bitcoin", 0), ("po", 300), ("82", 600), ("tysiące", 900), ("dolarów", 1200), ("to", 2000),
              ("+40%", 3000), ("w", 3500), ("2024", 3800), ("i", 4000), ("3", 4300), ("razy", 4500),
              ("2", 5000), ("minuty", 5200), ("75 842", 6000))  # fmt: skip
    got = [(n.value_text, n.price_text, n.at_ms) for n in director.spoken_numbers(w)]
    assert got == [
        ("$82k", "82 000 $", 600),
        ("+40%", "", 3000),  # year 2024 and "2 minuty" are not graphics
        ("3x", "", 4300),
        ("75 842", "75 842 $", 6000),
    ]


def test_plan_rhythm_templates_and_places():
    w = words(("Bitcoina", 500), ("po", 800), ("82k", 1100), ("eth", 1500), ("solany", 6000), ("uwaga", 9500),
              ("render", 13000), ("link", 15000), ("spadki", 19000), ("bitcoin", 22000), ("+40%", 26000),
              ("krach", 29500))  # fmt: skip
    layout = {"layout": "face_chart", "split": 0.42, "order": "face_top", "caption_y": 0.40}
    got = director.plan(w, coins(), layout, 30000)
    assert [(g["template"], g["at_ms"]) for g in got] == [
        ("price_card", 1100),  # coin + spoken price; "eth" at 1500 is too close (min gap)
        ("coin_badge", 6000),  # "solany" (Polish inflection)
        ("word_stamp", 9500),
        ("word_stamp", 19000),  # "render"/"link" are ordinary words
        ("coin_badge", 22000),
        ("big_number", 26000),  # "krach" at 29.5 s is in the reel's last second
    ]
    card = got[0]
    assert card["params"]["price"] == "82 000 $" and card["coin"]["id"] == "bitcoin"
    # Cards in the face panel beside the head, numbers over the chart, none in the caption band.
    assert card["y"] < 0.33 and got[-1]["y"] > 0.48
    assert all(abs(g["y"] - 0.40) > 0.08 for g in got)
    assert all(g["end_ms"] <= 30000 - 150 for g in got)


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


def test_spoken_ranking_becomes_one_list_with_logos():
    w = words(("Solana,", 1000), ("numer", 1500), ("dziewięć.", 1800), ("Ethereum", 4000), ("miejsce", 4500),
              ("ósme", 4800), ("A", 7000), ("Bitcoin", 7300), ("numer", 7800), ("7", 8000),
              ("uwaga", 11000))  # fmt: skip
    out = director.plan(w, coins(), {"layout": "full"}, 20000)
    rank = out[0]
    assert rank["template"] == "ranking" and rank["start_ms"] == 0 and rank["end_ms"] == 19850
    assert rank["params"]["entries"].splitlines() == ["9 Solana @1.0", "8 Ethereum @4.0", "7 Bitcoin @7.3"]
    assert set(rank["logo_coins"]) == {"SOLANA", "ETHEREUM", "BITCOIN"}
    # The listed coins get no separate badges.
    assert not [i for i in out if i["template"] == "coin_badge"]
    assert director.rank_of("dziesiąte") == 10 and director.rank_of("11") is None


def test_no_ranking_without_three_places():
    w = words(("Solana", 1000), ("numer", 1500), ("jeden", 1800), ("Bitcoin", 4000))
    assert all(i["template"] != "ranking" for i in director.plan(w, coins(), {"layout": "full"}, 20000))


def test_camera_punches_in_on_accents_with_rest_between():
    w = words(("Bitcoina", 500), ("po", 800), ("82k", 1100), ("eth", 1500), ("solany", 6000), ("uwaga", 9500),
              ("render", 13000), ("link", 15000), ("spadki", 19000), ("bitcoin", 22000), ("+40%", 26000),
              ("krach", 29500))  # fmt: skip
    layout = {"layout": "face_chart", "split": 0.42, "order": "face_top", "caption_y": 0.40}
    items = director.plan(w, coins(), layout, 30000)
    moves = director.camera_plan(w, items, 30000)
    assert [(m["start_ms"], m["end_ms"], m["zoom"]) for m in moves] == [
        (0, 2400, director.PUSH_ZOOM),  # slow push while the hook is on screen ("82k" is too close to it)
        (9240, 10640, director.PUNCH_ZOOM),  # lands on "uwaga"
        (18740, 20140, director.PUNCH_ZOOM),  # "spadki"; the badge at 22 s is too close
        (25740, 27140, director.PUNCH_ZOOM),  # "+40%"; "krach" is in the last 1.5 s
    ]
    assert moves[1]["note"] == "Zbliżenie na „uwaga”" and all(m["target"] == "speaker" for m in moves)
    assert director.camera_plan(w[:2], [], 3000) == []  # too short for camera moves
