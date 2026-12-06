"""Shared helpers for ``llm.structured@1`` providers (prompt file in, JSON file out).

Contract: inputs ``prompt_path`` (JSON ``{"system": str, "user": str}``) and ``schema`` (JSON Schema);
output ``{"result_path", "provider", "model", "usage": {"input_tokens", "output_tokens"}}``.
The caller always validates the result against its own Pydantic model.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from studioflow_sdk.plugin import Context, PluginError


def load_prompt(prompt_path: str) -> tuple[str, str]:
    data = json.loads(Path(prompt_path).read_text(encoding="utf-8"))
    system, user = str(data.get("system", "")), str(data.get("user", ""))
    if not user.strip():
        raise PluginError("Pusty prompt", code="empty_prompt")
    return system, user


def secret(name: str, provider_label: str) -> str:
    """A secret declared in plugin.toml, passed by the host as ``SF_SECRET_<NAME>``."""
    value = os.environ.get(f"SF_SECRET_{name.upper()}", "").strip()
    if not value:
        raise PluginError(f"Brak klucza API {provider_label}. Dodaj go w Ustawienia → AI.", code="missing_api_key")
    return value


def extract_json(text: str) -> Any:
    """Parse model text as JSON (tolerates ```json fences and text around one top-level object)."""
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`").removeprefix("json").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        a, b = raw.find("{"), raw.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(raw[a : b + 1])
            except json.JSONDecodeError:
                pass
    raise PluginError("Model nie zwrócił poprawnego JSON-a", code="bad_llm_output")


def save_result(
    ctx: Context, text: str, *, provider: str, model: str, input_tokens: int, output_tokens: int, **extra: Any
) -> dict[str, Any]:
    data = extract_json(text)
    path = ctx.output_path("result.json")
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return {
        "result_path": str(path),
        "provider": provider,
        "model": model,
        "usage": {"input_tokens": int(input_tokens), "output_tokens": int(output_tokens)},
        **extra,
    }
