"""Claude (Anthropic) as an ``llm.structured@1`` provider: native structured outputs, streaming."""

from __future__ import annotations

from typing import Any

import anthropic
import truststore
from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.llm import load_prompt, save_result, secret

truststore.inject_into_ssl()  # Windows certificate store (Python's own bundle can be outdated)

DEFAULT_MODEL = "claude-opus-5-5"


def _error(exc: anthropic.APIError) -> PluginError:
    if isinstance(exc, anthropic.AuthenticationError):
        return PluginError("Nieprawidłowy klucz API Anthropic (Ustawienia → AI)", code="auth")
    if isinstance(exc, anthropic.PermissionDeniedError):
        return PluginError("Klucz API Anthropic nie ma dostępu do tego modelu", code="permission")
    if isinstance(exc, anthropic.RateLimitError):
        return PluginError("Anthropic: przekroczony limit zapytań. Spróbuj za kilka minut.", code="rate_limit")
    if isinstance(exc, anthropic.PaymentRequiredError | anthropic.EnforcedSpendLimitReachedError):
        return PluginError("Anthropic: brak środków lub osiągnięty limit wydatków na koncie", code="billing")
    if isinstance(exc, anthropic.APIConnectionError):
        return PluginError("Brak połączenia z Anthropic (internet?)", code="network")
    return PluginError(f"Anthropic: {exc}"[:400], code="api_error")


class ClaudePlugin(Plugin):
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
        client = anthropic.Anthropic(api_key=secret("anthropic_api_key", "Anthropic"), timeout=900, max_retries=3)
        ctx.progress(0.05, f"AI ({model}) analizuje")
        chars = 0
        try:
            # Streaming: long inputs (a whole stream transcript) would otherwise risk request timeouts.
            with client.messages.stream(
                model=model,
                max_tokens=int(max_output_tokens),
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"format": {"type": "json_schema", "schema": schema}},
            ) as stream:
                for piece in stream.text_stream:
                    chars += len(piece)
                    ctx.progress(min(0.95, 0.1 + chars / 12000), f"AI ({model}) pisze odpowiedź")
                    ctx.check_cancelled()
                final = stream.get_final_message()
        except anthropic.APIError as exc:
            raise _error(exc) from exc
        if final.stop_reason == "refusal":
            raise PluginError("Model odmówił odpowiedzi na ten materiał", code="refusal")
        if final.stop_reason == "max_tokens":
            raise PluginError("Odpowiedź AI została ucięta (limit długości)", code="truncated")
        text = "".join(b.text for b in final.content if b.type == "text")
        u = final.usage
        return save_result(
            ctx,
            text,
            provider="claude",
            model=model,
            input_tokens=u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0),
            output_tokens=u.output_tokens,
            stop_reason=final.stop_reason,
        )
