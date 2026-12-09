import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
import signals as sig
from radar_plugin import LLM_SCHEMA, RadarPlugin, parse_llm
from studioflow_sdk.testing import RecordingContext, find_tools, invoke

TEMPLATE = Path(__file__).resolve().parents[3] / "prompts" / "radar-moments@1.md"


def _words(n_sentences: int = 60, sec_per_sentence: int = 6) -> list[dict]:
    words = []
    for s in range(n_sentences):
        base = s * sec_per_sentence * 1000
        text = ["To", "jest", "zdanie", f"numer{s}", "o", "bitcoinie."]
        if s == 30:
            text = ["Uwaga,", "nikt", "wam", "tego", "nie", "powie!"]
        for k, t in enumerate(text):
            words.append({"text": t, "start_ms": base + k * 800, "end_ms": base + k * 800 + 700, "p": 1.0})
    return words


def test_sentences_split_on_punctuation_and_gaps():
    s = sig.split_sentences(_words(3))
    assert [x.id for x in s] == [0, 1, 2] and s[1].text.endswith("bitcoinie.")
    gap = [{"text": "a", "start_ms": 0, "end_ms": 100}, {"text": "b", "start_ms": 5000, "end_ms": 5100}]
    assert len(sig.split_sentences(gap)) == 2


def test_template_sections_and_placeholders():
    p = sig.render_template(TEMPLATE.read_text(encoding="utf-8"), {"transcript": "s0 [0:00:00] Hej", "count": "6"})
    assert "montażystą" in p["system"] and "s0 [0:00:00] Hej" in p["user"] and "do 6 najlepszych" in p["user"]
    assert p["user"].index("<transkrypt>") < p["user"].index("Wybierz")  # stable context first (caching)


def test_parse_llm_validates_and_clamps():
    r = parse_llm(
        '```json\n{"moments":[{"start_id":3,"end_id":5,"score":140,"title":"T","hook":"H","reason":"R"}]}\n```'
    )
    assert r.moments[0].score == 100
    with pytest.raises(ValueError):
        parse_llm('{"moments":[{"start_id":"x"}]}')
    # schema stays compatible with Claude structured outputs: no numeric bounds, closed objects
    item = LLM_SCHEMA["properties"]["moments"]["items"]
    assert item["additionalProperties"] is False and "minimum" not in json.dumps(LLM_SCHEMA)


@pytest.fixture
def media(tmp_path: Path):
    tools = find_tools()
    if not tools.get("ffmpeg"):
        pytest.skip("ffmpeg not available")
    # 6 minutes of quiet tone, loud between 180 s and 200 s (sentence 30 starts at 180 s)
    audio = tmp_path / "dźwięk Łódź.m4a"
    subprocess.run(
        [tools["ffmpeg"], "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=360",
         "-af", "volume='if(between(t,180,200),1.0,0.05)':eval=frame", "-c:a", "aac", str(audio)],
        check=True, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    transcript = tmp_path / "transcript.json"
    transcript.write_text(json.dumps({"schema": "Transcript@1", "words": _words()}), encoding="utf-8")
    chat = tmp_path / "chat.json"
    msgs = [{"t_ms": t * 1000, "text": "ok", "paid": False} for t in range(0, 360, 20)]
    msgs += [{"t_ms": (195 + k % 10) * 1000, "text": "XDDD 🔥", "paid": False} for k in range(40)]
    chat.write_text(json.dumps(msgs), encoding="utf-8")
    template = tmp_path / "radar-moments@1.md"
    shutil.copy(TEMPLATE, template)
    return tools, audio, transcript, chat, template


def test_signals_then_finalize_with_and_without_ai(media, tmp_path: Path):
    tools, audio, transcript, chat, template = media
    plugin = RadarPlugin()
    ctx = RecordingContext(tmp_path / "sig", tools=tools)
    out = invoke(plugin, "moments.signals@1", ctx, transcript_path=str(transcript), audio_path=str(audio),
                 prompt_template=str(template), chat_path=str(chat), duration_ms=360_000, min_s=20, max_s=40,
                 count=2, mode="shortlist")  # fmt: skip
    data = json.loads(Path(out["signals_path"]).read_text(encoding="utf-8"))
    best = max(data["candidates"], key=lambda c: c["score"])
    assert best["start_ms"] <= 190_000 <= best["end_ms"]  # loud voice + chat wave + hook words
    assert any(t.startswith("czat ×") for t in best["tags"]) and "mocniejszy głos" in best["tags"]
    prompt = json.loads(Path(out["prompt_path"]).read_text(encoding="utf-8"))
    assert "s30 [0:03:00] Uwaga, nikt wam tego nie powie!" in prompt["user"]
    assert out["est_input_tokens"] > 100 and out["has_chat"]

    local = invoke(plugin, "moments.finalize@1", RecordingContext(tmp_path / "f1", tools=tools),
                   signals_path=out["signals_path"], count=2)  # fmt: skip
    assert not local["used_ai"] and local["moments"][0]["start_ms"] <= 190_000 <= local["moments"][0]["end_ms"]

    answer = tmp_path / "answer.json"
    answer.write_text(json.dumps({"moments": [
        {"start_id": 30, "end_id": 99, "score": 91, "title": "Nikt wam nie powie", "hook": "UWAGA", "reason": "hook"},
        {"start_id": 31, "end_id": 33, "score": 50, "title": "Nakłada się", "hook": "", "reason": ""},
        {"start_id": 5, "end_id": 6, "score": 40, "title": "Za krótkie", "hook": "", "reason": ""},
    ]}), encoding="utf-8")  # fmt: skip
    ai = invoke(plugin, "moments.finalize@1", RecordingContext(tmp_path / "f2", tools=tools),
                signals_path=out["signals_path"], count=2, result_path=str(answer))  # fmt: skip
    m = ai["moments"]
    assert ai["used_ai"] and m[0]["title"] == "Nikt wam nie powie" and m[0]["start_ms"] == 180_000 - 200
    assert 20_000 <= m[0]["end_ms"] - m[0]["start_ms"] <= 40_000 + 500  # end clamped to max length
    assert "Nakłada się" not in [x["title"] for x in m]  # overlapping lower-scored moment dropped
    short = next(x for x in m if x["title"] == "Za krótkie")
    assert short["end_ms"] - short["start_ms"] >= 20_000  # extended to the minimum length


def test_tools_harness():
    assert find_tools() is not None


def test_clock_parsing_and_gemini_picks_relative_or_absolute(tmp_path: Path):
    assert sig.parse_clock("1:02:03") == 3_723_000 and sig.parse_clock("02:03") == 123_000
    assert sig.parse_clock("45.5s") == 45_500 and sig.parse_clock("ok") is None
    part2 = [{"start": "0:03:00", "end": "0:03:40", "score": 90, "why": "relative"}]  # inside a 45-min part
    part1 = [{"start": "0:10:00", "end": "0:10:30", "score": 70, "why": "abs"}, {"start": "x", "end": "1"}]
    res = tmp_path / "video.json"
    res.write_text(json.dumps({"parts": [
        {"start_ms": 0, "end_ms": 2_700_000, "text": json.dumps({"moments": part1})},
        {"start_ms": 2_700_000, "end_ms": 5_400_000, "text": json.dumps({"moments": part2})},
        {"start_ms": 0, "end_ms": None, "text": "not json"},
    ]}), encoding="utf-8")  # fmt: skip
    picks = sig.video_picks(res, 5_400_000)
    assert [(p["start_ms"], p["why"]) for p in picks] == [(600_000, "abs"), (2_880_000, "relative")]


def test_regions_cover_signal_peaks_and_gemini_picks_only():
    n = 3600  # one hour, chat wave at 20:00, Gemini likes 45:00
    energy = np.full(n, -30.0, dtype=np.float32)
    chat = [{"t_ms": (1200 + k % 20 + sig.CHAT_DELAY_S) * 1000, "text": "XD", "paid": False} for k in range(200)]
    picks = [{"start_ms": 2_700_000, "end_ms": 2_730_000, "score": 85, "why": "w"}]
    series = sig.build_series(n, energy, chat, [], None, picks)
    ranges = sig.regions(series, n * 1000, 45_000, 3, picks)
    assert ranges is not None and sum(b - a for a, b in ranges) < 0.3 * n * 1000
    assert any(a <= 1_200_000 <= b for a, b in ranges) and any(a <= 2_715_000 <= b for a, b in ranges)
    short = sig.build_series(120, np.zeros(120, dtype=np.float32), None, [], None)
    assert sig.regions(short, 120_000, 60_000, 8) is None  # short recording: transcribe all of it


def test_windows_never_span_untranscribed_gaps():
    words = []
    for base in (0, 300_000):  # two transcribed regions, 5 minutes apart
        for s in range(8):
            for k, t in enumerate(["Zdanie", "o", "bitcoinie."]):
                words.append(
                    {"text": t, "start_ms": base + s * 3000 + k * 900, "end_ms": base + s * 3000 + k * 900 + 800}
                )
    sents = sig.split_sentences(words)
    series = sig.build_series(400, np.zeros(400, dtype=np.float32), None, [], sents)
    wins = sig.candidate_windows(sents, series, 10_000, 30_000)
    assert wins and all(w.end_ms - w.start_ms <= 30_000 for w in wins)
    assert all((w.start_ms < 300_000) == (w.end_ms < 300_000) for w in wins)


def test_read_out_ad_ranks_below_the_same_signal_without_it():
    sents = [
        sig.Sentence(0, 0, 9000, "Bitcoin właśnie przebił opór, patrzcie na wykres."),
        sig.Sentence(1, 10000, 19000, "To jest moment, na który czekaliśmy od miesięcy."),
        sig.Sentence(2, 20000, 29000, "Zarejestruj się z linku w opisie i odbierz bonus na start."),
        sig.Sentence(3, 30000, 39000, "Z kodem rabatowym masz zniżkę na prowizje."),
    ]
    n = 40
    series = sig.build_series(n, np.ones(n, dtype=np.float32), None, [], sents)
    wins = {(w.i, w.j): w for w in sig.candidate_windows(sents, series, 15000, 20000)}
    talk, ad = wins[(0, 1)], wins[(2, 3)]
    assert "reklama / sponsor?" in ad.tags and "reklama / sponsor?" not in talk.tags
    assert ad.score < talk.score * 0.5


JUDGE_TEMPLATE = TEMPLATE.parent / "radar-judge@1.md"


def test_short_list_then_the_judge_leads_the_ranking(media, tmp_path: Path):
    tools, audio, transcript, chat, template = media
    plugin = RadarPlugin()
    out = invoke(plugin, "moments.signals@1", RecordingContext(tmp_path / "sig", tools=tools),
                 transcript_path=str(transcript), audio_path=str(audio), prompt_template=str(template),
                 chat_path=str(chat), duration_ms=360_000, min_s=20, max_s=40, count=2,
                 taste="WYBRANE: „Nikt wam nie powie”")  # fmt: skip
    prompt = json.loads(Path(out["prompt_path"]).read_text(encoding="utf-8"))
    assert "WYBRANE: „Nikt wam nie powie”" in prompt["user"]
    answer = tmp_path / "answer.json"
    answer.write_text(json.dumps({"moments": [
        {"start_id": 40, "end_id": 44, "score": 88, "title": "Tekstowy faworyt", "hook": "H", "reason": "r"},
    ]}), encoding="utf-8")  # fmt: skip
    url = "https://www.youtube.com/watch?v=abc"
    sl = invoke(plugin, "moments.shortlist@1", RecordingContext(tmp_path / "sl", tools=tools),
                signals_path=out["signals_path"], prompt_template=str(JUDGE_TEMPLATE), result_path=str(answer),
                video_url=url, count=2, client="Klein", taste="(brak)")  # fmt: skip
    items = json.loads(Path(sl["shortlist_path"]).read_text(encoding="utf-8"))["items"]
    clips = sl["clips"]
    # The text ranking's pick first, then signal candidates; at least 9, never overlapping much.
    assert sl["count"] == len(items) == len(clips) >= 9 and items[0]["source"] == "ai" and items[0]["i"] == 40
    assert [c["label"] for c in clips[:3]] == ["K1", "K2", "K3"]
    k1 = clips[0]
    assert k1["text"].splitlines()[0].startswith("s38 [0:03:48]") and k1["start_ms"] < 240_000 < k1["end_ms"]
    judge_prompt = json.loads(Path(sl["prompt_path"]).read_text(encoding="utf-8"))
    assert "Klein" in judge_prompt["system"] and "od 20 do 40 sekund" in judge_prompt["system"]
    # A file (no link): the same short list, nothing to watch.
    no_link = invoke(plugin, "moments.shortlist@1", RecordingContext(tmp_path / "sl2", tools=tools),
                     signals_path=out["signals_path"], prompt_template=str(JUDGE_TEMPLATE),
                     result_path=str(answer), count=2)  # fmt: skip
    assert no_link["clips"] == [] and no_link["count"] == sl["count"]

    # Gemini watched them: K2 (a signal candidate) wins, K1 is cut to the edges it chose,
    # an answer outside the schema is skipped, the clip it was about keeps its old score.
    k2 = items[1]
    verdicts = {"answers": [
        {"labels": ["K1", "K2"], "text": json.dumps({"clips": [
            {"label": "K1", "score": 40, "hook": 3, "standalone": 6, "payoff": 4, "emotion": 3, "visual": 4,
             "start_id": 41, "end_id": 43, "title": "Słabszy", "hook_text": "", "reason": "nudne"},
            {"label": "k2", "score": 97, "hook": 10, "standalone": 9, "payoff": 9, "emotion": 12, "visual": 8,
             "start_id": k2["i"], "end_id": k2["j"], "title": "Gemini to widział", "hook_text": "PATRZ",
             "reason": "reakcja i wykres"},
        ]})},
        {"labels": ["K3"], "text": "to nie jest JSON"},
    ]}  # fmt: skip
    judge = tmp_path / "judge.json"
    judge.write_text(json.dumps(verdicts), encoding="utf-8")
    fin = invoke(plugin, "moments.finalize@1", RecordingContext(tmp_path / "fin", tools=tools),
                 signals_path=out["signals_path"], count=2, result_path=str(answer),
                 shortlist_path=sl["shortlist_path"], judge_path=str(judge))  # fmt: skip
    m = fin["moments"]
    assert fin["used_ai"] and fin["judged"] == 2
    assert m[0]["title"] == "Gemini to widział" and m[0]["hook"] == "PATRZ" and m[0]["judge"]["emotion"] == 10
    assert "obejrzane przez Gemini" in m[0]["tags"] and m[0]["score"] >= 80
    weak = next(x for x in m if x["title"] == "Słabszy")
    assert weak["start_ms"] == 41 * 6000 - 200 and weak["judge"]["score"] == 40
    # 65 % what Gemini saw, 20 % the text ranking, 15 % local signals (local_score is rounded)
    assert abs(weak["score"] - (0.65 * 40 + 0.20 * 88 + 0.15 * weak["local_score"])) <= 1
    assert all(x["judge"] is None for x in m if x["title"] not in ("Gemini to widział", "Słabszy"))
