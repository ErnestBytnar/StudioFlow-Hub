import json
import shutil
import subprocess
from pathlib import Path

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
