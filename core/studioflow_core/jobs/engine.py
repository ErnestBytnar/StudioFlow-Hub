"""Job Engine: persistent jobs with progress, cancellation, logs and resource lanes.

Runs on worker threads, so the asyncio loop is never blocked. Recipe steps call
capabilities through the Router + PluginHost and are cached as artifacts.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from studioflow_core.artifacts import artifact_dir, cache_key, result_files_exist
from studioflow_core.db.models import Artifact, Job
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.plugins.host import CancelToken, PluginCallError, PluginHost
from studioflow_core.plugins.router import NoProviderError, Router
from studioflow_core.recipes import Recipe, resolve_refs

log = logging.getLogger(__name__)

ACTIVE = ("queued", "running")


class JobFailed(Exception):
    def __init__(self, message: str, *, code: str = "failed", details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details


@dataclass
class JobContext:
    """Handed to builtin (non-recipe) jobs."""

    job_id: str
    cancel: CancelToken
    progress: Callable[[float, str], None]
    log: Callable[[str], None]


@dataclass
class _Running:
    cancel: CancelToken = field(default_factory=CancelToken.new)


Completion = Callable[[Job], None]
Builtin = Callable[[JobContext, dict[str, Any]], dict[str, Any]]


def job_to_dict(job: Job) -> dict[str, Any]:
    return {
        "id": job.id,
        "recipe": job.recipe,
        "title": job.title,
        "status": job.status,
        "progress": job.progress,
        "message": job.message,
        "params": job.params,
        "steps": job.steps,
        "result": job.result,
        "error": job.error,
        "owner": job.owner,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }


class JobEngine:
    def __init__(
        self,
        *,
        db: Database,
        bus: EventBus,
        router: Router,
        host: PluginHost,
        recipes: dict[str, Recipe],
        artifacts_root: Path,
        logs_dir: Path,
        workers: int = 2,
    ) -> None:
        self.db = db
        self.bus = bus
        self.router = router
        self.host = host
        self.recipes = recipes
        self.artifacts_root = artifacts_root
        self.logs_dir = logs_dir
        self.builtins: dict[str, Builtin] = {}
        self.on_complete: dict[str, list[Completion]] = {}
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._running: dict[str, _Running] = {}
        self._lanes = {"gpu": threading.Semaphore(1), "resolve": threading.Semaphore(1)}
        self._threads = [
            threading.Thread(target=self._worker, name=f"job-worker-{i}", daemon=True) for i in range(workers)
        ]
        self._lock = threading.Lock()

    # -- lifecycle -------------------------------------------------------------------
    def start(self) -> None:
        with self.db.session() as s:
            for job in s.scalars(select(Job).where(Job.status.in_(ACTIVE))):
                job.status = "failed"
                job.error = {"code": "interrupted", "message": "Przerwane (zamknięto StudioFlow)"}
                job.finished_at = datetime.now(UTC)
        for t in self._threads:
            t.start()

    def stop(self) -> None:
        for r in list(self._running.values()):
            r.cancel.cancel()
        for _ in self._threads:
            self._queue.put(None)

    # -- API ---------------------------------------------------------------------------
    def register_builtin(self, name: str, fn: Builtin) -> None:
        self.builtins[name] = fn

    def when_done(self, recipe: str, fn: Completion) -> None:
        self.on_complete.setdefault(recipe, []).append(fn)

    def submit(self, recipe: str, *, title: str, params: dict[str, Any], owner: str | None = None) -> dict[str, Any]:
        if recipe not in self.recipes and recipe not in self.builtins:
            raise KeyError(f"unknown recipe {recipe}")
        steps = []
        if recipe in self.recipes:
            steps = [
                {"id": s.id, "title": s.title, "status": "pending", "progress": 0.0} for s in self.recipes[recipe].steps
            ]
        job_id = str(uuid.uuid4())
        with self.db.session() as s:
            job = Job(
                id=job_id,
                recipe=recipe,
                title=title,
                status="queued",
                progress=0.0,
                message="W kolejce",
                params=params,
                steps=steps,
                owner=owner,
            )
            s.add(job)
            s.flush()
            data = job_to_dict(job)
        self.bus.publish("job.updated", data)
        self._queue.put(job_id)
        return data

    def cancel(self, job_id: str) -> bool:
        running = self._running.get(job_id)
        if running:
            running.cancel.cancel()
            return True
        with self.db.session() as s:
            job = s.get(Job, job_id)
            if job and job.status == "queued":
                job.status = "cancelled"
                job.message = "Anulowano"
                job.finished_at = datetime.now(UTC)
                s.flush()
                self.bus.publish("job.updated", job_to_dict(job))
                return True
        return False

    def log_path(self, job_id: str) -> Path:
        return self.logs_dir / f"{job_id}.log"

    # -- internals -------------------------------------------------------------------
    def _update(self, job_id: str, **fields: Any) -> dict[str, Any]:
        with self._lock, self.db.session() as s:
            job = s.get(Job, job_id)
            assert job is not None
            for k, v in fields.items():
                setattr(job, k, v)
            s.flush()
            data = job_to_dict(job)
        self.bus.publish("job.updated", data)
        return data

    def _worker(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            with self.db.session() as s:
                job = s.get(Job, job_id)
                if job is None or job.status != "queued":
                    continue
                recipe, params, steps = job.recipe, dict(job.params), list(job.steps)
            running = _Running()
            self._running[job_id] = running
            log_file = self.log_path(job_id).open("a", encoding="utf-8")

            def write_log(line: str, _f=log_file) -> None:
                _f.write(f"{datetime.now().strftime('%H:%M:%S')} {line}\n")
                _f.flush()

            self._update(job_id, status="running", started_at=datetime.now(UTC), message="Start")
            try:
                if recipe in self.builtins:
                    ctx = JobContext(job_id, running.cancel, self._progress_fn(job_id, 0.0, 1.0, None), write_log)
                    result = self.builtins[recipe](ctx, params)
                else:
                    result = self._run_recipe(job_id, self.recipes[recipe], params, steps, running.cancel, write_log)
                data = self._update(
                    job_id, status="done", progress=1.0, message="Gotowe", result=result, finished_at=datetime.now(UTC)
                )
            except (JobFailed, PluginCallError, NoProviderError) as exc:
                code = getattr(exc, "code", "failed")
                message = getattr(exc, "message", str(exc))
                details = getattr(exc, "details", None) or getattr(exc, "data", None)
                status = "cancelled" if code == "cancelled" or running.cancel.cancelled else "failed"
                write_log(f"BŁĄD [{code}]: {message}\n{details or ''}")
                data = self._update(
                    job_id,
                    status=status,
                    message=message if status == "failed" else "Anulowano",
                    error={
                        "code": code,
                        "message": message,
                        "details": details if isinstance(details, (str, dict, list)) else None,
                    },
                    finished_at=datetime.now(UTC),
                )
            except Exception as exc:
                log.exception("job %s crashed", job_id)
                write_log(f"BŁĄD WEWNĘTRZNY: {exc!r}")
                data = self._update(
                    job_id,
                    status="failed",
                    message=f"Błąd wewnętrzny: {exc}",
                    error={"code": "internal", "message": str(exc)},
                    finished_at=datetime.now(UTC),
                )
            finally:
                self._running.pop(job_id, None)
                log_file.close()
            for fn in self.on_complete.get(recipe, []):
                try:
                    with self.db.session() as s:
                        job_obj = s.get(Job, job_id)
                        assert job_obj is not None
                        fn(job_obj)
                except Exception:
                    log.exception("completion hook for %s failed", recipe)
            del data

    def _progress_fn(
        self, job_id: str, base: float, span: float, step_index: int | None, steps: list[dict[str, Any]] | None = None
    ) -> Callable[[float, str], None]:
        last = [0.0]

        def progress(fraction: float, message: str) -> None:
            now = time.monotonic()
            if now - last[0] < 0.3 and fraction < 1.0:
                return
            last[0] = now
            fields: dict[str, Any] = {"progress": round(base + span * fraction, 4)}
            if message:
                fields["message"] = message
            if steps is not None and step_index is not None:
                steps[step_index]["progress"] = round(fraction, 4)
                fields["steps"] = [dict(x) for x in steps]
            self._update(job_id, **fields)

        return progress

    def _run_recipe(
        self,
        job_id: str,
        recipe: Recipe,
        params: dict[str, Any],
        steps: list[dict[str, Any]],
        cancel: CancelToken,
        write_log: Callable[[str], None],
    ) -> dict[str, Any]:
        scope: dict[str, Any] = {"params": params, "steps": {}}
        total_weight = sum(s.weight for s in recipe.steps) or 1.0
        done_weight = 0.0
        for i, step in enumerate(recipe.steps):
            if cancel.cancelled:
                raise JobFailed("Anulowano", code="cancelled")
            base, span = done_weight / total_weight, step.weight / total_weight
            done_weight += step.weight
            if step.when and not resolve_refs(step.when, scope):
                steps[i]["status"] = "skipped"
                self._update(job_id, steps=[dict(x) for x in steps], progress=round(base + span, 4))
                continue
            steps[i]["status"] = "running"
            self._update(job_id, steps=[dict(x) for x in steps], message=step.title, progress=round(base, 4))
            inputs = resolve_refs(step.inputs, scope)
            settings = resolve_refs(step.settings, scope)
            plugin, provided = self.router.resolve(step.capability)
            write_log(f"== {step.title}: {step.capability} -> {plugin.id} {plugin.version}")
            key = cache_key(
                capability=step.capability,
                plugin_id=plugin.id,
                plugin_version=plugin.version,
                inputs=inputs,
                settings=settings,
            )
            result = self._cached(key) if provided.cache else None
            if result is not None:
                write_log("   (z cache)")
                steps[i]["cached"] = True
            else:
                lane = self._lanes.get(provided.exclusive or "")
                if lane:
                    self._update(job_id, message=f"{step.title}: czekam na wolny zasób ({provided.exclusive})")
                    while not lane.acquire(timeout=0.5):
                        if cancel.cancelled:
                            raise JobFailed("Anulowano", code="cancelled")
                try:
                    result = self.host.invoke(
                        plugin,
                        step.capability,
                        inputs=inputs,
                        settings=settings,
                        work_dir=artifact_dir(self.artifacts_root, key),
                        on_progress=self._progress_fn(job_id, base, span, i, steps),
                        on_log=write_log,
                        cancel=cancel,
                    )
                except PluginCallError as exc:
                    if not step.optional or exc.code == "cancelled" or cancel.cancelled:
                        raise
                    write_log(f"   krok pominięty ({exc.code}): {exc.message}")
                    steps[i]["status"] = "skipped"
                    steps[i]["error"] = exc.message
                    scope["steps"][step.id] = {"error": exc.message, "code": exc.code}
                    self._update(job_id, steps=[dict(x) for x in steps], progress=round(base + span, 4))
                    continue
                finally:
                    if lane:
                        lane.release()
                if provided.cache:
                    self._store(key, step.capability, plugin.id, plugin.version, result)
            steps[i]["status"] = "done"
            steps[i]["progress"] = 1.0
            scope["steps"][step.id] = result
            self._update(job_id, steps=[dict(x) for x in steps], progress=round(base + span, 4))
        return {"steps": scope["steps"]}

    def _cached(self, key: str) -> dict[str, Any] | None:
        with self.db.session() as s:
            art = s.get(Artifact, key)
            if art and artifact_dir(self.artifacts_root, key).is_dir() and result_files_exist(art.result):
                art.last_used_at = datetime.now(UTC)
                return dict(art.result)
        return None

    def active_count(self) -> int:
        """Jobs being executed right now (cache cleanup protects their files)."""
        return len(self._running)

    def _store(self, key: str, capability: str, plugin_id: str, version: str, result: dict[str, Any]) -> None:
        with self.db.session() as s:
            existing = s.get(Artifact, key)
            if existing:
                existing.result = result
            else:
                s.add(
                    Artifact(key=key, capability=capability, plugin_id=plugin_id, plugin_version=version, result=result)
                )
