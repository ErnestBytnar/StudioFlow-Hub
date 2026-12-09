"""Clip Radar runs: scan a long recording (free, local) -> AI ranking (cost shown first) -> moments.

Accepting a moment creates an ordinary reel. In autopilot mode the best moments become reels on
their own and go through graphics proposals and render without anyone clicking.
"""

from __future__ import annotations

import logging
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select

from studioflow_core.db.models import Format, Job, Radar
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.jobs.engine import JobEngine
from studioflow_core.schemas import (
    AiCost,
    RadarCreate,
    RadarMoment,
    RadarOptions,
    RadarOut,
    ReelCreate,
    ReelSourceIn,
    ReelSpec,
)
from studioflow_core.services.ai import AiService, BudgetError
from studioflow_core.services.reels import ConflictError, NotFoundError, ReelService
from studioflow_core.services.settings import SettingsService
from studioflow_core.services.system import ensure_space

log = logging.getLogger(__name__)
PROMPT = "radar-moments@1.md"
VIDEO_PROMPT = "radar-video@1.md"
JUDGE_PROMPT = "radar-judge@1.md"
# A busy free AI (Gemini 503, a minute limit): the radar shows what it has and tries again by itself,
# without holding a job worker while it waits. Minutes before each next try.
RETRY_MIN = (3, 5, 10, 15, 30, 30, 60, 60)
RETRY_CODES = {"overloaded", "rate_limit"}
DAILY_RESET = (9, 10)  # the free daily quota resets at midnight Pacific time, 9:00 in Poland
TICK_S = 20
TASTE_EXAMPLES = 6  # accepted and as many rejected moments of the same client, newest first


def is_youtube(url: str) -> bool:
    return "youtube." in url or "youtu.be" in url


def next_retry(code: str, attempt: int, now: datetime) -> datetime | None:
    """When to try the AI again after ``attempt`` tries (None: give up)."""
    if attempt >= len(RETRY_MIN):
        return None
    if code == "daily_limit":
        local = now.astimezone()
        at = local.replace(hour=DAILY_RESET[0], minute=DAILY_RESET[1], second=0, microsecond=0)
        return at if at > local else at + timedelta(days=1)
    if code in RETRY_CODES:
        return now + timedelta(minutes=RETRY_MIN[attempt])
    return None


def clock(ms: int) -> str:
    """Milliseconds -> ``h:mm:ss.mmm`` (the reel source time format, exact)."""
    s, rest = divmod(max(0, int(ms)), 1000)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}.{rest:03d}"


def radar_to_out(r: Radar) -> RadarOut:
    return RadarOut(
        id=r.id,
        title=r.title,
        status=r.status,  # type: ignore[arg-type]
        source=r.source,
        format_id=r.format_id,
        client=r.client,
        options=RadarOptions.model_validate(r.options or {}),
        scan=r.scan or {},
        estimate=AiCost.model_validate(r.estimate) if r.estimate else None,
        moments=[RadarMoment.model_validate(m) for m in r.moments or []],
        used_ai=r.used_ai,
        error=r.error,
        created_at=r.created_at.isoformat() if r.created_at else None,
    )


class RadarService:
    def __init__(
        self,
        db: Database,
        engine: JobEngine,
        bus: EventBus,
        settings: SettingsService,
        ai: AiService,
        reels: ReelService,
        data_dir: Path,
        prompts_dir: Path,
    ) -> None:
        self.db, self.engine, self.bus, self.settings, self.ai, self.reels = db, engine, bus, settings, ai, reels
        self.data_dir, self.prompts_dir = data_dir, prompts_dir
        engine.when_done("radar-scan", self._scanned)
        engine.when_done("radar-rank", self._ranked)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # -- the AI retry clock ------------------------------------------------------------------
    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="radar-retry", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(TICK_S):
            try:
                self.retry_due()
            except Exception:
                log.exception("radar retry tick failed")

    def retry_due(self, now: datetime | None = None) -> list[str]:
        """Radars whose AI try is due go to ranking again (state in the database: survives restarts)."""
        now = now or datetime.now(UTC)
        due = []
        for r in self.list():
            at = (r.scan.get("ai_retry") or {}).get("at")
            if at and r.status not in ("scanning", "ranking") and datetime.fromisoformat(at) <= now:
                due.append(r.id)
        for radar_id in due:
            try:
                if not self.estimate(self.get(radar_id)).free:
                    raise ConflictError("płatne AI nie jest ponawiane samo")
                self.rank(radar_id, confirm_cost=True, retry=True)
            except (BudgetError, ConflictError, NotFoundError) as exc:
                log.info("radar %s: no AI retry (%s)", radar_id, exc)
                self.cancel_retry(radar_id)
        return due

    def cancel_retry(self, radar_id: str) -> RadarOut:
        r = self.get(radar_id)
        scan = {k: v for k, v in r.scan.items() if k != "ai_retry"}
        out = self._update(radar_id, scan=scan)
        assert out is not None
        return out

    def taste(self, client: str, exclude: str = "") -> str:
        """Moments the editor accepted or rejected before for this client: examples for the prompts."""
        if not client:
            return ""
        chosen: list[str] = []
        dropped: list[str] = []
        with self.db.session() as s:
            radars = s.scalars(select(Radar).where(Radar.client == client).order_by(Radar.created_at.desc()).limit(30))
            for r in radars:
                if r.id == exclude:
                    continue
                for m in r.moments or []:
                    line = f"- „{m.get('title', '')}”: {str(m.get('text', ''))[:220]}"
                    if (m.get("status") == "accepted" or m.get("reel_id")) and len(chosen) < TASTE_EXAMPLES:
                        chosen.append(line)
                    elif m.get("status") == "rejected" and len(dropped) < TASTE_EXAMPLES:
                        dropped.append(line)
        if not chosen and not dropped:
            return ""
        parts = []
        if chosen:
            parts.append("WYBRANE:\n" + "\n".join(chosen))
        if dropped:
            parts.append("ODRZUCONE:\n" + "\n".join(dropped))
        return "\n".join(parts)

    # -- queries ---------------------------------------------------------------------------
    def list(self) -> list[RadarOut]:
        with self.db.session() as s:
            return [radar_to_out(r) for r in s.scalars(select(Radar).order_by(Radar.created_at.desc()).limit(100))]

    def get(self, radar_id: str) -> RadarOut:
        with self.db.session() as s:
            r = s.get(Radar, radar_id)
            if r is None:
                raise NotFoundError(radar_id)
            return radar_to_out(r)

    def _publish(self, r: Radar) -> RadarOut:
        out = radar_to_out(r)
        self.bus.publish("radar.updated", out.model_dump(mode="json"))
        return out

    def _update(self, radar_id: str, **fields: Any) -> RadarOut | None:
        with self.db.session() as s:
            r = s.get(Radar, radar_id)
            if r is None:
                return None
            for k, v in fields.items():
                setattr(r, k, v)
            s.flush()
            return self._publish(r)

    # -- commands --------------------------------------------------------------------------
    def create(self, req: RadarCreate) -> RadarOut:
        src = req.source
        if src.kind == "url" and not (src.url or "").strip():
            raise ValueError("Podaj link do nagrania")
        if src.kind == "file" and not (src.path or "").strip():
            raise ValueError("Podaj ścieżkę do pliku")
        if src.kind == "files":
            raise ValueError("Radar działa na jednym nagraniu. Kilka plików połącz w rolce (Nowa rolka → plik).")
        if req.options.max_s <= req.options.min_s:
            raise ValueError("Maksymalna długość rolki musi być większa od minimalnej")
        ensure_space(self.data_dir)
        client, spec = "", ReelSpec()
        if req.format_id:
            with self.db.session() as s:
                fmt = s.get(Format, req.format_id)
                if fmt is None:
                    raise NotFoundError(req.format_id)
                client, spec = fmt.client, ReelSpec.model_validate(fmt.spec)
        title = (req.title or "").strip() or (Path(src.path or "").stem if src.kind == "file" else "Nowy radar")
        radar_id = str(uuid.uuid4())
        with self.db.session() as s:
            r = Radar(
                id=radar_id,
                title=title,
                status="scanning",
                source={
                    **src.model_dump(include={"kind", "url", "path"}),
                    "language": spec.language,
                    "glossary": spec.glossary,
                },
                format_id=req.format_id,
                client=client,
                options=req.options.model_dump(),
                scan={},
                moments=[],
            )
            s.add(r)
            s.flush()
            self._publish(r)
        self._submit_scan(radar_id)
        return self.get(radar_id)

    def _submit_scan(self, radar_id: str) -> None:
        r = self.get(radar_id)
        provider, _ = self.ai.provider()
        url = str(r.source.get("url") or "")
        watch = r.options.watch and r.source.get("kind") == "url" and ("youtube." in url or "youtu.be" in url)
        job = self.engine.submit(
            "radar-scan",
            title=f"Radar: {r.title}",
            owner=f"radar:{r.id}",
            params={
                "radar_id": r.id,
                "source": {k: r.source.get(k) for k in ("kind", "url", "path")},
                "language": r.source.get("language") or "pl",
                "glossary": r.source.get("glossary") or "",
                "prefer_asr": r.options.prefer_asr,
                "asr": self.settings.asr(),
                "prompt_template": str(self.prompts_dir / PROMPT),
                "min_s": r.options.min_s,
                "max_s": r.options.max_s,
                "count": r.options.count,
                # a small local model cannot read a whole stream: it only gets the candidates
                "mode": "shortlist" if provider == "ollama" else "full",
                "client": r.client,
                "watch": watch,
                "video_template": str(self.prompts_dir / VIDEO_PROMPT),
                "video_settings": {"model": self.settings.get().gemini_model},
                "taste": self.taste(r.client, exclude=r.id),
            },
        )
        self._update(radar_id, status="scanning", error=None, scan={"job": job["id"]})

    def retry(self, radar_id: str) -> RadarOut:
        r = self.get(radar_id)
        if r.status in ("scanning", "ranking"):
            raise ConflictError("Radar właśnie pracuje")
        if r.scan.get("signals_path") and Path(r.scan["signals_path"]).is_file():
            return self.rank(radar_id, confirm_cost=True)
        self._submit_scan(radar_id)
        return self.get(radar_id)

    def estimate(self, r: RadarOut) -> AiCost:
        provider, model = self.ai.provider()
        if provider == "none":
            return self.ai.cost("none", "", 0, 0, estimate=True)
        return self.ai.cost(provider, model, int(r.scan.get("est_input_tokens", 0)),
                            int(r.scan.get("est_output_tokens", 0)), estimate=True)  # fmt: skip

    def rank(self, radar_id: str, *, confirm_cost: bool = False, again: bool = False, retry: bool = False) -> RadarOut:
        """``retry``: started by the retry clock (keeps counting tries); a manual run starts afresh."""
        r = self.get(radar_id)
        if r.status in ("scanning", "ranking"):
            raise ConflictError("Radar właśnie pracuje")
        if not r.scan.get("signals_path"):
            raise ConflictError("Najpierw musi się skończyć analiza nagrania")
        est = self.estimate(r)
        if not est.free and not confirm_cost:
            raise ConflictError("Płatny krok AI: potwierdź koszt")
        self.ai.check_budget(est)
        url = str(r.scan.get("url") or r.source.get("url") or "")
        use_ai = est.provider != "none"
        job = self.engine.submit(
            "radar-rank",
            title=f"Radar – wybór momentów: {r.title}",
            owner=f"radar:{r.id}",
            params={
                "radar_id": r.id,
                "use_ai": use_ai,
                "prompt_path": r.scan["prompt_path"],
                "schema": r.scan["schema"],
                "signals_path": r.scan["signals_path"],
                "count": r.options.count,
                "llm_settings": self.ai.llm_settings(),
                "nonce": datetime.now(UTC).isoformat() if again else None,
                # second stage: Gemini (free) watches the short list of a YouTube video
                "judge": use_ai and r.options.judge and is_youtube(url),
                "url": url,
                "judge_template": str(self.prompts_dir / JUDGE_PROMPT),
                "video_settings": {"model": self.settings.get().gemini_model},
                "client": r.client,
                "language": r.source.get("language") or "pl",
                "taste": self.taste(r.client, exclude=r.id),
            },
        )
        scan = {**r.scan, "rank_job": job["id"]}
        if retry and scan.get("ai_retry"):
            scan["ai_retry"] = {**scan["ai_retry"], "at": None}  # this try is running
        else:
            scan.pop("ai_retry", None)
        out = self._update(radar_id, status="ranking", error=None, estimate=est.model_dump(), scan=scan)
        assert out is not None
        return out

    def set_moment(self, radar_id: str, moment_id: str, status: str) -> RadarOut:
        r = self.get(radar_id)
        moment = next((m for m in r.moments if m.id == moment_id), None)
        if moment is None:
            raise NotFoundError(moment_id)
        if status == "accepted" and moment.reel_id:
            return r
        reel_id = moment.reel_id
        if status == "accepted":
            reel_id = self._make_reel(r, moment, autopilot=False)
        moments = [
            {**m.model_dump(), "status": status, "reel_id": reel_id} if m.id == moment_id else m.model_dump()
            for m in r.moments
        ]
        out = self._update(radar_id, moments=moments)
        assert out is not None
        return out

    def delete(self, radar_id: str) -> None:
        with self.db.session() as s:
            r = s.get(Radar, radar_id)
            if r is None:
                raise NotFoundError(radar_id)
            s.delete(r)
        self.bus.publish("radar.deleted", {"id": radar_id})

    def _make_reel(self, r: RadarOut, m: RadarMoment, *, autopilot: bool) -> str:
        src = ReelSourceIn(kind=r.source["kind"], url=r.source.get("url"), path=r.source.get("path"),
                           start=clock(m.start_ms), end=clock(m.end_ms))  # fmt: skip
        ap = None
        if autopilot:
            ap = {"radar_id": r.id, "moment_id": m.id, "deliver": r.options.deliver,
                  "graphics": r.options.graphics, "hook": m.hook}  # fmt: skip
        reel = self.reels.create(
            ReelCreate(title=m.title, format_id=r.format_id, source=src, hook=m.hook or None), autopilot=ap
        )
        return reel.id

    # -- job completion (worker threads) ------------------------------------------------------
    def _scanned(self, job: Job) -> None:
        radar_id = job.params["radar_id"]
        if job.status != "done" or not job.result:
            self._update(radar_id, status="failed", error=(job.error or {}).get("message", "Błąd analizy"))
            return
        st = job.result["steps"]
        scan, sig = st["scan"], st["signals"]
        transcribed = "transcribe" in st and st["transcribe"] is not None
        data = {
            "job": job.id,
            "title": scan.get("title"),
            "url": scan.get("url"),
            "duration_ms": scan.get("duration_ms"),
            "was_live": scan.get("was_live", False),
            "chat_messages": scan.get("chat_messages", 0),
            "has_heatmap": bool(scan.get("heatmap")),
            "chapters": scan.get("chapters") or [],
            "transcript_source": "whisper" if transcribed else scan.get("transcript_source"),
            "mode": job.params.get("mode"),
            # transcription of the candidate parts only (seconds), Gemini watching the video
            "transcribed_s": (st.get("regions") or {}).get("seconds") if transcribed else None,
            "partial": bool(sig.get("partial")),
            "watched": bool(job.params.get("watch")),
            "video_picks": int(sig.get("video_picks") or 0),
            "watch_error": (st.get("watch") or {}).get("error"),
            **{k: sig[k] for k in ("prompt_path", "signals_path", "schema", "est_input_tokens",
                                   "est_output_tokens", "sentences", "candidates")},
        }  # fmt: skip
        with self.db.session() as s:
            r = s.get(Radar, radar_id)
            if r is None:
                return
            r.scan = data
            r.status = "scanned"
            if r.title == "Nowy radar" and scan.get("title"):
                r.title = str(scan["title"])[:300]
            s.flush()
            out = self._publish(r)
        est = self.estimate(out)
        self._update(radar_id, estimate=est.model_dump())
        st_ = self.settings.get()
        auto = est.free or (out.options.autopilot and est.cost_pln is not None
                            and est.cost_pln <= st_.ai_autorun_max_pln)  # fmt: skip
        if auto:
            try:
                self.rank(radar_id, confirm_cost=True)
            except (BudgetError, ConflictError) as exc:
                self._update(radar_id, error=str(exc))

    def _ranked(self, job: Job) -> None:
        radar_id = job.params["radar_id"]
        if job.status != "done" or not job.result:
            self._update(radar_id, status="failed", error=(job.error or {}).get("message", "Błąd oceny"))
            return
        try:
            self.ai.record_job(job, "radar")
        except Exception:
            log.exception("AI usage not recorded")
        fin = job.result["steps"]["finalize"]
        r = self.get(radar_id)
        previous = {m.id: m for m in r.moments}
        moments = []
        for m in fin["moments"]:
            old = previous.get(m["id"])
            moments.append({**m, "status": old.status if old else "new", "reel_id": old.reel_id if old else None})
        new_ids = {m["id"] for m in moments}
        # moments that already became reels never disappear from the list after re-ranking
        moments += [m.model_dump() for m in r.moments if m.reel_id and m.id not in new_ids]
        moments.sort(key=lambda m: -int(m["score"]))
        steps = job.result["steps"]
        failed = {k: steps[k] for k in ("llm", "judge") if isinstance(steps.get(k), dict) and steps[k].get("error")}
        note = None
        scan = {k: v for k, v in r.scan.items() if k != "ai_retry"}
        scan["judged"] = int(fin.get("judged") or 0)
        if failed:
            # the AI steps are optional: no key, a free limit, a busy Gemini -> what is left ranks
            first = next(iter(failed.values()))
            codes = [str(x.get("code") or "") for x in failed.values()]
            code = next((c for c in codes if c in RETRY_CODES), next((c for c in codes if c == "daily_limit"), ""))
            what = ("Momenty z oceny tekstu, bez oglądania." if "llm" not in failed
                    else "Momenty wybrane tylko z sygnałów.")  # fmt: skip
            note = f"AI niedostępne ({first['error']}). {what}"
            attempt = int((r.scan.get("ai_retry") or {}).get("attempt") or 0)
            at = next_retry(code, attempt, datetime.now(UTC)) if self.estimate(r).free else None
            if at is not None:
                scan["ai_retry"] = {"at": at.isoformat(), "attempt": attempt + 1, "of": len(RETRY_MIN), "code": code}
                note += f" Spróbuję sam o {at.astimezone().strftime('%H:%M')} (próba {attempt + 1} z {len(RETRY_MIN)})."
            elif code:
                note += " Ponawianie się skończyło: kliknij „Oceń ponownie”, gdy Gemini będzie wolny."
            else:
                note += " Popraw i kliknij „Oceń ponownie”."
        out = self._update(radar_id, status="done", moments=moments, used_ai=bool(fin.get("used_ai")), error=note,
                           scan=scan)  # fmt: skip
        if out is not None and out.options.autopilot and not failed:  # no reels from a degraded ranking
            self._autopilot(out)

    def _autopilot(self, r: RadarOut) -> None:
        made = sum(1 for m in r.moments if m.reel_id)
        for m in sorted(r.moments, key=lambda m: -m.score):
            if made >= r.options.count:
                break
            if m.status != "new" or m.score < r.options.min_score:
                continue
            try:
                reel_id = self._make_reel(r, m, autopilot=True)
            except Exception as exc:
                log.exception("autopilot reel failed")
                self._update(r.id, error=f"Autopilot: {exc}")
                continue
            made += 1
            r = self.get(r.id)
            moments = [
                {**x.model_dump(), "status": "accepted", "reel_id": reel_id} if x.id == m.id else x.model_dump()
                for x in r.moments
            ]
            self._update(r.id, moments=moments)
