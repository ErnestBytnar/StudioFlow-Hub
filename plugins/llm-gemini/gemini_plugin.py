"""Gemini (Google AI Studio) as an ``llm.structured@1`` provider, via the Interactions REST API.

The free tier costs nothing but has daily request limits, and Google may use free-tier content
to improve its products (shown to the user next to the provider choice).
"""

from __future__ import annotations

import json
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
SWITCH = {"overloaded", "rate_limit", "model"}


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
        return PluginError(
            "Gemini: wyczerpany darmowy limit zapytań (na minutę lub na dzień). Spróbuj później.", code="rate_limit"
        )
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
            if errors.get(model) is not None and errors[model].code != "overloaded":
                continue  # out of quota or unknown: no point in a second round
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
        if round_no == 0 and any(e.code == "overloaded" for e in errors.values()):
            if ctx:
                ctx.log(f"Wszystkie modele Gemini zajęte – ponawiam za {FINAL_WAIT_S} s", level="warning")
            _sleep(FINAL_WAIT_S, ctx)
            continue
        break
    codes = {e.code for e in errors.values()}
    if codes == {"rate_limit"}:
        raise PluginError(
            "Gemini: wyczerpany darmowy limit na wszystkich darmowych modelach. Spróbuj jutro albo przełącz dostawcę.",
            code="rate_limit",
        )
    if "overloaded" in codes:
        raise PluginError(
            f"Gemini: wszystkie darmowe modele przeciążone ({', '.join(chain)}). Spróbuj za kilka minut.",
            code="overloaded",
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
    ) -> dict[str, Any]:
        """Gemini watches a public YouTube video (no download). One request per part of the video;
        ``{{segment}}`` in the prompt says which part. Result: ``{"parts": [{start_ms, end_ms, text}]}``."""
        if "youtu" not in video_url:
            raise PluginError("Gemini ogląda tylko publiczne filmy z YouTube (link)", code="unsupported")
        system, user = load_prompt(prompt_path)
        model = str(ctx.settings.get("model") or DEFAULT_MODEL)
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
            tokens_in += int(usage.get("total_input_tokens", 0))
            tokens_out += int(usage.get("total_output_tokens", 0))
            out.append({"start_ms": part[0] if part else 0, "end_ms": part[1] if part else None,
                        "text": output_text(resp)})  # fmt: skip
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
