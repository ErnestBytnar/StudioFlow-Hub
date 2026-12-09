"""Clip Radar: candidates from local signals, LLM ranking (any ``llm.structured@1``), final list."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import signals as sig
from pydantic import BaseModel, Field, ValidationError
from studioflow_sdk import Context, Plugin, PluginError, capability

# One schema for every provider: Claude structured outputs (additionalProperties false, no numeric
# bounds), Gemini and Ollama (plain JSON Schema). Bounds are enforced by validation below.
LLM_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["moments"],
    "properties": {
        "moments": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["start_id", "end_id", "score", "title", "hook", "reason"],
                "properties": {
                    "start_id": {"type": "integer", "description": "numer pierwszego zdania (sN -> N)"},
                    "end_id": {"type": "integer", "description": "numer ostatniego zdania (włącznie)"},
                    "score": {"type": "integer", "description": "potencjał rolki 0–100"},
                    "title": {"type": "string", "description": "tytuł rolki, do 60 znaków"},
                    "hook": {"type": "string", "description": "tekst na ekran w pierwszych sekundach, do 50 znaków"},
                    "reason": {"type": "string", "description": "dlaczego to zadziała, 1 zdanie"},
                },
            },
        }
    },
}


# Gemini watching the video answers with times (it has no transcript to number).
VIDEO_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["moments"],
    "properties": {
        "moments": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["start", "end", "score", "why"],
                "properties": {
                    "start": {"type": "string", "description": "początek, H:MM:SS od początku całego filmu"},
                    "end": {"type": "string", "description": "koniec, H:MM:SS od początku całego filmu"},
                    "score": {"type": "integer", "description": "potencjał rolki 0–100"},
                    "why": {"type": "string", "description": "co się dzieje i dlaczego to zadziała, 1 zdanie"},
                },
            },
        }
    },
}
VIDEO_PART_MS = 45 * 60 * 1000  # one Gemini request per 45 minutes of video (context and rate limits)

# The judge (second stage): Gemini watches only the short list, a few clips per request.
_SCORE = {"type": "integer", "description": "0–10"}
JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["clips"],
    "properties": {
        "clips": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["label", "score", "hook", "standalone", "payoff", "emotion", "visual", "start_id",
                             "end_id", "title", "hook_text", "reason"],
                "properties": {
                    "label": {"type": "string", "description": "etykieta fragmentu, np. K3"},
                    "score": {"type": "integer", "description": "całościowy potencjał rolki 0–100"},
                    "hook": _SCORE,
                    "standalone": _SCORE,
                    "payoff": _SCORE,
                    "emotion": _SCORE,
                    "visual": _SCORE,
                    "start_id": {"type": "integer", "description": "numer pierwszego zdania rolki (sN -> N)"},
                    "end_id": {"type": "integer", "description": "numer ostatniego zdania rolki (włącznie)"},
                    "title": {"type": "string", "description": "tytuł rolki, do 60 znaków"},
                    "hook_text": {"type": "string", "description": "tekst na ekran, do 50 znaków"},
                    "reason": {"type": "string", "description": "1 zdanie"},
                },
            },
        }
    },
}  # fmt: skip
JUDGE_KEYS = ("hook", "standalone", "payoff", "emotion", "visual")
SHORTLIST_MIN, SHORTLIST_MAX = 9, 18
CONTEXT_SENTENCES = 2  # shown around a candidate, so the judge can move its edges
CONTEXT_MAX_MS = 30_000  # ... but a clip stays at most this much longer than the longest reel
# Final score of a judged moment: what Gemini saw, the text ranking, the local signals.
W_JUDGE, W_TEXT, W_LOCAL = 0.65, 0.20, 0.15


def video_parts(duration_ms: int) -> list[list[int]]:
    n = max(1, -(-duration_ms // VIDEO_PART_MS))
    size = -(-duration_ms // n)
    return [[k * size, min(duration_ms, (k + 1) * size)] for k in range(n)]


class LlmMoment(BaseModel):
    start_id: int
    end_id: int
    score: int = Field(ge=0, le=100)
    title: str = Field(max_length=200)
    hook: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=600)


class LlmResult(BaseModel):
    moments: list[LlmMoment]


class JudgeClip(BaseModel):
    label: str
    score: int = Field(ge=0, le=100)
    hook: int = Field(default=5, ge=0, le=10)
    standalone: int = Field(default=5, ge=0, le=10)
    payoff: int = Field(default=5, ge=0, le=10)
    emotion: int = Field(default=5, ge=0, le=10)
    visual: int = Field(default=5, ge=0, le=10)
    start_id: int
    end_id: int
    title: str = Field(default="", max_length=200)
    hook_text: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=600)


def parse_judge(path: Path) -> dict[str, JudgeClip]:
    """``llm.video@1`` answers for clips -> the judge's verdict per label. Answers that do not fit
    the schema are skipped one by one (the rest of the list still counts)."""
    out: dict[str, JudgeClip] = {}
    data = json.loads(path.read_text(encoding="utf-8"))
    for answer in data.get("answers", []):
        try:
            raw = str(answer.get("text", "")).strip()
            if raw.startswith("```"):
                raw = raw.strip("`").removeprefix("json").strip()
            clips = json.loads(raw).get("clips", [])
        except (ValueError, AttributeError):
            continue
        for c in clips if isinstance(clips, list) else []:
            if not isinstance(c, dict):
                continue
            for key in ("score", *JUDGE_KEYS):  # clamp instead of dropping a slightly off number
                if isinstance(c.get(key), int | float):
                    c[key] = max(0, min(100 if key == "score" else 10, int(c[key])))
            try:
                clip = JudgeClip.model_validate(c)
            except ValidationError:
                continue
            out[clip.label.strip().upper()] = clip
    return out


def snap(
    sents: list[sig.Sentence], i: int, j: int, min_ms: int, max_ms: int, lo: int = 0, hi: int | None = None
) -> tuple[int, int]:
    """A sentence range inside ``lo..hi``, as long as a reel may be (shorter first, then longer)."""
    hi = len(sents) - 1 if hi is None else hi
    i, j = sorted((max(lo, min(i, hi)), max(lo, min(j, hi))))
    while j > i and sents[j].end_ms - sents[i].start_ms > max_ms:
        j -= 1
    while j < hi and sents[j].end_ms - sents[i].start_ms < min_ms:
        j += 1
    return i, j


def parse_llm(text: str) -> LlmResult:
    """Validate the model's JSON (always, also for providers with native structured outputs)."""
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    data = json.loads(raw)
    for m in data.get("moments", []) if isinstance(data, dict) else []:
        if isinstance(m, dict) and isinstance(m.get("score"), int | float):
            m["score"] = max(0, min(100, int(m["score"])))
    return LlmResult.model_validate(data)


class RadarPlugin(Plugin):
    @capability("moments.video_prompt@1")
    def video_prompt(
        self,
        ctx: Context,
        prompt_template: str,
        duration_ms: int,
        min_s: int = 20,
        max_s: int = 60,
        count: int = 5,
        client: str = "",
        language: str = "pl",
    ) -> dict[str, Any]:
        """Prompt for ``llm.video@1``; ``{{segment}}`` is filled per part of the video by the provider."""
        prompt = sig.render_template(
            Path(prompt_template).read_text(encoding="utf-8"),
            {
                "count": str(max(3, int(count) * 2)),
                "min_s": str(min_s),
                "max_s": str(max_s),
                "client": client or "(nie podano)",
                "language": language,
                "duration": sig.clock(int(duration_ms)),
            },
        )
        path = ctx.output_path("video_prompt.json")
        path.write_text(json.dumps(prompt, ensure_ascii=False), encoding="utf-8")
        return {"prompt_path": str(path), "schema": VIDEO_SCHEMA, "parts": video_parts(int(duration_ms))}

    @capability("moments.regions@1")
    def regions(
        self,
        ctx: Context,
        audio_path: str,
        duration_ms: int | None = None,
        chat_path: str | None = None,
        heatmap: list[dict[str, Any]] | None = None,
        video_result_path: str | None = None,
        max_s: int = 60,
        count: int = 5,
    ) -> dict[str, Any]:
        """Before transcription: which parts of a long recording are worth transcribing at all."""
        ctx.progress(0.05, "Analiza głośności mowy")
        energy = sig.energy_db(ctx.tool("ffmpeg"), audio_path, ctx.check_cancelled)
        n = max(len(energy), (duration_ms or 0) // 1000, 1)
        total_ms = int(duration_ms or n * 1000)
        chat = json.loads(Path(chat_path).read_text(encoding="utf-8")) if chat_path else None
        picks = sig.video_picks(Path(video_result_path), total_ms) if video_result_path else []
        series = sig.build_series(n, energy, chat, heatmap or [], None, picks)
        k = max(6, min(24, int(count) * 2 + 2))  # the AI later picks `count` of these; 5 reels -> 12 parts
        ranges = sig.regions(series, total_ms, int(max_s) * 1000, k, picks, pad_ms=8000)
        seconds = (sum(b - a for a, b in ranges) if ranges else total_ms) // 1000
        ctx.progress(1.0, f"Do transkrypcji: {seconds // 60} min z {total_ms // 60000} min")
        return {"ranges": ranges, "seconds": seconds, "picks": len(picks)}

    @capability("moments.signals@1")
    def signals(
        self,
        ctx: Context,
        transcript_path: str,
        audio_path: str,
        prompt_template: str,
        chat_path: str | None = None,
        heatmap: list[dict[str, Any]] | None = None,
        duration_ms: int | None = None,
        min_s: int = 20,
        max_s: int = 60,
        count: int = 5,
        mode: str = "full",
        client: str = "",
        language: str = "pl",
        video_result_path: str | None = None,
        taste: str = "",
    ) -> dict[str, Any]:
        words = sig.load_words(Path(transcript_path))
        partial = bool(json.loads(Path(transcript_path).read_text(encoding="utf-8")).get("ranges"))
        if not words:
            raise PluginError("Transkrypt jest pusty – w nagraniu nie wykryto mowy", code="empty_transcript")
        sents = sig.split_sentences(words)
        ctx.progress(0.05, "Analiza głośności mowy")
        energy = sig.energy_db(ctx.tool("ffmpeg"), audio_path, ctx.check_cancelled)
        n = max(len(energy), (duration_ms or 0) // 1000, sents[-1].end_ms // 1000 + 1)
        chat = json.loads(Path(chat_path).read_text(encoding="utf-8")) if chat_path else None
        picks = sig.video_picks(Path(video_result_path), n * 1000) if video_result_path else []
        ctx.progress(0.8, "Szukanie kandydatów")
        series = sig.build_series(n, energy, chat, heatmap or [], sents, picks)
        min_ms, max_ms = int(min_s) * 1000, int(max_s) * 1000
        windows = sig.candidate_windows(sents, series, min_ms, max_ms)
        if not windows:
            raise PluginError("Nagranie jest za krótkie na rolkę o tej długości", code="too_short")
        top = sig.pick_top(windows, max(12, min(30, int(count) * 4)))
        transcript = sig.transcript_block(sents, top if mode == "shortlist" else None)
        template = Path(prompt_template).read_text(encoding="utf-8")
        prompt = sig.render_template(
            template,
            {
                "transcript": transcript,
                "signals": sig.signals_block(top) + sig.picks_block(picks),
                "count": str(int(count) * 2),
                "min_s": str(min_s),
                "max_s": str(max_s),
                "client": client or "(nie podano)",
                "taste": taste or "(brak historii)",
                "language": language,
                "mode_note": "Poniżej są tylko fragmenty wokół kandydatów." if mode == "shortlist" or partial else "",
            },
        )
        prompt_path = ctx.output_path("prompt.json")
        prompt_path.write_text(json.dumps(prompt, ensure_ascii=False), encoding="utf-8")
        data_path = ctx.output_path("signals.json")
        data_path.write_text(
            json.dumps(
                {
                    "sentences": [s.__dict__ for s in sents],
                    "series": series.to_json(),
                    "candidates": [w.as_dict() for w in top],
                    "min_ms": min_ms,
                    "max_ms": max_ms,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        chars = len(prompt["system"]) + len(prompt["user"])
        return {
            "prompt_path": str(prompt_path),
            "signals_path": str(data_path),
            "schema": LLM_SCHEMA,
            "est_input_tokens": int(chars / 3.2) + 50,  # Polish text tokenizes denser than English
            "est_output_tokens": 600 + 160 * int(count) * 2,
            "sentences": len(sents),
            "candidates": len(top),
            "has_chat": bool(chat),
            "has_heatmap": bool(heatmap),
            "partial": partial,
            "video_picks": len(picks),
        }

    @capability("moments.shortlist@1")
    def shortlist(
        self,
        ctx: Context,
        signals_path: str,
        prompt_template: str,
        result_path: str | None = None,
        video_url: str = "",
        count: int = 5,
        client: str = "",
        language: str = "pl",
        taste: str = "",
    ) -> dict[str, Any]:
        """The second stage's short list: the text ranking's picks and the best signal candidates,
        without overlaps, each with a few sentences of context. ``clips`` is empty for anything but a
        YouTube link (the judge watches by link only)."""
        data = json.loads(Path(signals_path).read_text(encoding="utf-8"))
        sents = [sig.Sentence(**x) for x in data["sentences"]]
        series = sig.Series.from_json(data["series"])
        min_ms, max_ms = int(data["min_ms"]), int(data["max_ms"])
        last = len(sents) - 1
        pool: list[dict[str, Any]] = []
        if result_path:
            try:
                result = parse_llm(Path(result_path).read_text(encoding="utf-8"))
            except (ValueError, ValidationError):
                result = LlmResult(moments=[])
            for m in sorted(result.moments, key=lambda m: -m.score):
                i, j = snap(sents, m.start_id, m.end_id, min_ms, max_ms)
                pool.append({"i": i, "j": j, "ai_score": m.score, "title": m.title.strip()[:80],
                             "hook": m.hook.strip()[:80], "reason": m.reason.strip(), "source": "ai"})  # fmt: skip
        for c in sorted(data["candidates"], key=lambda c: -c["score"]):
            pool.append({"i": c["i"], "j": c["j"], "ai_score": None, "title": "", "hook": "", "reason": "",
                         "source": "signals"})  # fmt: skip
        n = max(SHORTLIST_MIN, min(SHORTLIST_MAX, int(count) * 3))
        items: list[dict[str, Any]] = []
        for p in pool:
            span = (sents[p["i"]].start_ms, sents[p["j"]].end_ms)
            if any(sig.overlap(span, (sents[q["i"]].start_ms, sents[q["j"]].end_ms)) > 0.5 for q in items):
                continue
            items.append(p)
            if len(items) >= n:
                break
        clips = []
        for k, p in enumerate(items, start=1):
            a, b = max(0, p["i"] - CONTEXT_SENTENCES), min(last, p["j"] + CONTEXT_SENTENCES)
            while b > p["j"] and sents[b].end_ms - sents[a].start_ms > max_ms + CONTEXT_MAX_MS:
                b -= 1
            while a < p["i"] and sents[b].end_ms - sents[a].start_ms > max_ms + CONTEXT_MAX_MS:
                a += 1
            local, tags = sig.score_window(series, sents[p["i"]].start_ms, sents[p["j"]].end_ms)
            p.update(label=f"K{k}", lo=a, hi=b, local=round(local, 3), tags=tags,
                     clip_start=max(0, sents[a].start_ms - 500), clip_end=sents[b].end_ms + 500)  # fmt: skip
            text = "\n".join(f"s{x.id} [{sig.clock(x.start_ms)}] {x.text}" for x in sents[a : b + 1])
            clips.append({"label": p["label"], "start_ms": p["clip_start"], "end_ms": p["clip_end"], "text": text})
        prompt = sig.render_template(
            Path(prompt_template).read_text(encoding="utf-8"),
            {
                "min_s": str(min_ms // 1000),
                "max_s": str(max_ms // 1000),
                "client": client or "(nie podano)",
                "taste": taste or "(brak historii)",
                "language": language,
                "duration": sig.clock(sents[-1].end_ms),
            },
        )
        prompt_path = ctx.output_path("judge_prompt.json")
        prompt_path.write_text(json.dumps(prompt, ensure_ascii=False), encoding="utf-8")
        out = ctx.output_path("shortlist.json")
        out.write_text(json.dumps({"items": items}, ensure_ascii=False), encoding="utf-8")
        youtube = "youtu" in (video_url or "")
        return {
            "shortlist_path": str(out),
            "prompt_path": str(prompt_path),
            "schema": JUDGE_SCHEMA,
            "clips": clips if youtube else [],
            "count": len(items),
            "seconds": sum(c["end_ms"] - c["start_ms"] for c in clips) // 1000,
        }

    @capability("moments.finalize@1")
    def finalize(
        self,
        ctx: Context,
        signals_path: str,
        count: int = 5,
        result_path: str | None = None,
        shortlist_path: str | None = None,
        judge_path: str | None = None,
    ) -> dict[str, Any]:
        data = json.loads(Path(signals_path).read_text(encoding="utf-8"))
        sents = [sig.Sentence(**s) for s in data["sentences"]]
        series = sig.Series.from_json(data["series"])
        min_ms, max_ms = int(data["min_ms"]), int(data["max_ms"])
        last = len(sents) - 1
        picked: list[dict[str, Any]] = []
        used_ai = False
        verdicts = parse_judge(Path(judge_path)) if judge_path else {}
        if verdicts and shortlist_path:
            # Second stage: Gemini watched the short list. Its verdict leads; unjudged items keep theirs.
            used_ai = True
            for p in json.loads(Path(shortlist_path).read_text(encoding="utf-8"))["items"]:
                v = verdicts.get(p["label"])
                i, j = p["i"], p["j"]
                if v is not None:
                    i, j = snap(sents, v.start_id, v.end_id, min_ms, max_ms, p["lo"], p["hi"])
                local, tags = sig.score_window(series, sents[i].start_ms, sents[j].end_ms)
                judge = {k: getattr(v, k) for k in ("score", *JUDGE_KEYS)} if v is not None else None
                if v is not None:
                    text_score = v.score if p["ai_score"] is None else p["ai_score"]
                    score = round(W_JUDGE * v.score + W_TEXT * text_score + W_LOCAL * local * 100)
                    tags = [*tags, "obejrzane przez Gemini"]
                elif p["ai_score"] is not None:
                    score = round(0.75 * p["ai_score"] + 0.25 * local * 100)
                else:
                    score = round(local * 100)
                text = sents[i].text
                picked.append({"i": i, "j": j, "ai_score": v.score if v is not None else p["ai_score"],
                               "local": local, "tags": tags, "judge": judge, "score": score,
                               "title": ((v.title if v is not None else "") or p["title"]
                                         or ((text[:57] + "…") if len(text) > 60 else text)).strip()[:80],
                               "hook": ((v.hook_text if v is not None else "") or p["hook"]).strip()[:80],
                               "reason": ((v.reason if v is not None else "") or p["reason"]).strip()})  # fmt: skip
        elif result_path:
            try:
                result = parse_llm(Path(result_path).read_text(encoding="utf-8"))
            except (ValueError, ValidationError) as exc:
                raise PluginError(f"Odpowiedź AI nie pasuje do schematu: {exc}"[:500], code="bad_llm_output") from exc
            used_ai = True
            for m in result.moments:
                i, j = snap(sents, m.start_id, m.end_id, min_ms, max_ms, 0, last)
                local, tags = sig.score_window(series, sents[i].start_ms, sents[j].end_ms)
                picked.append({"i": i, "j": j, "ai_score": m.score, "local": local, "tags": tags,
                               "title": m.title.strip()[:80], "hook": m.hook.strip()[:80],
                               "reason": m.reason.strip()})  # fmt: skip
        else:
            for c in data["candidates"]:
                text = sents[c["i"]].text
                picked.append({"i": c["i"], "j": c["j"], "ai_score": None, "local": c["score"], "tags": c["tags"],
                               "title": (text[:57] + "…") if len(text) > 60 else text, "hook": "",
                               "reason": ""})  # fmt: skip  # tags already say why
        for p in picked:
            local = round(p["local"] * 100)
            if "score" not in p:  # judged ones have it already
                p["score"] = local if p["ai_score"] is None else round(0.75 * p["ai_score"] + 0.25 * local)
            p["start_ms"] = max(0, sents[p["i"]].start_ms - 200)
            p["end_ms"] = sents[p["j"]].end_ms + 300
        final: list[dict[str, Any]] = []
        for p in sorted(picked, key=lambda p: -p["score"]):
            if all(sig.overlap((p["start_ms"], p["end_ms"]), (q["start_ms"], q["end_ms"])) <= 0.5 for q in final):
                final.append(p)
        moments = [
            {
                "id": f"m{p['start_ms']}",
                "start_ms": p["start_ms"],
                "end_ms": p["end_ms"],
                "score": p["score"],
                "ai_score": p["ai_score"],
                "local_score": round(p["local"] * 100),
                "title": p["title"],
                "hook": p["hook"],
                "reason": p["reason"],
                "tags": p["tags"],
                "judge": p.get("judge"),
                "text": " ".join(s.text for s in sents[p["i"] : p["j"] + 1])[:2000],
            }
            for p in final[: max(int(count) * 3, 10)]
        ]
        out = ctx.output_path("moments.json")
        out.write_text(json.dumps(moments, ensure_ascii=False), encoding="utf-8")
        return {"moments": moments, "moments_path": str(out), "used_ai": used_ai,
                "judged": sum(1 for m in moments if m["judge"])}  # fmt: skip
