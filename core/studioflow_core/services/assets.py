"""Graphics library: pictures, icons, coin logos and crypto charts, ready to place on reels."""

from __future__ import annotations

import logging
import shutil
import uuid
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select

from studioflow_core.db.models import Asset, Job
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.jobs.engine import JobEngine
from studioflow_core.schemas import (
    AssetImportIn,
    AssetOut,
    AssetPatch,
    ChartIn,
    MarketIn,
    StockPickIn,
    StockSearchIn,
)
from studioflow_core.services.reels import NotFoundError, ohlc_key

log = logging.getLogger(__name__)

UPLOAD_LIMIT = 30 * 1024 * 1024
UPLOAD_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}  # b-roll for video cards (ADR 0007 §8)
VIDEO_LIMIT = 400 * 1024 * 1024
CLIP_MAX_S = 60
FILE_ROLES = ("main", "thumb", "base", "reveal", "data")  # data: chart prices (JSON) for the live chart


def asset_to_out(a: Asset) -> AssetOut:
    return AssetOut(
        id=a.id,
        client=a.client,
        name=a.name,
        tags=a.tags,
        kind=a.kind,  # type: ignore[arg-type]
        width=a.width,
        height=a.height,
        layers=[r for r in FILE_ROLES if r in (a.files or {})],
        source=a.source or {},
        created_at=a.created_at.isoformat() if a.created_at else None,
    )


class AssetService:
    def __init__(self, db: Database, engine: JobEngine, bus: EventBus, data_dir: Path) -> None:
        self.db, self.engine, self.bus = db, engine, bus
        self.library = data_dir / "library"
        self.incoming = data_dir / "incoming"
        engine.when_done("asset-import", self._imported)
        engine.when_done("asset-chart", self._charted)
        engine.when_done("asset-market", self._marketed)
        engine.when_done("asset-video", self._clipped)
        engine.when_done("asset-stock-video", self._clipped)
        engine.when_done("asset-stock-photo", self._imported)
        engine.when_done("asset-cutout", self._imported)
        # Called after candles for a reel proposal arrive: (attach, asset id or None on failure).
        self.on_market: Callable[[dict[str, Any], str | None], None] | None = None

    # -- queries ---------------------------------------------------------------------
    def list(self, client: str | None = None, q: str = "", kind: str | None = None) -> list[AssetOut]:
        with self.db.session() as s:
            stmt = select(Asset).order_by(Asset.created_at.desc()).limit(500)
            if client is not None:
                stmt = stmt.where(or_(Asset.client == client, Asset.client == ""))
            if kind:
                stmt = stmt.where(Asset.kind == kind)
            for word in q.lower().split():
                like = f"%{word}%"
                stmt = stmt.where(or_(Asset.name.ilike(like), Asset.tags.ilike(like)))
            return [asset_to_out(a) for a in s.scalars(stmt)]

    def get(self, asset_id: str) -> AssetOut:
        with self.db.session() as s:
            a = s.get(Asset, asset_id)
            if a is None:
                raise NotFoundError(asset_id)
            return asset_to_out(a)

    def files(self, asset_id: str) -> dict[str, str]:
        with self.db.session() as s:
            a = s.get(Asset, asset_id)
            if a is None:
                raise NotFoundError(asset_id)
            return dict(a.files or {})

    def file(self, asset_id: str, role: str) -> Path:
        path = self.files(asset_id).get(role)
        if not path or not Path(path).is_file():
            raise NotFoundError(f"{asset_id}/{role}")
        return Path(path)

    def find_by_key(self, key: str) -> AssetOut | None:
        if not key:
            return None
        with self.db.session() as s:
            for a in s.scalars(select(Asset).where(Asset.kind.in_(("icon", "logo", "image", "chart", "video")))):
                if (a.source or {}).get("key") == key:
                    return asset_to_out(a)
        return None

    # -- commands --------------------------------------------------------------------
    def import_url(self, req: AssetImportIn) -> dict[str, Any]:
        if not req.url.startswith(("https://", "http://")):
            raise ValueError("Podaj link zaczynający się od https://")
        existing = self.find_by_key(req.key)
        if existing is not None:
            return {"asset": existing.model_dump(mode="json")}
        job = self.engine.submit(
            "asset-import",
            title=f"Grafika: {req.name}",
            params={"source": req.url, "meta": req.model_dump()},
            owner="assets",
        )
        return {"job": job}

    def upload(self, name: str, data: bytes, client: str = "", tags: str = "") -> dict[str, Any]:
        ext = Path(name).suffix.lower()
        video = ext in VIDEO_TYPES
        if ext not in UPLOAD_TYPES and not video:
            raise ValueError("Obsługiwane pliki: PNG, JPG, WebP, GIF, SVG oraz klipy MP4, MOV, WebM, MKV")
        if not data or len(data) > (VIDEO_LIMIT if video else UPLOAD_LIMIT):
            raise ValueError("Plik jest pusty albo za duży (obraz do 30 MB, klip do 400 MB)")
        self.incoming.mkdir(parents=True, exist_ok=True)
        path = self.incoming / f"{uuid.uuid4()}{ext}"
        path.write_bytes(data)
        meta = {"name": Path(name).stem[:300] or "grafika", "client": client, "tags": tags, "kind": "image",
                "provider": "plik", "license": "", "key": "", "url": ""}  # fmt: skip
        if video:
            job = self.engine.submit(
                "asset-video",
                title=f"Klip: {meta['name']}",
                params={
                    "source": str(path),
                    "meta": {**meta, "kind": "video"},
                    "incoming": str(path),
                    "max_seconds": CLIP_MAX_S,
                },
                owner="assets",
            )
            return {"job": job}
        job = self.engine.submit(
            "asset-import",
            title=f"Grafika: {meta['name']}",
            params={"source": str(path), "meta": meta, "incoming": str(path)},
            owner="assets",
        )
        return {"job": job}

    def chart(self, req: ChartIn) -> dict[str, Any]:
        job = self.engine.submit(
            "asset-chart",
            title=f"Wykres: {req.name} ({req.days})",
            params={**req.model_dump(mode="json"), "as_of": date.today().isoformat()},
            owner="assets",
        )
        return {"job": job}

    def cutout(self, asset_id: str) -> dict[str, Any]:
        """A copy of a library picture with the background cut out (plugin sf.cutout, CPU).
        The original stays; the same picture again gives the existing copy."""
        a = self.get(asset_id)
        if a.kind != "image":
            raise ValueError("Tło można wyciąć tylko ze zdjęcia lub obrazu")
        key = f"cutout:{asset_id}"
        existing = self.find_by_key(key)
        if existing is not None:
            return {"asset": existing.model_dump(mode="json")}
        src = a.source or {}
        meta = {"name": f"{a.name} (bez tła)"[:300], "client": a.client, "tags": a.tags, "kind": "image",
                "provider": str(src.get("provider") or ""), "license": str(src.get("license") or ""), "key": key,
                "url": str(src.get("url") or ""), "author": str(src.get("author") or "")}  # fmt: skip
        job = self.engine.submit(
            "asset-cutout",
            title=f"Wycinanie tła: {a.name}",
            params={"source": str(self.file(asset_id, "main")), "meta": meta},
            owner="assets",
        )
        return {"job": job}

    def stock_search(self, req: StockSearchIn) -> dict[str, Any]:
        """Search job; results are reused for the rest of the day (``day`` is in the cache key)."""
        return self.engine.submit(
            "stock-search",
            title=f"Przebitki: {req.query}",
            params={**req.model_dump(mode="json"), "day": date.today().isoformat()},
            owner="assets",
        )

    def stock_pick(self, req: StockPickIn) -> dict[str, Any]:
        """Downloads a picked result into the library (once: the same file again gives the asset)."""
        key = f"{req.provider}:{req.id}:{req.kind}"
        existing = self.find_by_key(key)
        if existing is not None:
            return {"asset": existing.model_dump(mode="json")}
        meta = {"name": req.name.strip()[:300], "client": req.client, "tags": req.tags,
                "kind": "video" if req.kind == "video" else "image", "provider": req.provider,
                "license": req.license, "key": key, "url": req.page_url, "author": req.author}  # fmt: skip
        recipe = "asset-stock-video" if req.kind == "video" else "asset-stock-photo"
        what = "Klip" if req.kind == "video" else "Zdjęcie"
        job = self.engine.submit(
            recipe,
            title=f"{what} z {req.provider.capitalize()}: {meta['name']}",
            params={
                "provider": req.provider,
                "id": req.id,
                "kind": req.kind,
                "url": req.file_url,
                "meta": meta,
                "max_seconds": CLIP_MAX_S,
            },
            owner="assets",
        )
        return {"job": job}

    def market(self, req: MarketIn, attach: dict[str, Any] | None = None) -> dict[str, Any]:
        """Candles of a coin ending at ``req.end`` (the recording time) for the chart_ta template.
        ``attach``: ``{reel_id, graphic_id}`` of a proposal waiting for these candles."""
        params = req.model_dump(mode="json")
        if attach:
            params["attach"] = attach
        job = self.engine.submit(
            "asset-market",
            title=f"Świece: {req.symbol.upper()} {req.interval} do {req.end[:16].replace('T', ' ')}",
            params=params,
            owner="assets",
        )
        return {"job": job}

    def patch(self, asset_id: str, patch: AssetPatch) -> AssetOut:
        with self.db.session() as s:
            a = s.get(Asset, asset_id)
            if a is None:
                raise NotFoundError(asset_id)
            if patch.name is not None and patch.name.strip():
                a.name = patch.name.strip()[:300]
            if patch.client is not None:
                a.client = patch.client.strip()
            if patch.tags is not None:
                a.tags = patch.tags.strip()
            s.flush()
            out = asset_to_out(a)
        self.bus.publish("asset.updated", out.model_dump(mode="json"))
        return out

    def delete(self, asset_id: str) -> None:
        with self.db.session() as s:
            a = s.get(Asset, asset_id)
            if a is None:
                raise NotFoundError(asset_id)
            s.delete(a)
        shutil.rmtree(self.library / asset_id, ignore_errors=True)
        self.bus.publish("asset.deleted", {"id": asset_id})

    def create_from_files(
        self,
        *,
        files: dict[str, str],
        name: str,
        kind: str,
        width: int,
        height: int,
        client: str = "",
        tags: str = "",
        source: dict[str, Any] | None = None,
    ) -> AssetOut:
        """Copy produced files (artifacts may be cleaned up) into the durable library."""
        asset_id = str(uuid.uuid4())
        dest = self.library / asset_id
        dest.mkdir(parents=True, exist_ok=True)
        kept: dict[str, str] = {}
        for role, path in files.items():
            if role in FILE_ROLES and path and Path(path).is_file():
                target = dest / f"{role}{Path(path).suffix.lower() or '.png'}"
                shutil.copy2(path, target)
                kept[role] = str(target)
        if "main" not in kept:
            raise ValueError("Brak pliku grafiki")
        with self.db.session() as s:
            a = Asset(
                id=asset_id,
                client=client.strip(),
                name=name.strip()[:300] or "grafika",
                tags=tags.strip(),
                kind=kind,
                files=kept,
                width=int(width),
                height=int(height),
                source=source or {},
            )
            s.add(a)
            s.flush()
            out = asset_to_out(a)
        self.bus.publish("asset.created", out.model_dump(mode="json"))
        return out

    # -- completion hooks ------------------------------------------------------------
    def _imported(self, job: Job) -> None:
        incoming = job.params.get("incoming")
        try:
            if job.status != "done" or not job.result:
                return
            meta = job.params.get("meta") or {}
            res = job.result["steps"]["import"]
            source = {k: meta.get(k, "") for k in ("provider", "license", "key", "url")}
            if meta.get("author"):
                source["author"] = meta["author"]
            if not source["url"] and str(job.params.get("source", "")).startswith("http"):
                source["url"] = job.params["source"]
            self.create_from_files(
                files=res["files"],
                name=meta.get("name") or "grafika",
                kind=meta.get("kind") or "image",
                width=res["width"],
                height=res["height"],
                client=meta.get("client") or "",
                tags=meta.get("tags") or "",
                source=source,
            )
        finally:
            if incoming:
                Path(incoming).unlink(missing_ok=True)

    def _charted(self, job: Job) -> None:
        if job.status != "done" or not job.result:
            return
        p = job.params
        res = job.result["steps"]["chart"]
        days = {"1": "24h", "365": "1 rok", "max": "całość"}.get(str(p["days"]), f"{p['days']} dni")
        self.create_from_files(
            files={**res["files"], **({"data": res["data"]} if res.get("data") else {})},
            name=f"{p['name']} – wykres {days} ({p['as_of']})",
            kind="chart",
            width=res["width"],
            height=res["height"],
            client=p.get("client") or "",
            tags=" ".join(filter(None, [p["symbol"], p["coin_id"], "wykres", "chart"])),
            source={
                "provider": "coingecko",
                "coin_id": p["coin_id"],
                "symbol": p["symbol"],
                "days": p["days"],
                "as_of": p["as_of"],
                "meta": res.get("meta", {}),
                "license": "dane: CoinGecko",
            },
        )

    def _marketed(self, job: Job) -> None:
        p = job.params
        attach = p.get("attach")
        if job.status != "done" or not job.result:
            if attach and self.on_market and job.status in ("failed", "cancelled"):
                self.on_market(attach, None)
            return
        res = job.result["steps"]["candles"]
        source = {"binance": "Binance", "coingecko": "CoinGecko"}.get(res["source"], res["source"])
        when = p["end"][:16].replace("T", " ")
        asset = self.create_from_files(
            files=res["files"],
            name=f"{p.get('name') or p['symbol'].upper()} – świece {p['interval']} do {when}",
            kind="chart",
            width=res["width"],
            height=res["height"],
            client=p.get("client") or "",
            tags=" ".join(filter(None, [p["symbol"], p.get("coin_id"), "świece", "AT", "ohlc"])),
            source={
                "provider": res["source"],
                "ohlc": True,
                "symbol": p["symbol"].upper(),
                "coin_id": p.get("coin_id"),
                "interval": p["interval"],
                "end": p["end"],
                "ath": res.get("ath"),
                "license": f"dane: {source}",
                "key": ohlc_key(p["symbol"], p["interval"], p["end"]),
            },
        )
        if attach and self.on_market:
            self.on_market(attach, asset.id)

    def _clipped(self, job: Job) -> None:
        incoming = job.params.get("incoming")
        try:
            if job.status != "done" or not job.result:
                return
            meta = job.params.get("meta") or {}
            res = job.result["steps"]["clip"]
            self.create_from_files(
                files=res["files"],
                name=meta.get("name") or "klip",
                kind="video",
                width=res["width"],
                height=res["height"],
                client=meta.get("client") or "",
                tags=meta.get("tags") or "",
                source={
                    **{k: meta.get(k, "") for k in ("provider", "license", "key", "url", "author") if meta.get(k)},
                    "provider": meta.get("provider") or "plik",
                    "license": meta.get("license") or "",
                    "duration_ms": res.get("duration_ms", 0),
                    "cut": bool(res.get("cut")),
                },
            )
        finally:
            if incoming:
                Path(incoming).unlink(missing_ok=True)
