"""AI providers: which plugin answers ``llm.structured@1``, cost estimates, monthly budget, usage log."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from studioflow_core.db.models import AiUsage, Job
from studioflow_core.db.session import Database
from studioflow_core.jobs.engine import JobEngine
from studioflow_core.keystore import KNOWN, KeyStore
from studioflow_core.plugins.router import Router
from studioflow_core.schemas import AiCost, AiStatus, SecretStatus
from studioflow_core.services.settings import SettingsService

log = logging.getLogger(__name__)

CAPABILITY = "llm.structured@1"
PLUGINS = {"claude": "sf.llm.claude", "gemini": "sf.llm.gemini", "ollama": "sf.llm.ollama"}
# USD per million tokens (input, output), Claude API list prices. Unknown model -> unknown cost.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-fable-5-2": (8.0, 40.0),
}
THINKING_ALLOWANCE = 4000  # Claude Opus 5.5 always thinks; thinking is billed as output


class BudgetError(Exception):
    pass


class AiService:
    def __init__(
        self, db: Database, engine: JobEngine, router: Router, settings: SettingsService, keys: KeyStore, scratch: Path
    ) -> None:
        self.db, self.engine, self.router, self.settings, self.keys = db, engine, router, settings, keys
        self.scratch = scratch
        engine.when_done("ai-test", self._tested)
        self.sync_router()

    # -- provider ----------------------------------------------------------------------------
    def sync_router(self) -> None:
        provider = self.settings.get().ai_provider
        if provider in PLUGINS:
            self.router.preferences[CAPABILITY] = PLUGINS[provider]

    def provider(self) -> tuple[str, str]:
        st = self.settings.get()
        model = {"claude": st.claude_model, "gemini": st.gemini_model, "ollama": st.ollama_model}.get(
            st.ai_provider, ""
        )
        return st.ai_provider, model

    def llm_settings(self) -> dict[str, Any]:
        st = self.settings.get()
        provider, model = self.provider()
        out: dict[str, Any] = {"model": model}
        if provider == "ollama":
            out["host"] = st.ollama_host
        return out

    # -- money -------------------------------------------------------------------------------
    def cost(self, provider: str, model: str, input_tokens: int, output_tokens: int, *, estimate: bool) -> AiCost:
        usd_pln = self.settings.get().usd_pln
        if provider in ("gemini", "ollama", "none"):
            return AiCost(provider=provider, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
                          cost_usd=0.0, cost_pln=0.0, free=True)  # fmt: skip
        price = PRICES.get(model)
        if estimate and provider == "claude":
            output_tokens += THINKING_ALLOWANCE
        if price is None:
            return AiCost(provider=provider, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
                          cost_usd=None, cost_pln=None, free=False)  # fmt: skip
        usd = (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000
        return AiCost(provider=provider, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
                      cost_usd=round(usd, 4), cost_pln=round(usd * usd_pln, 2), free=False)  # fmt: skip

    def month_spent_usd(self) -> float:
        start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        with self.db.session() as s:
            total = s.scalar(select(func.coalesce(func.sum(AiUsage.cost_usd), 0.0)).where(AiUsage.at >= start))
            return float(total or 0.0)

    def check_budget(self, cost: AiCost) -> None:
        if cost.free:
            return
        st = self.settings.get()
        spent = self.month_spent_usd() * st.usd_pln
        if cost.cost_pln is None:
            raise BudgetError(f"Nie znam ceny modelu {cost.model}. Wybierz inny model w Ustawienia → AI.")
        if spent + cost.cost_pln > st.ai_budget_pln:
            raise BudgetError(
                f"Przekroczyłbyś miesięczny budżet AI ({spent:.2f} + {cost.cost_pln:.2f} > {st.ai_budget_pln:.0f} zł). "
                "Zwiększ budżet w ustawieniach albo wybierz darmowego dostawcę."
            )

    def record(self, task: str, result: dict[str, Any], job_id: str | None) -> AiCost:
        usage = result.get("usage") or {}
        cost = self.cost(
            str(result.get("provider", "")),
            str(result.get("model", "")),
            int(usage.get("input_tokens", 0)),
            int(usage.get("output_tokens", 0)),
            estimate=False,
        )
        with self.db.session() as s:
            s.add(AiUsage(task=task, provider=cost.provider, model=cost.model, input_tokens=cost.input_tokens,
                          output_tokens=cost.output_tokens, cost_usd=cost.cost_usd or 0.0, job_id=job_id))  # fmt: skip
        return cost

    def _tested(self, job: Job) -> None:
        self.record_job(job, "test")

    def record_job(self, job: Job, task: str) -> AiCost | None:
        """Log the ``llm`` step of a finished job (a cache hit cost nothing and is not logged)."""
        if job.status != "done" or not job.result:
            return None
        llm = job.result["steps"].get("llm")
        cached = any(st.get("id") == "llm" and st.get("cached") for st in job.steps or [])
        if not llm or cached or "error" in llm:  # optional step that failed: nothing was billed
            return None
        return self.record(task, llm, job.id)

    def status(self) -> AiStatus:
        st = self.settings.get()
        provider, model = self.provider()
        return AiStatus(
            provider=provider,
            model=model,
            month_spent_pln=round(self.month_spent_usd() * st.usd_pln, 2),
            budget_pln=st.ai_budget_pln,
            secrets=[
                SecretStatus(name=n, label=label, is_set=v)
                for n, label in KNOWN.items()
                for v in [self.keys.status()[n]]
            ],
        )

    # -- connection test ------------------------------------------------------------------------
    def test(self) -> dict[str, Any]:
        provider, _model = self.provider()
        if provider == "none":
            raise ValueError("Wybierz dostawcę AI")
        self.scratch.mkdir(parents=True, exist_ok=True)
        prompt = self.scratch / "ai-test-prompt.json"
        prompt.write_text(
            json.dumps({"system": "Odpowiadasz tylko JSON-em.", "user": 'Zwróć {"ok": true, "jezyk": "pl"}.'}),
            encoding="utf-8",
        )
        schema = {"type": "object", "additionalProperties": False, "required": ["ok", "jezyk"],
                  "properties": {"ok": {"type": "boolean"}, "jezyk": {"type": "string"}}}  # fmt: skip
        return self.engine.submit(
            "ai-test",
            title=f"Test połączenia AI ({provider})",
            params={"prompt_path": str(prompt), "schema": schema, "llm_settings": self.llm_settings(),
                    "nonce": datetime.now(UTC).isoformat()},
        )  # fmt: skip
