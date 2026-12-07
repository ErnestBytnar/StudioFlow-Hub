import itertools

from captions import build_chunks


def w(text, start, end):
    return {"text": text, "start_ms": start, "end_ms": end}


WORDS = [
    w("Bitcoin", 0, 400),
    w("dzisiaj", 420, 800),
    w("wybił", 820, 1100),
    w("w", 1120, 1200),
    w("górę.", 1220, 1600),
    w("Patrzcie", 2600, 3000),
    w("na", 3020, 3100),
    w("wykres", 3120, 3500),
]


def test_chunks_respect_limits_and_sentence_end():
    chunks = build_chunks(WORDS, {"max_words": 3, "max_chars": 16})
    texts = [" ".join(x["text"] for x in c["words"]) for c in chunks]
    assert texts[0] == "Bitcoin dzisiaj"  # 'wybił' would exceed 16 chars
    assert all(len(c["words"]) <= 3 for c in chunks)
    # sentence end forces a break after 'górę.'
    assert any(t.endswith("górę.") for t in texts)


def test_single_letter_word_never_ends_a_chunk():
    chunks = build_chunks(WORDS, {"max_words": 4, "max_chars": 40})
    for c in chunks[:-1]:
        assert c["words"][-1]["text"].lower() not in {"a", "i", "o", "u", "w", "z"}
    assert any(c["words"][0]["text"] == "w" for c in chunks)


def test_gaps_are_bridged_and_times_are_integers():
    chunks = build_chunks(WORDS, {"max_words": 2, "max_chars": 40})
    for a, b in itertools.pairwise(chunks):
        assert isinstance(a["start_ms"], int) and isinstance(a["end_ms"], int)
        assert a["end_ms"] <= b["start_ms"]
        if b["start_ms"] - a["words"][-1]["end_ms"] <= 400:
            assert a["end_ms"] == b["start_ms"]
