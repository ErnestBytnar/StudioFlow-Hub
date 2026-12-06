"""Parsers for the whole-VOD scan: YouTube subtitles (json3) and live chat replay.

Both are reduced to small, author-free files: the radar needs only *when* people reacted
and *what* was said, never who wrote a chat message.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_SPACE = re.compile(r"\s+")
# Auto-caption annotations that must never reach the captions: "[muzyka]", "[westchnienie]", ">>" (speaker change), "♪".
_NOISE = re.compile(r"\[[^\]]*\]|>>|♪")


def json3_to_transcript(path: Path, language: str, duration_ms: int | None) -> dict[str, Any]:
    """YouTube json3 subtitles -> Transcript@1 (word timing from auto captions, else spread evenly)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    events = [e for e in data.get("events", []) if e.get("segs") and "tStartMs" in e]
    words: list[dict[str, Any]] = []
    segments: list[dict[str, Any]] = []
    for i, ev in enumerate(events):
        start = int(ev["tStartMs"])
        end = start + int(ev.get("dDurationMs", 0) or 0)
        if i + 1 < len(events):
            end = min(end, int(events[i + 1]["tStartMs"])) if end > start else int(events[i + 1]["tStartMs"])
        end = max(end, start + 1)
        pieces: list[tuple[int | None, str]] = []
        for seg in ev["segs"]:
            text = _SPACE.sub(" ", _NOISE.sub(" ", str(seg.get("utf8", "")))).strip()
            if text:
                off = seg.get("tOffsetMs")
                pieces.append((start + int(off) if off is not None else None, text))
        if not pieces:
            continue
        ev_words: list[tuple[int | None, str]] = []
        for at, text in pieces:
            parts = text.split(" ")
            ev_words.append((at, parts[0]))
            ev_words.extend((None, p) for p in parts[1:])
        n = len(ev_words)
        times = []
        for k, (at, _t) in enumerate(ev_words):
            times.append(at if at is not None else start + (end - start) * k // n)
        times = [max(start, min(t, end - 1)) for t in times]
        for k, (_at, text) in enumerate(ev_words):
            w_end = times[k + 1] if k + 1 < n else end
            words.append({"text": text, "start_ms": times[k], "end_ms": max(w_end, times[k] + 1), "p": 1.0})
        segments.append({"start_ms": start, "end_ms": end, "text": " ".join(t for _a, t in ev_words)})
    words.sort(key=lambda w: w["start_ms"])
    return {
        "schema": "Transcript@1",
        "language": language,
        "duration_ms": duration_ms or (words[-1]["end_ms"] if words else 0),
        "model": "youtube-captions",
        "device": "",
        "words": words,
        "segments": segments,
    }


def _runs_text(runs: list[dict[str, Any]]) -> str:
    out = []
    for r in runs:
        if "text" in r:
            out.append(str(r["text"]))
        elif "emoji" in r:
            e = r["emoji"]
            label = e.get("emojiId") or ""
            if len(label) > 4:  # custom channel emoji: use its shortcut, e.g. :hand-pink-waving:
                label = (e.get("shortcuts") or [""])[0]
            out.append(str(label))
    return _SPACE.sub(" ", "".join(out)).strip()


def parse_live_chat(path: Path) -> list[dict[str, Any]]:
    """yt-dlp ``live_chat.json`` (JSON lines) -> [{t_ms, text, paid}], sorted, without authors."""
    out: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            replay = obj.get("replayChatItemAction") or {}
            try:
                t = int(replay.get("videoOffsetTimeMsec", -1))
            except (TypeError, ValueError):
                continue
            if t < 0:
                continue
            for action in replay.get("actions", []):
                item = (action.get("addChatItemAction") or {}).get("item") or {}
                if "liveChatTextMessageRenderer" in item:
                    msg, paid = item["liveChatTextMessageRenderer"], False
                elif "liveChatPaidMessageRenderer" in item:
                    msg, paid = item["liveChatPaidMessageRenderer"], True
                else:
                    continue
                text = _runs_text((msg.get("message") or {}).get("runs", []))
                if text or paid:
                    out.append({"t_ms": t, "text": text[:300], "paid": paid})
    out.sort(key=lambda m: m["t_ms"])
    return out


def pick_subtitles(files: list[Path], language: str) -> Path | None:
    """Prefer the original-language auto captions (``pl-orig``), then manual/auto ``pl``."""
    by_lang: dict[str, Path] = {}
    for f in files:
        parts = f.name.split(".")
        if len(parts) >= 3 and f.suffix == ".json3":
            by_lang[parts[-2]] = f
    for key in (f"{language}-orig", language):
        if key in by_lang:
            return by_lang[key]
    for key, f in by_lang.items():
        if key.startswith(language):
            return f
    return None


def heatmap(info: dict[str, Any]) -> list[dict[str, int | float]]:
    return [
        {"start_ms": round(float(h["start_time"]) * 1000), "end_ms": round(float(h["end_time"]) * 1000),
         "value": round(float(h.get("value", 0)), 4)}
        for h in info.get("heatmap") or []
        if "start_time" in h and "end_time" in h
    ]  # fmt: skip


def chapters(info: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"start_ms": round(float(c.get("start_time", 0)) * 1000), "end_ms": round(float(c.get("end_time", 0)) * 1000),
         "title": str(c.get("title", ""))[:200]}
        for c in info.get("chapters") or []
    ]  # fmt: skip
