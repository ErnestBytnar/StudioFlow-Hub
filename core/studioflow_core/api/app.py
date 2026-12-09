"""FastAPI application. Sync route handlers run in the threadpool, so DB/file work
never blocks the event loop; long operations are submitted as jobs."""

from __future__ import annotations

import asyncio
import functools
import os
import secrets
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from studioflow_core import __version__
from studioflow_core.db.models import Job
from studioflow_core.hub import Hub
from studioflow_core.jobs.engine import job_to_dict
from studioflow_core.schemas import (
    AiCost,
    AiStatus,
    AppSettings,
    AssetImportIn,
    AssetJobOut,
    AssetOut,
    AssetPatch,
    AssistIn,
    ChangeIn,
    ChartIn,
    CleanupRequest,
    EffectOut,
    FormatIn,
    FormatOut,
    JobOut,
    MarketIn,
    PluginOut,
    RadarCreate,
    RadarOut,
    RadarRankIn,
    ReelCreate,
    ReelOut,
    ReelPatch,
    RenderRequest,
    RestoreCutRequest,
    RoughCutRequest,
    SecretIn,
    StockPickIn,
    StockSearchIn,
    StorageOut,
    SuggestIn,
    SystemOut,
)
from studioflow_core.services.ai import BudgetError
from studioflow_core.services.effects import effects_out
from studioflow_core.services.reels import ConflictError, NotFoundError
from studioflow_core.services.system import DiskFullError, disk_info


def create_app(hub: Hub) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        hub.bus.bind_loop(asyncio.get_running_loop())
        hub.start()
        yield
        hub.stop()

    app = FastAPI(title="StudioFlow Hub", version=__version__, lifespan=lifespan)

    def auth(request: Request, token: Annotated[str | None, Query()] = None) -> None:
        header = request.headers.get("authorization", "")
        supplied = header.removeprefix("Bearer ").strip() if header else (token or "")
        if not secrets.compare_digest(supplied, hub.config.token):
            raise HTTPException(401, "Brak lub nieprawidłowy token sesji")

    def errors(fn):  # type: ignore[no-untyped-def]
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):  # type: ignore[no-untyped-def]
            try:
                return fn(*args, **kwargs)
            except NotFoundError as exc:
                raise HTTPException(404, "Nie znaleziono") from exc
            except ConflictError as exc:
                raise HTTPException(409, str(exc)) from exc
            except BudgetError as exc:
                raise HTTPException(402, str(exc)) from exc
            except DiskFullError as exc:
                raise HTTPException(507, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc

        return wrapper

    secured = [Depends(auth)]

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/system", dependencies=secured, tags=["system"])
    def system() -> SystemOut:
        hub.resolve.touch()
        workspace = Path(hub.settings.get().workspace)
        disks = {d.path: d for d in (disk_info(hub.config.data_dir), disk_info(workspace))}
        return SystemOut(
            version=__version__,
            tools=hub.tools.paths(),
            tools_missing=[s.name for s in hub.tools.missing()],
            disks=list(disks.values()),
            plugins=[
                PluginOut(id=p.id, name=p.name, version=p.version, capabilities=[x.capability for x in p.provides])
                for p in hub.registry.plugins.values()
            ],
            plugin_errors=hub.registry.errors,
            resolve=hub.resolve.status,
        )

    @app.post("/api/resolve/refresh", dependencies=secured, tags=["system"])
    def resolve_refresh() -> dict[str, bool]:
        hub.resolve.touch()
        hub.resolve.refresh_now()
        return {"ok": True}

    @app.get("/api/settings", dependencies=secured, tags=["settings"])
    def get_settings() -> AppSettings:
        return hub.settings.get()

    @app.put("/api/settings", dependencies=secured, tags=["settings"])
    def put_settings(body: AppSettings) -> AppSettings:
        Path(body.workspace).mkdir(parents=True, exist_ok=True)
        saved = hub.settings.put(body)
        hub.ai.sync_router()
        return saved

    # -- AI providers and keys ------------------------------------------------------------
    @app.get("/api/ai", dependencies=secured, tags=["ai"])
    def ai_status() -> AiStatus:
        return hub.ai.status()

    @app.put("/api/ai/secrets/{name}", dependencies=secured, tags=["ai"])
    @errors
    def ai_secret_set(name: str, body: SecretIn) -> AiStatus:
        try:
            hub.keys.set(name, body.value)
        except KeyError as exc:
            raise NotFoundError(name) from exc
        return hub.ai.status()

    @app.delete("/api/ai/secrets/{name}", dependencies=secured, tags=["ai"])
    @errors
    def ai_secret_delete(name: str) -> AiStatus:
        try:
            hub.keys.delete(name)
        except KeyError as exc:
            raise NotFoundError(name) from exc
        return hub.ai.status()

    @app.post("/api/ai/test", dependencies=secured, tags=["ai"])
    @errors
    def ai_test() -> JobOut:
        return JobOut.model_validate(hub.ai.test())

    # -- Clip Radar --------------------------------------------------------------------------
    @app.get("/api/radars", dependencies=secured, tags=["radar"])
    def radars() -> list[RadarOut]:
        return hub.radar.list()

    @app.post("/api/radars", dependencies=secured, tags=["radar"], status_code=201)
    @errors
    def radar_create(body: RadarCreate) -> RadarOut:
        return hub.radar.create(body)

    @app.get("/api/radars/{radar_id}", dependencies=secured, tags=["radar"])
    @errors
    def radar_get(radar_id: str) -> RadarOut:
        return hub.radar.get(radar_id)

    @app.post("/api/radars/{radar_id}/rank", dependencies=secured, tags=["radar"])
    @errors
    def radar_rank(radar_id: str, body: RadarRankIn) -> RadarOut:
        return hub.radar.rank(radar_id, confirm_cost=body.confirm_cost, again=body.again)

    @app.post("/api/radars/{radar_id}/retry", dependencies=secured, tags=["radar"])
    @errors
    def radar_retry(radar_id: str) -> RadarOut:
        return hub.radar.retry(radar_id)

    @app.delete("/api/radars/{radar_id}/ai-retry", dependencies=secured, tags=["radar"])
    @errors
    def radar_cancel_retry(radar_id: str) -> RadarOut:
        """Stop trying the busy AI again by itself (the moments found so far stay)."""
        return hub.radar.cancel_retry(radar_id)

    @app.post("/api/radars/{radar_id}/moments/{moment_id}/{action}", dependencies=secured, tags=["radar"])
    @errors
    def radar_moment(radar_id: str, moment_id: str, action: Literal["accept", "reject", "restore"]) -> RadarOut:
        status = {"accept": "accepted", "reject": "rejected", "restore": "new"}[action]
        return hub.radar.set_moment(radar_id, moment_id, status)

    @app.delete("/api/radars/{radar_id}", dependencies=secured, tags=["radar"], status_code=204)
    @errors
    def radar_delete(radar_id: str) -> None:
        hub.radar.delete(radar_id)

    # -- jobs ------------------------------------------------------------------------
    @app.get("/api/jobs", dependencies=secured, tags=["jobs"])
    def list_jobs(limit: int = 50) -> list[JobOut]:
        with hub.db.session() as s:
            rows = s.scalars(select(Job).order_by(Job.created_at.desc()).limit(min(limit, 500)))
            return [JobOut.model_validate(job_to_dict(j)) for j in rows]

    @app.get("/api/jobs/{job_id}", dependencies=secured, tags=["jobs"])
    def get_job(job_id: str) -> JobOut:
        with hub.db.session() as s:
            job = s.get(Job, job_id)
            if job is None:
                raise HTTPException(404, "Nie znaleziono")
            return JobOut.model_validate(job_to_dict(job))

    @app.post("/api/jobs/{job_id}/cancel", dependencies=secured, tags=["jobs"])
    def cancel_job(job_id: str) -> dict[str, bool]:
        return {"cancelled": hub.engine.cancel(job_id)}

    @app.get("/api/jobs/{job_id}/log", dependencies=secured, tags=["jobs"], response_class=PlainTextResponse)
    def job_log(job_id: str) -> str:
        p = hub.engine.log_path(job_id)
        if not p.exists():
            return ""
        text = p.read_text(encoding="utf-8", errors="replace")
        return text[-200_000:]

    # -- formats -----------------------------------------------------------------------
    @app.get("/api/formats", dependencies=secured, tags=["formats"])
    def list_formats() -> list[FormatOut]:
        return hub.formats.list()

    @app.post("/api/formats", dependencies=secured, tags=["formats"])
    @errors
    def create_format(body: FormatIn) -> FormatOut:
        return hub.formats.create(body)

    @app.put("/api/formats/{format_id}", dependencies=secured, tags=["formats"])
    @errors
    def update_format(format_id: str, body: FormatIn) -> FormatOut:
        return hub.formats.update(format_id, body)

    @app.delete("/api/formats/{format_id}", dependencies=secured, tags=["formats"])
    @errors
    def delete_format(format_id: str) -> dict[str, bool]:
        hub.formats.delete(format_id)
        return {"ok": True}

    # -- reels -------------------------------------------------------------------------
    @app.get("/api/reels", dependencies=secured, tags=["reels"])
    def list_reels() -> list[ReelOut]:
        return hub.reels.list()

    @app.post("/api/reels", dependencies=secured, tags=["reels"])
    @errors
    def create_reel(body: ReelCreate) -> ReelOut:
        return hub.reels.create(body)

    @app.get("/api/reels/{reel_id}", dependencies=secured, tags=["reels"])
    @errors
    def get_reel(reel_id: str) -> ReelOut:
        return hub.reels.get(reel_id)

    @app.patch("/api/reels/{reel_id}", dependencies=secured, tags=["reels"])
    @errors
    def patch_reel(reel_id: str, body: ReelPatch) -> ReelOut:
        return hub.reels.patch(reel_id, body)

    @app.delete("/api/reels/{reel_id}", dependencies=secured, tags=["reels"])
    @errors
    def delete_reel(reel_id: str) -> dict[str, bool]:
        hub.reels.delete(reel_id)
        return {"ok": True}

    @app.post("/api/reels/{reel_id}/prepare", dependencies=secured, tags=["reels"])
    @errors
    def prepare_reel(reel_id: str) -> ReelOut:
        return hub.reels.retry_prepare(reel_id)

    @app.post("/api/reels/{reel_id}/render", dependencies=secured, tags=["reels"])
    @errors
    def render_reel(reel_id: str, body: RenderRequest) -> JobOut:
        return JobOut.model_validate(hub.reels.render(reel_id, body.target))

    @app.post("/api/reels/{reel_id}/relayout", dependencies=secured, tags=["reels"])
    @errors
    def relayout_reel(reel_id: str) -> JobOut:
        return JobOut.model_validate(hub.reels.relayout(reel_id))

    @app.post("/api/reels/{reel_id}/roughcut", dependencies=secured, tags=["reels"])
    @errors
    def rough_cut_reel(reel_id: str, body: RoughCutRequest) -> JobOut:
        return JobOut.model_validate(hub.reels.rough_cut(reel_id, body.max_pause_ms, retakes=body.retakes))

    @app.post("/api/reels/{reel_id}/roughcut/restore", dependencies=secured, tags=["reels"])
    @errors
    def restore_cut_reel(reel_id: str, body: RestoreCutRequest) -> ReelOut:
        return hub.reels.restore_cut(reel_id, body.start_ms, body.end_ms)

    @app.delete("/api/reels/{reel_id}/roughcut", dependencies=secured, tags=["reels"])
    @errors
    def clear_rough_cut_reel(reel_id: str) -> ReelOut:
        return hub.reels.clear_rough_cut(reel_id)

    def _reel_file(reel_id: str, kind: str) -> Path:
        reel = hub.reels.get(reel_id)
        media = reel.media or {}
        path = {
            "frame": media.get("frame_path"),
            "source": media.get("source_path"),
            "output": (reel.outputs.get("express") or {}).get("path"),
        }.get(kind)
        if not path or not Path(path).is_file():
            raise HTTPException(404, "Brak pliku")
        return Path(path)

    @app.get("/api/reels/{reel_id}/files/{kind}", dependencies=secured, tags=["reels"])
    @errors
    def reel_file(reel_id: str, kind: str) -> FileResponse:
        if kind not in ("frame", "source", "output"):
            raise HTTPException(404, "Brak pliku")
        return FileResponse(_reel_file(reel_id, kind))

    @app.post("/api/reels/{reel_id}/reveal", dependencies=secured, tags=["reels"])
    @errors
    def reveal(reel_id: str) -> dict[str, bool]:
        path = _reel_file(reel_id, "output")
        if os.name == "nt":
            subprocess.Popen(["explorer.exe", f"/select,{path}"])
        return {"ok": True}

    @app.post("/api/reels/{reel_id}/suggest-graphics", dependencies=secured, tags=["reels"])
    @errors
    def suggest_graphics(reel_id: str, body: SuggestIn | None = None) -> JobOut:
        return JobOut.model_validate(hub.reels.suggest_graphics(reel_id, body))

    @app.post("/api/reels/{reel_id}/changes", dependencies=secured, tags=["reels"])
    @errors
    def apply_change(reel_id: str, body: ChangeIn) -> ReelOut:
        return hub.reels.apply_change(reel_id, body)

    @app.post("/api/reels/{reel_id}/changes/undo", dependencies=secured, tags=["reels"])
    @errors
    def undo_change(reel_id: str) -> ReelOut:
        return hub.reels.undo_change(reel_id)

    @app.post("/api/reels/{reel_id}/changes/{change_id}/approve", dependencies=secured, tags=["reels"])
    @errors
    def approve_change(reel_id: str, change_id: str) -> ReelOut:
        return hub.reels.approve_change(reel_id, change_id)

    @app.post("/api/reels/{reel_id}/changes/{change_id}/reject", dependencies=secured, tags=["reels"])
    @errors
    def reject_change(reel_id: str, change_id: str) -> ReelOut:
        return hub.reels.reject_change(reel_id, change_id)

    @app.post("/api/reels/{reel_id}/assist/estimate", dependencies=secured, tags=["reels"])
    @errors
    def assist_estimate(reel_id: str, body: AssistIn) -> AiCost:
        return hub.reels.assist_estimate(reel_id, body)

    @app.post("/api/reels/{reel_id}/assist", dependencies=secured, tags=["reels"])
    @errors
    def assist(reel_id: str, body: AssistIn) -> JobOut:
        return JobOut.model_validate(hub.reels.assist(reel_id, body))

    @app.get("/api/catalog", dependencies=secured, tags=["reels"])
    @errors
    def catalog() -> dict[str, Any]:
        return hub.reels.catalog()

    @app.get("/api/effects", dependencies=secured, tags=["reels"])
    def effects() -> list[EffectOut]:
        return effects_out(hub.reels.effects)

    # -- disk space ----------------------------------------------------------------------
    @app.get("/api/storage", dependencies=secured, tags=["system"])
    async def storage() -> StorageOut:
        return await asyncio.to_thread(hub.storage.report)

    @app.post("/api/storage/cleanup", dependencies=secured, tags=["system"])
    def storage_cleanup(body: CleanupRequest) -> JobOut:
        title = "Czyszczenie całego cache" if body.everything else "Sprzątanie cache"
        return JobOut.model_validate(hub.engine.submit("storage.cleanup", title=title, params=body.model_dump()))

    # -- graphics library ------------------------------------------------------------------
    def _asset_job(res: dict) -> AssetJobOut:  # type: ignore[type-arg]
        return AssetJobOut(
            asset=AssetOut.model_validate(res["asset"]) if res.get("asset") else None,
            job=JobOut.model_validate(res["job"]) if res.get("job") else None,
        )

    @app.get("/api/assets", dependencies=secured, tags=["assets"])
    def list_assets(client: str | None = None, q: str = "", kind: str | None = None) -> list[AssetOut]:
        return hub.assets.list(client=client, q=q, kind=kind)

    @app.post("/api/assets/import", dependencies=secured, tags=["assets"])
    @errors
    def import_asset(body: AssetImportIn) -> AssetJobOut:
        return _asset_job(hub.assets.import_url(body))

    @app.post("/api/assets/upload", dependencies=secured, tags=["assets"])
    async def upload_asset(request: Request, name: str, client: str = "", tags: str = "") -> AssetJobOut:
        """Raw file bytes in the body (no multipart), file name in ``name``."""
        data = await request.body()
        try:
            res = await asyncio.to_thread(hub.assets.upload, name, data, client, tags)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return _asset_job(res)

    @app.post("/api/assets/chart", dependencies=secured, tags=["assets"])
    @errors
    def chart_asset(body: ChartIn) -> AssetJobOut:
        return _asset_job(hub.assets.chart(body))

    @app.post("/api/assets/market", dependencies=secured, tags=["assets"])
    @errors
    def market_asset(body: MarketIn) -> AssetJobOut:
        return _asset_job(hub.assets.market(body))

    @app.post("/api/stock/search", dependencies=secured, tags=["assets"])
    @errors
    def stock_search(body: StockSearchIn) -> JobOut:
        """B-roll search (Pexels, Pixabay): a job; results in ``result.steps.search``."""
        return JobOut.model_validate(hub.assets.stock_search(body))

    @app.post("/api/stock/pick", dependencies=secured, tags=["assets"])
    @errors
    def stock_pick(body: StockPickIn) -> AssetJobOut:
        return _asset_job(hub.assets.stock_pick(body))

    @app.post("/api/assets/{asset_id}/cutout", dependencies=secured, tags=["assets"])
    @errors
    def cutout_asset(asset_id: str) -> AssetJobOut:
        """A copy of the picture without its background (CPU, about 15 s; model downloaded once)."""
        return _asset_job(hub.assets.cutout(asset_id))

    @app.patch("/api/assets/{asset_id}", dependencies=secured, tags=["assets"])
    @errors
    def patch_asset(asset_id: str, body: AssetPatch) -> AssetOut:
        return hub.assets.patch(asset_id, body)

    @app.delete("/api/assets/{asset_id}", dependencies=secured, tags=["assets"])
    @errors
    def delete_asset(asset_id: str) -> dict[str, bool]:
        hub.assets.delete(asset_id)
        return {"ok": True}

    @app.get("/api/assets/{asset_id}/files/{role}", dependencies=secured, tags=["assets"])
    @errors
    def asset_file(asset_id: str, role: str) -> FileResponse:
        if role not in ("main", "thumb", "base", "reveal", "data"):
            raise HTTPException(404, "Brak pliku")
        # Library files never change in place (new asset = new id): cache hard in the browser.
        return FileResponse(hub.assets.file(asset_id, role), headers={"Cache-Control": "private, max-age=31536000"})

    # -- events ------------------------------------------------------------------------
    @app.websocket("/api/ws")
    async def ws(socket: WebSocket, token: str = "") -> None:
        if not secrets.compare_digest(token, hub.config.token):
            await socket.close(code=4401)
            return
        await socket.accept()
        hub.resolve.touch()
        q = hub.bus.subscribe()
        try:
            while True:
                try:
                    event = await asyncio.wait_for(q.get(), timeout=15)
                except TimeoutError:
                    hub.resolve.touch()
                    event = {"type": "ping", "data": {}}
                await socket.send_json(event)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            hub.bus.unsubscribe(q)

    ui = hub.config.ui_dist
    if ui.is_dir():
        app.mount("/", StaticFiles(directory=ui, html=True), name="ui")
    return app
