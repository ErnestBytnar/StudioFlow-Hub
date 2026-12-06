"""Gemini (Google AI Studio) as an ``llm.structured@1`` provider, via the Interactions REST API.

The free tier costs nothing but has daily request limits, and Google may use free-tier content
to improve its products (shown to the user next to the provider choice).
"""

from __future__ import annotations

import json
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
    if exc.code == 404:
        return PluginError(f"Gemini: nie ma modelu o tej nazwie ({body})", code="model")
    return PluginError(f"Gemini: błąd {exc.code}: {body}", code="api_error")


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
        ctx.progress(0.1, f"AI ({model}) analizuje")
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
        usage = resp.get("usage") or {}
        return save_result(
            ctx,
            output_text(resp),
            provider="gemini",
            model=str(resp.get("model") or model),
            input_tokens=int(usage.get("total_input_tokens", 0)),
            output_tokens=int(usage.get("total_output_tokens", 0)),
        )
