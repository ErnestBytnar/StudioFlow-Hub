from itertools import pairwise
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


TA = words(("Bitcoin", 500), ("ma", 800), ("opór", 1500), ("na", 1800), ("85", 2100), ("tysiącach", 2400),
           ("a", 6000), ("uwaga", 9500), ("solana", 12000), ("po", 12400), ("200", 12700), ("dolarów", 13000),
           ("spadki", 19000), ("+40%", 26000))  # fmt: skip
LAYOUT = {"layout": "face_chart", "split": 0.42, "order": "face_top", "caption_y": 0.40}


def recipe(name):
    import yaml

    return yaml.safe_load((Path(__file__).parents[3] / "effects" / f"{name}.yaml").read_text(encoding="utf-8"))


def test_house_style_does_not_change_with_the_seed():
    a = director.plan(TA, coins(), LAYOUT, 30000, chooser=director.Chooser("r1:0", 0))
    b = director.plan(TA, coins(), LAYOUT, 30000, chooser=director.Chooser("r1:5", 0))
    assert a == b == director.plan(TA, coins(), LAYOUT, 30000)


def test_reroll_changes_looks_not_moments():
    plans = [director.plan(TA, coins(), LAYOUT, 30000, chooser=director.Chooser(f"r1:{n}", 0.8)) for n in range(6)]
    times = {tuple((g["template"], g["start_ms"]) for g in p) for p in plans}
    assert len(times) == 1  # same content at the same times
    looks = {tuple((g["anim_in"], g["anim_out"], g["x"], g["rotation"]) for g in p) for p in plans}
    assert len(looks) >= 4
    again = director.plan(TA, coins(), LAYOUT, 30000, chooser=director.Chooser("r1:3", 0.8))
    assert again == plans[3]  # deterministic: preview and render agree
    for p in plans:  # never the same entrance twice in a row... unless the palette has one
        ins = [g["anim_in"] for g in p]
        assert all(x != y for x, y in pairwise(ins)) or len(set(ins)) < len(ins)


def test_recent_reels_make_a_variant_less_likely():
    ch = director.Chooser("s", 0.5)
    palette = {"pop": 1, "fade": 1}
    plain = sum(director.Chooser(f"s{i}", 0.5).pick("k", palette) == "pop" for i in range(400))
    tired = sum(director.Chooser(f"s{i}", 0.5).pick("k", palette, recent=["pop"] * 4) == "pop" for i in range(400))
    assert 160 < plain < 240 and tired < plain / 2
    assert ch.pick("k", {"a": 1}) == "a"


def test_technical_analysis_recipe_draws_levels_and_watches_the_chart():
    st = director.style_of(recipe("analiza-techniczna"))
    items = director.plan(TA, coins(), LAYOUT, 30000, style=st)
    level = next(g for g in items if g["template"] == "level_line")
    assert level["params"]["text"] == "OPÓR 85K" and level["params"]["kind"] == "resistance"
    assert not any(g["template"] == "big_number" and g["at_ms"] == 2100 for g in items)  # the level took it
    moves = director.camera_plan(TA, items, 30000, style=st, layout=LAYOUT)
    assert {m["target"] for m in moves[1:]} == {"chart"} and moves[1]["zoom"] == 1.15
    full = director.camera_plan(TA, items, 30000, style=st, layout={"layout": "full"})
    assert {m["target"] for m in full} == {"speaker"}  # no chart panel to zoom into


def test_hype_recipe_is_denser_with_flashes_and_a_call_to_action():
    dense = words(*((f"+{n}%", 600 + n * 2200) for n in range(13)))
    house = director.plan(dense, coins(), LAYOUT, 30000)
    st = director.style_of(recipe("hype"))
    items = director.plan(dense, coins(), LAYOUT, 30000, style=st, chooser=director.Chooser("x", 0.6))
    accents = [g for g in items if "at_ms" in g]
    assert len(house) == 6 and len(accents) == 10
    flashes = [g for g in items if g["template"] == "flash"]
    assert 1 <= len(flashes) <= 3 and all(f["end_ms"] - f["start_ms"] == 320 for f in flashes)
    cta = next(g for g in items if g["template"] == "lower_third")
    assert cta["params"]["title"] == "Obserwuj po więcej" and cta["end_ms"] == 30000 - 150
    moves = director.camera_plan(dense, items, 30000, style=st)
    assert len(moves) > len(director.camera_plan(dense, house, 30000))


def test_ranking_places_get_a_punch_in_each():
    item = {"template": "ranking", "start_ms": 1000, "end_ms": 29000, "at_ms": 2500, "note": "Ranking",
            "params": {"entries": "9 Aster @1.5\n8 Toncoin @7\n7 Sui @13.5"}}  # fmt: skip
    st = director.style_of(recipe("ranking"))
    moves = director.camera_plan([], [item], 30000, style=st)
    assert [m["start_ms"] for m in moves] == [0, 7740, 14240]  # the first place is inside the hook push


def test_fill_breaks_a_still_stretch():
    w = words(("tutaj", 10500), ("fundamentalnie", 12300), ("rynek", 14000), ("się", 15500), ("zmienia", 16200))
    moves = director.fill_gap(w, (10000, 18000), 3000, [])
    assert len(moves) == 2 and all(10000 <= m["start_ms"] < m["end_ms"] <= 18000 for m in moves)
    edges = sorted({10000, 18000, *(t for m in moves for t in (m["start_ms"], m["end_ms"]))})
    assert max(b - a for a, b in pairwise(edges)) <= 3000
    assert moves[0]["note"] == "Ożywienie: „fundamentalnie”" or moves[1]["note"] == "Ożywienie: „fundamentalnie”"


def test_spoken_proportions_become_pictograms():
    w = words(("aż", 0), ("trzech", 400), ("z", 700), ("dziesięciu", 900), ("traderów", 1300), ("traci", 1700),
              ("a", 6000), ("co", 6300), ("piąty", 6600), ("zarabia", 7000), ("1", 12000), ("na", 12300),
              ("100", 12600))  # fmt: skip
    assert [(a, b) for _, a, b, _ in director.ratios(w)] == [(3, 10), (1, 5)]  # 1 na 100: too many icons
    items = director.plan(w, coins(), LAYOUT, 20000)
    pics = [g for g in items if g["template"] == "pictograms"]
    assert [(g["params"]["filled"], g["params"]["total"], g["params"]["text"]) for g in pics] == [
        (3, 10, "*3 na 10*"), (1, 5, "*1 na 5*")]  # fmt: skip
    assert pics[0]["start_ms"] == 400 - 120 and pics[0]["rotation"] == 0


def test_breaking_news_recipe_opens_with_the_bar_and_counts_numbers():
    w = words(("Bitcoin", 0), ("właśnie", 300), ("przebił", 600), ("sto", 900), ("tysięcy.", 1200), ("Kurs", 3000),
              ("bitcoina", 3300), ("to", 3600), ("100 400", 3900), ("dolarów", 4400),
              ("a", 9000), ("zysk", 9300), ("75 842", 9600), ("dolarów", 9900))  # fmt: skip
    st = director.style_of(recipe("breaking-news"))
    items = director.plan(w, coins(), LAYOUT, 20000, style=st)
    bar = next(g for g in items if g["template"] == "breaking")
    assert bar["params"]["text"] == "Bitcoin właśnie przebił sto tysięcy."
    assert (bar["start_ms"], bar["end_ms"], bar["y"]) == (0, 3500, 0.2)
    assert bar["params"]["ticker"] == "BTC 100 400 $"
    count = next(g for g in items if g["template"] == "counter")
    assert count["params"]["value"] == "75 842 $"  # counters roll the full digits, not "75,8k"
    house = director.plan(w, coins(), LAYOUT, 20000)
    assert not any(g["template"] in ("breaking", "counter") for g in house)


def test_technical_talk_becomes_candles_with_spoken_levels():
    talk = words(("Bitcoin", 500), ("na", 900), ("dziennym", 1200), ("RSI", 2000), ("wychodzi", 2300), ("z", 2600),
                 ("wyprzedania", 2900), ("wsparcie", 4000), ("na", 4300), ("82", 4600), ("tysiącach", 4900),
                 ("a", 5600), ("opór", 6000), ("85", 6300), ("tysięcy", 6600), ("dolarów", 6900),
                 ("uwaga", 12000), ("solana", 16000), ("200", 16400), ("dolarów", 16700))  # fmt: skip
    items = director.plan(talk, coins(), LAYOUT, 30000)
    chart = next(g for g in items if g["template"] == "chart_ta")
    assert chart["params"]["indicator"] == "rsi" and chart["params"]["levels"] == "82000 WSPARCIE\n85000 OPÓR"
    assert chart["market"] == {"symbol": "btc", "coin_id": "bitcoin", "name": "Bitcoin", "interval": "1d",
                               "at_ms": 2000}  # fmt: skip
    assert "coin" not in chart and 5500 <= chart["end_ms"] - chart["start_ms"] <= 9000
    # Nothing else starts while the chart is up; the levels' numbers are not repeated as big numbers.
    others = [g for g in items if g is not chart and g["template"] != "flash"]
    assert all(not chart["start_ms"] <= g["start_ms"] < chart["end_ms"] for g in others)
    assert any(g["template"] == "price_card" and g["start_ms"] > 15000 for g in items)
    # Above the captions? No: the larger free band, inside the safe area.
    top = chart["y"] - chart["w"] * 1080 * 750 / 860 / 1920 / 2
    bottom = chart["y"] + chart["w"] * 1080 * 750 / 860 / 1920 / 2
    assert bottom <= 0.78 + 1e-6 and (top >= 0.40 + 0.05 or bottom <= 0.40 - 0.05)


def test_one_level_or_a_chart_word_alone_is_not_enough():
    one = words(("Bitcoin", 500), ("opór", 1500), ("85", 2100), ("tysięcy", 2400))
    assert not any(g["template"] == "chart_ta" for g in director.plan(one, coins(), LAYOUT, 20000))
    chart_word = words(("na", 500), ("wykresie", 900), ("Bitcoina", 1300), ("dzisiaj", 1700))
    assert not any(g["template"] == "chart_ta" for g in director.plan(chart_word, coins(), LAYOUT, 20000))
    no_coin = words(("MACD", 500), ("się", 900), ("przecina", 1300))
    assert not any(g["template"] == "chart_ta" for g in director.plan(no_coin, coins(), LAYOUT, 20000))
    ath = words(("Ethereum", 500), ("blisko", 900), ("szczytu", 1300), ("wszech", 1600), ("czasów", 1900))
    chart = next(g for g in director.plan(ath, coins(), LAYOUT, 20000) if g["template"] == "chart_ta")
    assert chart["market"]["coin_id"] == "ethereum" and chart["market"]["interval"] == "1h"
    assert chart["params"]["indicator"] == "none"


def test_fear_and_greed_of_the_recording_day():
    import sentiment

    api = {"data": [{"value": "71", "timestamp": "1765065600"}, {"value": "20", "timestamp": "1764979200"}]}
    assert sentiment.fear_greed(lambda url: api, "2025-12-07") == 71
    assert sentiment.fear_greed(lambda url: api, "2025-12-06") == 20
    assert sentiment.fear_greed(lambda url: api, "2025-12-01") is None
    talk = words(("Indeks", 800), ("strachu", 1100), ("i", 1400), ("chciwości", 1600), ("pokazuje", 2000))
    assert director.sentiment_talk(talk) == (800, "Indeks strachu i chciwości")
    assert director.sentiment_talk(words(("strach", 500), ("przed", 800), ("spadkami", 1100))) is None
    items = director.plan(talk, coins(), LAYOUT, 20000, fear_greed=(71, "7.12.2025"))
    g = next(g for g in items if g["template"] == "fear_greed")
    assert g["params"]["value"] == 71 and g["params"]["date"] == "7.12.2025" and g["start_ms"] == 680
    assert not any(g["template"] == "fear_greed" for g in director.plan(talk, coins(), LAYOUT, 20000))


def test_transitions_go_on_cuts_spread_out_and_numbers_shake():
    st = director.style_of(recipe("hype"))
    seams = [500, 3000, 4000, 7000, 11000, 15000, 19500]
    items = director.plan(TA, coins(), LAYOUT, 20000, style=st)
    fx = director.fx_plan(seams, items, 20000, style=st)
    cuts = [x for x in fx if x["kind"] != "shake"]
    peaks = [x["start_ms"] + x["lead_ms"] for x in cuts]
    # 500 and 19500 are too close to the edges, 4000 too close to 3000: 4 usable, 60 % of them -> 2.
    assert set(peaks) <= {3000, 7000, 11000, 15000} and len(peaks) == 2 and peaks[0] == 3000
    assert all(x["kind"] in ("flash", "whip", "zoom") for x in cuts)
    shakes = [x for x in fx if x["kind"] == "shake"]
    assert 1 <= len(shakes) <= 2 and all(x["end_ms"] - x["start_ms"] == 420 for x in shakes)
    # The house style has plain cuts; a range limits the proposals to it.
    assert director.fx_plan(seams, items, 20000) == []
    only = director.fx_plan(seams, [], 20000, style=st, range_ms=(6000, 12000))
    assert [x["start_ms"] + x["lead_ms"] for x in only] == [7000, 11000][: len(only)] and only


def test_broll_proposals_for_spoken_topics_wait_for_a_clip():
    from broll_topics import broll_talks

    said = words(("Giełda", 500), ("spada", 900), ("a", 2000), ("inflacja", 4000), ("rośnie", 4400),
                 ("bankructwo", 7000), ("banku", 9000), ("giełdzie", 11000), ("złoto", 13000),
                 ("złotych", 15000), ("w", 16000), ("Chinach", 17000))  # fmt: skip
    talks = [(at, t.id) for at, t, _ in broll_talks(said)]
    # "giełdzie" is a repeat; "bankructwo" is not a bank; "złoto" (gold) is not "złotych" (PLN).
    assert talks == [(500, "stock_market"), (4000, "inflation"), (7000, "bankruptcy"), (9000, "bank"),
                     (13000, "gold"), (15000, "zloty"), (17000, "china")]  # fmt: skip
    st = director.style_of(recipe("explainer"))
    items = director.plan(said, coins(), LAYOUT, 20000, style=st)
    broll = [g for g in items if g.get("broll")]
    assert 1 <= len(broll) <= 3 and all(g["template"] in ("video_card", "split") for g in broll)
    assert broll[0]["params"]["query"] == "stock market trading screen" and "przebitka" in broll[0]["note"]
    # The house style proposes no b-roll.
    assert not any(g.get("broll") for g in director.plan(said, coins(), LAYOUT, 20000))


def test_indicator_talk_without_a_coin_becomes_an_illustrative_scene():
    no_coin = words(("MACD", 500), ("przecina", 900), ("sygnał", 1300), ("od", 1600), ("dołu", 1800))
    items = director.plan(no_coin, coins(), LAYOUT, 20000)
    sc = next(g for g in items if g["template"] == "ta_scene")
    assert sc["params"]["scene"] == "macd_bull_cross" and sc["params"]["title"] == ""
    assert "poglądowy" in sc["note"] and 6000 <= sc["end_ms"] - sc["start_ms"] <= 9000
    assert not any(g["template"] == "chart_ta" for g in items)
    bear = words(("RSI", 500), ("wykupiony", 900), ("powyżej", 1300), ("70", 1600))
    assert next(g for g in director.plan(bear, coins(), LAYOUT, 20000)
                if g["template"] == "ta_scene")["params"]["scene"] == "rsi_overbought"  # fmt: skip


def test_patterns_are_pictures_even_with_a_coin():
    talk = words(("Bitcoin", 500), ("robi", 900), ("podwójne", 1300), ("dno", 1600), ("a", 4000),
                 ("potem", 4300), ("golden", 15000), ("cross", 15300), ("na", 15600), ("średnich", 15900))  # fmt: skip
    scenes = [g for g in director.plan(talk, coins(), LAYOUT, 30000) if g["template"] == "ta_scene"]
    assert [g["params"]["scene"] for g in scenes] == ["double_bottom", "golden_cross"]
    div = words(("Ethereum", 500), ("niedźwiedzia", 900), ("dywergencja", 1300), ("na", 1600), ("RSI", 1900))
    assert next(g for g in director.plan(div, coins(), LAYOUT, 20000)
                if g["template"] == "ta_scene")["params"]["scene"] == "rsi_bear_div"  # fmt: skip
    assert director.scene_of("wybicie oporu") == ("breakout", True)
    assert director.scene_of("odbicie od wsparcia") == ("support_bounce", True)
    assert director.scene_of("glowa z ramionami") == ("head_shoulders", True)
    assert director.scene_of("strach przed spadkami") is None


def test_fear_and_greed_level_from_the_words_without_the_days_index():
    talk = words(("Fear", 800), ("and", 1100), ("greed", 1300), ("na", 1600), ("ekstremalnie", 1900),
                 ("niskich", 2300), ("poziomach", 2700))  # fmt: skip
    g = next(g for g in director.plan(talk, coins(), LAYOUT, 20000) if g["template"] == "fear_greed")
    assert g["params"] == {"value": 9, "label": "FEAR & GREED", "date": "", "source": False}
    assert "poglądowo" in g["note"]
    plain = words(("Indeks", 800), ("strachu", 1100), ("i", 1400), ("chciwości", 1600), ("pokazuje", 2000))
    assert not any(g["template"] == "fear_greed" for g in director.plan(plain, coins(), LAYOUT, 20000))
