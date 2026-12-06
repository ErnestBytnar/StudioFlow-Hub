import json
from pathlib import Path

import scan


def test_auto_captions_word_timing(tmp_path: Path):
    data = {"events": [
        {"tStartMs": 1000, "dDurationMs": 3000, "segs": [{"utf8": "Bitcoin"}, {"utf8": " rośnie", "tOffsetMs": 600},
                                                         {"utf8": " dziś", "tOffsetMs": 1400}]},
        {"tStartMs": 2500, "aAppend": 1, "segs": [{"utf8": "\n"}]},
        {"tStartMs": 4000, "dDurationMs": 2000, "segs": [{"utf8": "Uwaga na to"}]},
        {"tStartMs": 6000, "dDurationMs": 1000, "segs": [{"utf8": "[muzyka]"}, {"utf8": " >> [oddech]"}]},
    ]}  # fmt: skip
    f = tmp_path / "subs.pl-orig.json3"
    f.write_text(json.dumps(data), encoding="utf-8")
    tr = scan.json3_to_transcript(f, "pl", 6000)
    words = [(w["text"], w["start_ms"]) for w in tr["words"]]
    assert words[:3] == [("Bitcoin", 1000), ("rośnie", 1600), ("dziś", 2400)]
    assert [w for w, _ in words[3:]] == ["Uwaga", "na", "to"] and words[4][1] > words[3][1]
    assert tr["schema"] == "Transcript@1" and tr["model"] == "youtube-captions"
    assert all(w["end_ms"] > w["start_ms"] for w in tr["words"])
    assert len(words) == 6  # caption annotations never reach the captions


def test_pick_subtitles_prefers_original_language(tmp_path: Path):
    files = [tmp_path / n for n in ("subs.en.json3", "subs.pl.json3", "subs.pl-orig.json3")]
    assert scan.pick_subtitles(files, "pl").name == "subs.pl-orig.json3"
    assert scan.pick_subtitles(files[:2], "pl").name == "subs.pl.json3"
    assert scan.pick_subtitles(files[:1], "pl") is None


def test_live_chat_without_authors(tmp_path: Path):
    def line(t: int, item: dict) -> str:
        return json.dumps({"replayChatItemAction": {"videoOffsetTimeMsec": str(t),
                                                    "actions": [{"addChatItemAction": {"item": item}}]}})  # fmt: skip

    text = {"liveChatTextMessageRenderer": {"message": {"runs": [{"text": "XD "}, {"emoji": {"emojiId": "🔥"}}]},
                                            "authorName": {"simpleText": "@ktoś"}}}  # fmt: skip
    paid = {"liveChatPaidMessageRenderer": {"message": {"runs": [{"text": "dzięki"}]}}}
    info = {"liveChatViewerEngagementMessageRenderer": {"message": {"runs": [{"text": "replay"}]}}}
    f = tmp_path / "subs.live_chat.json"
    f.write_text("\n".join([line(5000, paid), line(1000, text), line(0, info), "{zepsute"]), encoding="utf-8")
    chat = scan.parse_live_chat(f)
    assert chat == [{"t_ms": 1000, "text": "XD 🔥", "paid": False}, {"t_ms": 5000, "text": "dzięki", "paid": True}]
    assert "ktoś" not in json.dumps(chat, ensure_ascii=False)


def test_heatmap_and_chapters():
    info = {"heatmap": [{"start_time": 0.0, "end_time": 1.5, "value": 0.25}],
            "chapters": [{"start_time": 0, "end_time": 5, "title": "Intro"}]}  # fmt: skip
    assert scan.heatmap(info) == [{"start_ms": 0, "end_ms": 1500, "value": 0.25}]
    assert scan.chapters(info) == [{"start_ms": 0, "end_ms": 5000, "title": "Intro"}]
