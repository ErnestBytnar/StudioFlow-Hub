"""Local LLM through Ollama (free, offline) as an ``llm.structured@1`` provider.

Ollama constrains decoding with the JSON schema (``format``). While DaVinci Resolve runs, the model
is kept off the GPU (``num_gpu: 0``) so Resolve keeps its VRAM.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from typing import Any

from studioflow_sdk import Context, Plugin, PluginError, capability
from studioflow_sdk.llm import load_prompt, save_result

DEFAULT_MODEL = "SpeakLeash/bielik-11b-v3.1-instruct:Q4_K_M"
DEFAULT_HOST = "http://127.0.0.1:11434"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def resolve_running() -> bool:
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Resolve.exe", "/NH"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW,
            check=False,
        ).stdout  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return False
    return "resolve.exe" in out.lower()


def build_request(model: str, system: str, user: str, schema: dict[str, Any], num_ctx: int, cpu_only: bool) -> dict:
    options: dict[str, Any] = {"num_ctx": num_ctx, "temperature": 0.2}
    if cpu_only:
        options["num_gpu"] = 0
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": user}]
    return {"model": model, "messages": messages, "format": schema, "stream": True, "options": options}


class OllamaPlugin(Plugin):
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
        host = str(ctx.settings.get("host") or DEFAULT_HOST).rstrip("/")
        cpu_only = resolve_running()
        if cpu_only:
            ctx.log("Resolve jest uruchomiony: model lokalny liczy na procesorze (wolniej), karta zostaje dla Resolve")
        num_ctx = int(ctx.settings.get("num_ctx") or 16384)
        body = build_request(model, system, user, schema, num_ctx, cpu_only)
        req = urllib.request.Request(  # noqa: S310 - local Ollama URL from settings
            f"{host}/api/chat", data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json"},
        )  # fmt: skip
        ctx.progress(0.02, f"Lokalny model ({model}) wczytuje nagranie")
        parts: list[str] = []
        final: dict[str, Any] = {}
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:  # noqa: S310 - local Ollama URL from settings
                for raw in r:
                    line = raw.decode("utf-8").strip()
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        raise PluginError(f"Ollama: {chunk['error']}", code="api_error")
                    parts.append(str((chunk.get("message") or {}).get("content", "")))
                    ctx.progress(min(0.95, 0.1 + sum(map(len, parts)) / 8000), "Lokalny model pisze odpowiedź")
                    ctx.check_cancelled()
                    if chunk.get("done"):
                        final = chunk
                        break
        except urllib.error.HTTPError as exc:
            msg = exc.read().decode("utf-8", "replace")[:300]
            if exc.code == 404:
                raise PluginError(
                    f"Model „{model}” nie jest pobrany. W wierszu poleceń: ollama pull {model}", code="model_missing"
                ) from exc
            raise PluginError(f"Ollama: błąd {exc.code}: {msg}", code="api_error") from exc
        except urllib.error.URLError as exc:
            raise PluginError(
                "Ollama nie odpowiada. Zainstaluj ją z ollama.com i upewnij się, że działa (ikona w zasobniku).",
                code="not_running",
            ) from exc
        return save_result(
            ctx,
            "".join(parts),
            provider="ollama",
            model=model,
            input_tokens=int(final.get("prompt_eval_count", 0)),
            output_tokens=int(final.get("eval_count", 0)),
            device="cpu" if cpu_only else "auto",
        )
