from fractions import Fraction

from studioflow_core.services import timemap

FPS = Fraction(25)
NTSC = Fraction(30000, 1001)


def test_snap_merges_and_aligns_to_frames():
    # 500 ms = 12.5 frames -> 12 (same rounding as the OTIO document)
    assert timemap.snap([[1010, 2005], [0, 500], [1990, 3000]], FPS) == [[0, 480], [1000, 3000]]


def test_pieces_follow_whole_frames_at_29_97():
    ranges = timemap.snap([[0, 1000], [5000, 6000], [9000, 9500]], NTSC)
    ps = timemap.pieces(ranges, NTSC)
    # reel starts come from frame counts, so they match the OTIO clips exactly
    frames = [round(Fraction(p.reel_in, 1000) * NTSC) for p in ps]
    assert frames == [0, 30, 60]
    assert timemap.length(ps, NTSC) == round(Fraction(75) / NTSC * 1000)


def test_source_and_reel_time():
    ps = timemap.pieces([[1000, 2000], [3000, 4000]], FPS)
    assert timemap.to_reel(1500, ps) == 500
    assert timemap.to_reel(2500, ps) is None  # cut out
    assert timemap.to_reel(3200, ps) == 1200
    assert timemap.to_source(1200, ps) == 3200


def test_cut_words_are_dropped_and_the_rest_moves_up():
    ps = timemap.pieces([[0, 1000], [2000, 3000]], FPS)
    words = [
        {"text": "Bitcoin", "start_ms": 100, "end_ms": 500},
        {"text": "yyy", "start_ms": 1200, "end_ms": 1800},
        {"text": "rośnie", "start_ms": 2100, "end_ms": 2600},
    ]
    out = timemap.map_words(words, 0, ps)
    assert [(w["text"], w["start_ms"], w["end_ms"]) for w in out] == [("Bitcoin", 100, 500), ("rośnie", 1100, 1600)]


def test_captions_and_graphics_follow_a_new_cut():
    old = timemap.pieces([[0, 4000]], FPS)
    new = timemap.pieces([[0, 1000], [2000, 4000]], FPS)
    caps = [
        {"id": "c1", "start_ms": 100, "end_ms": 2600, "approved": True, "words": [
            {"text": "To", "start_ms": 100, "end_ms": 300, "emph": None},
            {"text": "yyy", "start_ms": 1200, "end_ms": 1800, "emph": None},
            {"text": "ważne", "start_ms": 2100, "end_ms": 2600, "emph": True},
        ]},
    ]  # fmt: skip
    out = timemap.remap_captions(caps, old, new)
    assert [(w["text"], w["start_ms"]) for w in out[0]["words"]] == [("To", 100), ("ważne", 1100)]
    assert (out[0]["start_ms"], out[0]["end_ms"], out[0]["approved"]) == (100, 1600, True)
    graphics = [
        {"id": "a", "start_ms": 2500, "end_ms": 3500},  # after the cut: moves up by 1 s
        {"id": "b", "start_ms": 1500, "end_ms": 2000},  # inside the cut: starts where the reel goes on
    ]
    moved = {g["id"]: (g["start_ms"], g["end_ms"]) for g in timemap.remap_graphics(graphics, old, new)}
    assert moved == {"a": (1500, 2500), "b": (1000, 1500)}
