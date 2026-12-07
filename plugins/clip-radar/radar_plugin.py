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

    @capability("moments.finalize@1")
    def finalize(
        self, ctx: Context, signals_path: str, count: int = 5, result_path: str | None = None
    ) -> dict[str, Any]:
        data = json.loads(Path(signals_path).read_text(encoding="utf-8"))
        sents = [sig.Sentence(**s) for s in data["sentences"]]
        series = sig.Series.from_json(data["series"])
        min_ms, max_ms = int(data["min_ms"]), int(data["max_ms"])
        last = len(sents) - 1
        picked: list[dict[str, Any]] = []
        used_ai = False
        if result_path:
            try:
                result = parse_llm(Path(result_path).read_text(encoding="utf-8"))
            except (ValueError, ValidationError) as exc:
                raise PluginError(f"Odpowiedź AI nie pasuje do schematu: {exc}"[:500], code="bad_llm_output") from exc
            used_ai = True
            for m in result.moments:
                i, j = sorted((max(0, min(m.start_id, last)), max(0, min(m.end_id, last))))
                while j > i and sents[j].end_ms - sents[i].start_ms > max_ms:
                    j -= 1
                while j < last and sents[j].end_ms - sents[i].start_ms < min_ms:
                    j += 1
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
                "text": " ".join(s.text for s in sents[p["i"] : p["j"] + 1])[:2000],
            }
            for p in final[: max(int(count) * 3, 10)]
        ]
        out = ctx.output_path("moments.json")
        out.write_text(json.dumps(moments, ensure_ascii=False), encoding="utf-8")
        return {"moments": moments, "moments_path": str(out), "used_ai": used_ai}
