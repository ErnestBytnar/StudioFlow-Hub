"""Gemini (Google AI Studio) as an ``llm.structured@1`` provider, via the Interactions REST API.

The free tier costs nothing but has daily request limits, and Google may use free-tier content
to improve its products (shown to the user next to the provider choice).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

import truststore
from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.llm import load_prompt, save_result, secret

truststore.inject_into_ssl()

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
DEFAULT_MODEL = "gemini-4-hydrogen"
# Other free-tier models, tried in order when the chosen one is busy (503), out of its free
# quota (429: each model has its own daily limit) or gone (404). Each runs on its own capacity,
# so the next one usually answers at once instead of after a minute of retries.
FALLBACK_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")
RETRY_DELAYS_S = (4,)  # one quick retry on the same model: short 503 bursts pass in seconds
FINAL_WAIT_S = 30  # every model busy: one more round after this
SWITCH = {"overloaded", "rate_limit", "daily_limit", "model"}
# Clip Radar's judge: short clips of one video, a few per request (fewer requests on the free tier).
CLIPS_PER_REQUEST = 4


def output_text(resp: dict[str, Any]) -> str:
    """Text of the last ``model_output`` step (``steps[].content[].text``)."""
    for step in reversed(resp.get("steps") or []):
        if step.get("type") == "model_output":
            return "".join(str(c.get("text", "")) for c in step.get("content") or [] if c.get("type") == "text")
    raise PluginError("Gemini nie zwrócił odpowiedzi", code="empty_output")


def _http_error(exc: urllib.error.HTTPError) -> PluginError:
    body = exc.read().decode("utf-8", "replace")[:300]
    if exc.code in (401, 403):
        return PluginError("Nieprawidłowy klucz API Gemini (Ustawienia → AI)", code="auth")
    if exc.code == 429:
        # The quota id says which limit: "...PerDay..." is the daily free quota of the model.
        if re.search(r"per ?day|daily", body, re.I):
            return PluginError("Gemini: wyczerpany dzienny darmowy limit tego modelu.", code="daily_limit")
        return PluginError("Gemini: za dużo zapytań na minutę na darmowym planie.", code="rate_limit")
    if exc.code in (500, 502, 503, 504):
        msg = f"Gemini jest chwilowo przeciążony (błąd {exc.code}). Spróbuj za kilka minut."
        return PluginError(msg, code="overloaded")
    if exc.code == 404:
        return PluginError(f"Gemini: nie ma modelu o tej nazwie ({body})", code="model")
    return PluginError(f"Gemini: błąd {exc.code}: {body}", code="api_error")


def model_chain(model: str) -> list[str]:
    """The chosen model first, then the other free ones (no duplicates)."""
    return [model, *(m for m in FALLBACK_MODELS if m != model)]


def _post(body: dict[str, Any], ctx: Context | None = None) -> dict[str, Any]:
    """POST to the chosen model; while it is busy, out of quota or unknown, go down the chain
    of free models. When all are busy, wait once and try the chain again."""
    chain = model_chain(str(body.get("model") or DEFAULT_MODEL))
    errors: dict[str, PluginError] = {}
    for round_no in range(2):
        for model in chain:
            if errors.get(model) is not None and errors[model].code not in ("overloaded", "rate_limit"):
                continue  # out of its daily quota or unknown: no point in a second round
            for delay in (*RETRY_DELAYS_S, None):
                try:
                    resp = _post_once({**body, "model": model})
                    if model != chain[0] and ctx:
                        ctx.log(f"Odpowiedział zapasowy model {model}", level="warning")
                    return resp
                except PluginError as exc:
                    if exc.code not in SWITCH:
                        raise
                    errors[model] = exc
                    if exc.code != "overloaded" or delay is None:
                        if ctx:
                            ctx.log(f"Gemini {model}: {exc.message}", level="warning")
                        break
                    _sleep(delay, ctx)
        if round_no == 0 and any(e.code in ("overloaded", "rate_limit") for e in errors.values()):
            if ctx:
                ctx.log(f"Wszystkie modele Gemini zajęte – ponawiam za {FINAL_WAIT_S} s", level="warning")
            _sleep(FINAL_WAIT_S, ctx)
            continue
        break
    codes = {e.code for e in errors.values()}
    if "daily_limit" in codes and codes <= {"daily_limit", "model"}:
        raise PluginError(
            "Gemini: wyczerpany dzienny darmowy limit na wszystkich darmowych modelach. "
            "Limit odnawia się ok. 9:00 czasu polskiego.",
            code="daily_limit",
        )
    if "overloaded" in codes:
        raise PluginError(
            f"Gemini: wszystkie darmowe modele przeciążone ({', '.join(chain)}). Spróbuj za kilka minut.",
            code="overloaded",
        )
    if "rate_limit" in codes:
        raise PluginError(
            "Gemini: wyczerpany minutowy darmowy limit zapytań na wszystkich modelach. Spróbuj za minutę.",
            code="rate_limit",
        )
    raise next(iter(errors.values()))


def _sleep(seconds: float, ctx: Context | None) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ctx:
            ctx.check_cancelled()
        time.sleep(min(0.5, max(0.0, end - time.monotonic())))


def _post_once(body: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        URL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": secret("gemini_api_key", "Gemini"),
            "Api-Revision": API_REVISION,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=900) as r:  # noqa: S310 - fixed https URL
            resp = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise _http_error(exc) from exc
    except urllib.error.URLError as exc:
        raise PluginError("Brak połączenia z Google (internet?)", code="network") from exc
    status = resp.get("status")
    if status not in (None, "completed"):
        raise PluginError(f"Gemini: odpowiedź niekompletna ({status})", code="incomplete")
    return resp


def clock(ms: int) -> str:
    s = int(ms) // 1000
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def video_block(url: str, part: list[int] | None, fps: float | None) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "video", "uri": url}
    processing: dict[str, Any] = {}
    if part is not None:
        processing.update(
            type="static", start_offset=f"{int(part[0]) // 1000}s", end_offset=f"{-(-int(part[1]) // 1000)}s"
        )
    if fps:
        processing.update(type="static", fps=fps)
    if processing:
        block["processing"] = processing
    return block


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def clip_input(header: str, group: list[dict[str, Any]], url: str, fps: float | None) -> list[dict[str, Any]]:
    """The request's content: the task, then each clip's label, time and transcript before its video."""
    blocks: list[dict[str, Any]] = [{"type": "text", "text": header}]
    for c in group:
        a, b = int(c["start_ms"]), int(c["end_ms"])
        text = f"### {c['label']} (od {clock(a)} do {clock(b)})\n{c.get('text', '')}".strip()
        blocks += [{"type": "text", "text": text}, video_block(url, [a, b], fps)]
    return blocks


class GeminiPlugin(Plugin):
    @capability("llm.structured@1")
    def structured(
        self,
        ctx: Context,
        prompt_path: str,
        schema: dict[str, Any],
        max_output_tokens: int = 32000,
        task: str = "",
        nonce: str | None = None,  # only changes the cache key ("count again")
    ) -> dict[str, Any]:
        system, user = load_prompt(prompt_path)
        model = str(ctx.settings.get("model") or DEFAULT_MODEL)
        body = {
            "model": model,
            "input": f"{system}\n\n{user}" if system else user,
            "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
        }
        ctx.progress(0.1, f"AI ({model}) analizuje")
        resp = _post(body, ctx)
        usage = resp.get("usage") or {}
        return save_result(
            ctx,
            output_text(resp),
            provider="gemini",
            model=str(resp.get("model") or model),
            input_tokens=int(usage.get("total_input_tokens", 0)),
            output_tokens=int(usage.get("total_output_tokens", 0)),
        )

    @capability("llm.video@1")
    def video(
        self,
        ctx: Context,
        video_url: str,
        prompt_path: str,
        schema: dict[str, Any],
        parts: list[list[int]] | None = None,
        fps: float = 0.5,
        nonce: str | None = None,  # only changes the cache key
        clips: list[dict[str, Any]] | None = None,
        per_request: int = CLIPS_PER_REQUEST,
    ) -> dict[str, Any]:
        """Gemini watches a public YouTube video (no download). One request per part of the video;
        ``{{segment}}`` in the prompt says which part. Result: ``{"parts": [{start_ms, end_ms, text}]}``.

        With ``clips`` (``[{label, start_ms, end_ms, text}]``) it watches only those short clips instead,
        ``per_request`` at a time: the prompt, then each clip's label and transcript before its video.
        Result: ``{"answers": [{labels, text}]}``. Every answer is kept in the step's folder at once,
        so a run cut short by a busy Gemini goes on where it stopped."""
        if "youtu" not in video_url:
            raise PluginError("Gemini ogląda tylko publiczne filmy z YouTube (link)", code="unsupported")
        system, user = load_prompt(prompt_path)
        model = str(ctx.settings.get("model") or DEFAULT_MODEL)
        if clips:
            header = f"{system}\n\n{user}" if system else user
            return self._clips(ctx, video_url, header, schema, model, list(clips), max(1, int(per_request)), fps)
        todo: list[list[int] | None] = list(parts) if parts else [None]
        out: list[dict[str, Any]] = []
        tokens_in = tokens_out = 0
        k = 0
        use_fps: float | None = fps
        while k < len(todo):
            part = todo[k]
            segment = f"od {clock(part[0])} do {clock(part[1])}" if part else "cały film"
            prompt = (f"{system}\n\n{user}" if system else user).replace("{{segment}}", segment)
            ctx.progress(0.05 + 0.9 * k / len(todo), f"Gemini ogląda film ({segment})")
            memo = ctx.output_path(f"part-{_digest([part, segment])}.json")
            if memo.is_file():  # answered in an earlier run that stopped later on
                kept = json.loads(memo.read_text(encoding="utf-8"))
                tokens_in, tokens_out = tokens_in + kept["in"], tokens_out + kept["out"]
                out.append(kept["part"])
                k += 1
                continue
            body = {
                "model": model,
                "input": [{"type": "text", "text": prompt}, video_block(video_url, part, use_fps)],
                "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
            }
            try:
                resp = _post(body, ctx)
            except PluginError as exc:
                if exc.code != "api_error" or " 400" not in exc.message:
                    raise
                # older API revisions: no frame-rate option, then no clipping (one request for the whole video)
                if use_fps is not None:
                    ctx.log(f"Gemini odrzucił fps ({exc.message[:120]}) – bez fps", level="warning")
                    use_fps = None
                    continue
                if part is not None:
                    ctx.log(f"Gemini odrzucił przycinanie ({exc.message[:120]}) – cały film naraz", level="warning")
                    todo, out, k = [None], [], 0
                    continue
                raise
            usage = resp.get("usage") or {}
            used_in, used_out = int(usage.get("total_input_tokens", 0)), int(usage.get("total_output_tokens", 0))
            tokens_in, tokens_out = tokens_in + used_in, tokens_out + used_out
            answer = {"start_ms": part[0] if part else 0, "end_ms": part[1] if part else None,
                      "text": output_text(resp)}  # fmt: skip
            memo.write_text(json.dumps({"part": answer, "in": used_in, "out": used_out}, ensure_ascii=False), "utf-8")
            out.append(answer)
            k += 1
        ctx.progress(1.0, "Gotowe")
        return save_result(
            ctx,
            json.dumps({"parts": out}, ensure_ascii=False),
            provider="gemini",
            model=model,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
        )

    def _clips(
        self,
        ctx: Context,
        url: str,
        header: str,
        schema: dict[str, Any],
        model: str,
        clips: list[dict[str, Any]],
        per_request: int,
        fps: float | None,
    ) -> dict[str, Any]:
        groups = [clips[i : i + per_request] for i in range(0, len(clips), per_request)]
        answers: list[dict[str, Any]] = []
        tokens_in = tokens_out = 0
        use_fps = fps
        k = 0
        while k < len(groups):
            group = groups[k]
            labels = [str(c["label"]) for c in group]
            ctx.progress(0.05 + 0.9 * k / len(groups), f"Gemini ogląda fragmenty {', '.join(labels)}")
            memo = ctx.output_path(f"clips-{_digest([[c['label'], c['start_ms'], c['end_ms']] for c in group])}.json")
            if memo.is_file():  # answered in an earlier run that stopped later on
                kept = json.loads(memo.read_text(encoding="utf-8"))
            else:
                body = {
                    "model": model,
                    "input": clip_input(header, group, url, use_fps),
                    "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
                }
                try:
                    resp = _post(body, ctx)
                except PluginError as exc:
                    if exc.code != "api_error" or " 400" not in exc.message:
                        raise
                    if use_fps is not None:
                        ctx.log(f"Gemini odrzucił fps ({exc.message[:120]}) – bez fps", level="warning")
                        use_fps = None
                        continue
                    if len(group) > 1:  # older revisions: one video per request
                        ctx.log("Gemini nie przyjął kilku fragmentów naraz – po jednym", level="warning")
                        groups[k : k + 1] = [[c] for c in group]
                        continue
                    raise
                usage = resp.get("usage") or {}
                kept = {"labels": labels, "text": output_text(resp), "in": int(usage.get("total_input_tokens", 0)),
                        "out": int(usage.get("total_output_tokens", 0))}  # fmt: skip
                memo.write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
            tokens_in, tokens_out = tokens_in + int(kept["in"]), tokens_out + int(kept["out"])
            answers.append({"labels": kept["labels"], "text": kept["text"]})
            k += 1
        ctx.progress(1.0, "Gotowe")
        return save_result(
            ctx,
            json.dumps({"answers": answers}, ensure_ascii=False),
            provider="gemini",
            model=model,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
        )
