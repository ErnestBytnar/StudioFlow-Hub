"""Reel lifecycle: create -> prepare job -> edit -> render (express MP4 or Resolve timeline)."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import uuid
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from studioflow_core.db.models import Format, Job, Reel
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.jobs.engine import JobEngine
from studioflow_core.schemas import (
    AiCost,
    AssistIn,
    CaptionStyle,
    ChangeIn,
    ChangeOut,
    MarketIn,
    ReelCreate,
    ReelOps,
    ReelOut,
    ReelPatch,
    ReelSpec,
    SuggestIn,
)
from studioflow_core.services import assist as assist_ctx
from studioflow_core.services import changes as change_ops
from studioflow_core.services import timemap
from studioflow_core.services.settings import SettingsService
from studioflow_core.services.system import ensure_space

if TYPE_CHECKING:
    from studioflow_core.services.ai import AiService
    from studioflow_core.services.assets import AssetService

log = logging.getLogger(__name__)


class NotFoundError(LookupError):
    pass


class ConflictError(Exception):
    pass


def reel_to_out(r: Reel) -> ReelOut:
    return ReelOut(
        id=r.id,
        title=r.title,
        format_id=r.format_id,
        status=r.status,
        source=r.source,
        spec=ReelSpec.model_validate(r.spec or {}),
        media=r.media,
        captions=r.captions,
        graphics=r.graphics or [],
        camera=r.camera or [],
        fx=r.fx or [],
        variety=r.variety or {},
        changes=[ChangeOut.model_validate({k: v for k, v in c.items() if k != "before"}) for c in (r.changes or [])],
        outputs=r.outputs or {},
        created_at=r.created_at.isoformat() if r.created_at else None,
        updated_at=r.updated_at.isoformat() if r.updated_at else None,
    )


def _safe(text: str, limit: int = 60) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", text).strip().rstrip(".")
    return re.sub(r"\s+", " ", cleaned)[:limit] or "rolka"


def _clock_ms(text: str | None) -> int | None:
    """User time ``h:mm:ss(.fff)`` -> integer milliseconds (exact, no floats)."""
    if not text:
        return None
    parts = text.strip().replace(",", ".").split(":")
    if len(parts) > 3 or any(not p or p.startswith("-") for p in parts):
        raise ValueError(text)
    total = Fraction(0)
    for p in parts:
        total = total * 60 + Fraction(p)
    return round(total * 1000)


def _caption_half(style: CaptionStyle) -> float:
    """Half the height of the caption block, as a fraction of the frame (graphics keep away)."""
    if style.preset == "classic":
        return style.lines * style.size * 1.15 / 2 / 1920 + 0.02
    # Motion-engine looks: a lead-in line plus up to two key-word lines (captions.ts LOOKS).
    return style.size * 3.6 / 2 / 1920 + 0.02


def shift_captions(captions: list[dict[str, Any]], delta_ms: int, length_ms: int | None) -> list[dict[str, Any]]:
    """Move captions after a change of the reel's in-point; drop what falls outside."""
    out = []
    for c in captions:
        words = [{**w, "start_ms": w["start_ms"] - delta_ms, "end_ms": w["end_ms"] - delta_ms} for w in c["words"]]
        words = [w for w in words if w["end_ms"] > 0 and (length_ms is None or w["start_ms"] < length_ms)]
        if not words:
            continue
        start = max(0, c["start_ms"] - delta_ms)
        end = c["end_ms"] - delta_ms if length_ms is None else min(length_ms, c["end_ms"] - delta_ms)
        out.append({**c, "words": words, "start_ms": start, "end_ms": max(end, start + 1)})
    return out


def shift_graphics(items: list[dict[str, Any]], delta_ms: int, length_ms: int | None) -> list[dict[str, Any]]:
    out = []
    for g in items:
        start, end = g["start_ms"] - delta_ms, g["end_ms"] - delta_ms
        if end <= 0 or (length_ms is not None and start >= length_ms):
            continue
        start = max(0, start)
        end = end if length_ms is None else min(end, length_ms)
        out.append({**g, "start_ms": start, "end_ms": max(end, start + 1)})
    return out


FX_NAMES = {"whip": "Przejście: whip", "zoom": "Przejście: zoom", "flash": "Przejście: błysk",
            "glitch": "Efekt: glitch", "shake": "Efekt: wstrząs",
            "slide": "Podział ekranu: przesuń obraz prowadzącego"}  # fmt: skip
SPEAKER_EYES_Y = 0.4  # where the speaker's eyes sit in the camera picture (reel_otio.ZOOM_ANCHOR_Y)


def split_slide(params: dict[str, Any]) -> float:
    """How far a split screen moves the camera picture (fraction of the height, + = down): the
    speaker's eyes go to the middle of the half left uncovered, the band uncovered by the move
    stays under the split. Mirrored by ``splitSlide`` in the UI (lib/fx.ts)."""
    ratio = min(0.75, max(0.25, float(params.get("ratio") or 0.5)))
    if params.get("half") == "bottom":
        offset = (1 - ratio) / 2 - SPEAKER_EYES_Y
    else:
        offset = (1 + ratio) / 2 - SPEAKER_EYES_Y
    limit = 0.9 * ratio
    return round(max(-limit, min(limit, offset)), 4)


CHANGES_KEPT = 30  # change sets remembered per reel (with what they touched, for undo)
HANDLE_MS = 10_000  # kept around a requested range by ingest.source@1 (widening needs no new download)
HOOK_MS = 2400


def hook_graphic(text: str, *, approved: bool) -> dict[str, Any]:
    """The moment's hook as a "hook_title" at the start (id "hook": one per reel)."""
    return {
        "id": "hook", "template": "hook_title", "params": {"text": text}, "asset_id": None,
        "start_ms": 0, "end_ms": HOOK_MS, "x": 0.5, "y": 0.12, "w": 0.9, "rotation": 0,
        "anim_in": "none", "anim_out": "fade", "idle": "none", "approved": approved, "note": "Hook z radaru",
    }  # fmt: skip


def widen_over_edge(span: tuple[int, int], captions: list[tuple[int, int]]) -> tuple[int, int]:
    """Merge range for a widened reel: also the caption cut by the old edge (it lost words
    there), so it is chunked again from the transcript with the new part."""
    a, b = span
    for start, end in captions:
        if start <= b < end:  # crosses the old start edge (the new part ends at b)
            b = max(b, end)
        if start < a <= end:  # crosses the old end edge
            a = min(a, start)
    return a, b


def media_fps(m: dict[str, Any]) -> Fraction:
    fps = m["probe"]["fps"]
    return Fraction(int(fps["num"]), int(fps["den"]))


def ohlc_key(symbol: str, interval: str, end: str) -> str:
    """The same candles (coin, interval, minute) are fetched once: historical data never changes."""
    return f"ohlc:{symbol.upper()}:{interval}:{end[:16]}"


def media_pieces(m: dict[str, Any]) -> list[timemap.Piece]:
    """What the reel plays: the rough cut's kept pieces, or the whole in..out range."""
    return timemap.pieces(m.get("cuts") or [[int(m["in_ms"]), int(m["out_ms"])]], media_fps(m))


def reel_length(m: dict[str, Any] | None) -> int:
    if not m:
        return 0
    if m.get("cuts"):
        return timemap.length(media_pieces(m), media_fps(m))
    return int(m.get("out_ms") or 0) - int(m.get("in_ms") or 0)


CUT_MARKERS = {  # rough-cut reason -> (Resolve marker colour, name)
    "silence": ("Blue", "Cięcie: pauza"),
    "filler": ("Yellow", "Cięcie: „yyy”"),
    "retake": ("Red", "Cięcie: dubel"),
}
NOTE_MAX = 240


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= NOTE_MAX else text[: NOTE_MAX - 1] + "…"


def resolve_markers(
    media: dict[str, Any],
    captions: list[dict[str, Any]],
    graphics: list[dict[str, Any]],
    camera: list[dict[str, Any]] | None = None,
    fx: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Notes for the editor on the Resolve timeline (reel time, ms): where the automatic cut
    took something out and why, the hook and the other graphics, and stretches of captions
    nobody has checked yet (text straight from the transcription)."""
    out: list[dict[str, Any]] = []
    ps = media_pieces(media)
    seams: dict[int, list[dict[str, Any]]] = {}
    for x in media.get("cut_removed") or [] if media.get("cuts") else []:
        at = timemap.seam(int(x["start_ms"]), int(x["end_ms"]), ps)
        if at is not None:
            seams.setdefault(at, []).append(x)
    for at, removed in sorted(seams.items()):
        reasons = [str(x.get("reason") or "silence") for x in removed]
        main = next((r for r in ("retake", "filler", "silence") if r in reasons), "silence")
        color, name = CUT_MARKERS.get(main, CUT_MARKERS["silence"])
        cut_ms = sum(int(x["end_ms"]) - int(x["start_ms"]) for x in removed)
        said = " / ".join(str(x.get("text") or "").strip() for x in removed if str(x.get("text") or "").strip())
        note = f"Wycięto {cut_ms / 1000:.1f} s" + (f": {said}" if said else "")
        out.append({"id": f"cut-{at}", "ms": at, "duration_ms": 0, "name": name, "note": _short(note), "color": color})
    for g in graphics:
        text = next((str(v) for k, v in (g.get("params") or {}).items() if isinstance(v, str) and k in
                     ("text", "title", "headline", "label", "value", "subtitle") and v.strip()), "")  # fmt: skip
        hook = g.get("id") == "hook"
        out.append({
            "id": f"graphic-{g['id']}", "ms": int(g["start_ms"]), "duration_ms": int(g["end_ms"]) - int(g["start_ms"]),
            "name": "Hook" if hook else f"Grafika: {g.get('template')}", "note": _short(text),
            "color": "Pink" if hook else "Green",
        })  # fmt: skip
    for c in camera or []:
        target = "wykres" if c.get("target") == "chart" else "prowadzący"
        out.append({
            "id": f"camera-{c['id']}", "ms": int(c["start_ms"]), "duration_ms": int(c["end_ms"]) - int(c["start_ms"]),
            "name": "Kamera: zbliżenie", "color": "Lavender",
            "note": f"{target}, {round(float(c.get('zoom') or 1) * 100)}%: tu skok, w MP4 płynny najazd",
        })  # fmt: skip
    for x in fx or []:
        name = FX_NAMES.get(str(x.get("kind")), str(x.get("kind")))
        out.append({
            "id": f"fx-{x['id']}", "ms": int(x["start_ms"]) + int(x.get("lead_ms") or 0),
            "duration_ms": 0, "name": name, "color": "Sand",
            "note": "W MP4 wypalone; tu dodaj efekt lub przejście Resolve (Hub go nie wstawia)",
        })  # fmt: skip
    run: list[dict[str, Any]] = []
    for c in [*captions, None]:  # consecutive unchecked captions -> one ranged marker
        if c is not None and not c.get("approved") and c.get("words"):
            run.append(c)
            continue
        if run:
            text = " ".join(" ".join(str(w["text"]) for w in r["words"]) for r in run)
            a, b = int(run[0]["start_ms"]), int(run[-1]["end_ms"])
            out.append({"id": f"check-{run[0]['id']}", "ms": a, "duration_ms": b - a, "name": "Sprawdź napisy",
                        "note": _short(text), "color": "Cyan"})  # fmt: skip
            run = []
    return sorted(out, key=lambda m: (m["ms"], m["id"]))


class ReelService:
    def __init__(
        self, db: Database, engine: JobEngine, bus: EventBus, settings: SettingsService, data_dir: Path
    ) -> None:
        self.db, self.engine, self.bus, self.settings, self.data_dir = db, engine, bus, settings, data_dir
        self.assets: AssetService | None = None  # set by the Hub (avoids an import cycle)
        self.ui_dist: Path | None = None  # UI build with the motion engine page (set by the Hub)
        self.effects: dict[str, dict[str, Any]] = {}  # effects/*.yaml (set by the Hub)
        self.catalog_path: Path | None = None  # dist/motion-catalog.json of the UI build (set by the Hub)
        self.prompts_dir: Path | None = None
        self.ai: AiService | None = None  # costs and the LLM provider (set by the Hub)
        self._catalog: tuple[float, dict[str, Any]] | None = None
        engine.when_done("reel-assist", self._assisted)
        engine.when_done("reel-suggest", self._suggested)
        engine.when_done("reel-prepare", self._prepared)
        engine.when_done("reel-render", self._rendered)
        engine.when_done("reel-resolve", self._sent_to_resolve)
        engine.when_done("reel-relayout", self._relayouted)
        engine.when_done("reel-roughcut", self._rough_cut_done)

    # -- queries ---------------------------------------------------------------------
    def list(self) -> list[ReelOut]:
        with self.db.session() as s:
            return [reel_to_out(r) for r in s.scalars(select(Reel).order_by(Reel.created_at.desc()).limit(200))]

    def get(self, reel_id: str) -> ReelOut:
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            return reel_to_out(r)

    def _publish(self, r: Reel) -> ReelOut:
        out = reel_to_out(r)
        self.bus.publish("reel.updated", out.model_dump(mode="json"))
        return out

    # -- commands --------------------------------------------------------------------
    def create(self, req: ReelCreate, autopilot: dict[str, Any] | None = None) -> ReelOut:
        """``autopilot``: graphics proposals are approved and the reel is delivered without clicks."""
        src = req.source
        if src.kind == "url" and not (src.url or "").strip():
            raise ValueError("Podaj link do filmu")
        if src.kind == "file" and not (src.path or "").strip():
            raise ValueError("Podaj ścieżkę do pliku")
        if src.kind == "files":
            src = src.model_copy(update={"paths": [p.strip() for p in src.paths or [] if p.strip()]})
            if len(src.paths or []) < 2:
                raise ValueError("Podaj co najmniej dwa pliki")
        for t in (src.start, src.end):
            if t:
                try:
                    _clock_ms(t)
                except ValueError as exc:
                    raise ValueError(f"Nieprawidłowy czas: {t}") from exc
        ensure_space(self.data_dir, Path(self.settings.get().workspace))
        spec = req.spec
        client = ""
        if req.format_id:
            with self.db.session() as s:
                fmt = s.get(Format, req.format_id)
                if fmt is None:
                    raise NotFoundError(req.format_id)
                client = fmt.client
                if spec is None:
                    spec = ReelSpec.model_validate(fmt.spec)
        spec = spec or ReelSpec()
        first = src.path if src.kind == "file" else (src.paths or [None])[0] if src.kind == "files" else None
        title = (req.title or "").strip() or (Path(first).stem if first else "Nowa rolka")
        reel_id = str(uuid.uuid4())
        with self.db.session() as s:
            r = Reel(
                id=reel_id,
                title=title,
                format_id=req.format_id,
                status="preparing",
                source={
                    **src.model_dump(),
                    "client": client,
                    **({"hook": req.hook.strip()} if req.hook and req.hook.strip() else {}),
                    **({"autopilot": autopilot} if autopilot else {}),
                },
                spec=spec.model_dump(mode="json"),
                outputs={"autopilot": {"stage": "preparing"}} if autopilot else {},
            )
            s.add(r)
            s.flush()
            out = self._publish(r)
        self._submit_prepare(out)
        return self.get(reel_id)

    def _submit_prepare(self, reel: ReelOut) -> None:
        src = reel.source
        start_ms = _clock_ms(src.get("start")) or 0
        if src.get("kind") in ("file", "files"):
            frame_ms = start_ms + 1000
        else:  # a downloaded section begins with up to HANDLE_MS before the moment
            frame_ms = min(start_ms, HANDLE_MS) + 1000
        job = self.engine.submit(
            "reel-prepare",
            title=f"Przygotowanie: {reel.title}",
            owner=f"reel:{reel.id}",
            params={
                "reel_id": reel.id,
                "source": {k: src.get(k) for k in ("kind", "url", "path", "paths", "start", "end")},
                "frame_ms": frame_ms,
                "language": reel.spec.language,
                "glossary": reel.spec.glossary,
                "style": reel.spec.style.model_dump(),
                "asr": self.settings.asr(),
            },
        )
        with self.db.session() as s:
            r = s.get(Reel, reel.id)
            assert r is not None
            r.status = "preparing"
            r.outputs = {**(r.outputs or {}), "prepare_job": job["id"]}
            self._publish(r)

    def retry_prepare(self, reel_id: str) -> ReelOut:
        reel = self.get(reel_id)
        if reel.status == "preparing" and self._active_job(reel_id):
            raise ConflictError("Rolka jest właśnie przygotowywana")
        self._submit_prepare(reel)
        return self.get(reel_id)

    def patch(self, reel_id: str, patch: ReelPatch) -> ReelOut:
        out, widened = self._patch(reel_id, patch)
        if widened and out.status == "ready" and out.media:
            # The range grew into the prepared handles: captions for the new part come from the
            # transcript; edits elsewhere stay (relayout with merge_range).
            new = media_pieces(out.media)
            caps = [(c.start_ms, c.end_ms) for c in out.captions or []]
            for a, b in widened:
                span = timemap.map_span(a, b, new)
                if span:
                    self.relayout(reel_id, merge_range=widen_over_edge(span, caps))
        return out

    def _patch(self, reel_id: str, patch: ReelPatch) -> tuple[ReelOut, list[tuple[int, int]]]:
        """Apply the patch; also returns the source spans (ms) the reel range grew by."""
        widened: list[tuple[int, int]] = []
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            if patch.title is not None:
                r.title = patch.title.strip() or r.title
            if patch.spec is not None:
                r.spec = patch.spec.model_dump(mode="json")
            if patch.captions is not None:
                r.captions = [c.model_dump() for c in patch.captions]
            if patch.graphics is not None:
                bad = [g.id for g in patch.graphics if g.end_ms <= g.start_ms]
                if bad:
                    raise ValueError("Grafika musi kończyć się po początku")
                r.graphics = [g.model_dump() for g in patch.graphics]
            if patch.camera is not None:
                if any(c.end_ms <= c.start_ms for c in patch.camera):
                    raise ValueError("Ruch kamery musi kończyć się po początku")
                r.camera = [c.model_dump() for c in patch.camera]
            if patch.fx is not None:
                if any(x.end_ms <= x.start_ms for x in patch.fx):
                    raise ValueError("Efekt musi kończyć się po początku")
                r.fx = [x.model_dump() for x in patch.fx]
            media = dict(r.media or {})
            if patch.in_ms is not None or patch.out_ms is not None:
                in_ms = patch.in_ms if patch.in_ms is not None else media.get("in_ms", 0)
                out_ms = patch.out_ms if patch.out_ms is not None else media.get("out_ms")
                if out_ms is not None and out_ms <= in_ms:
                    raise ValueError("Koniec musi być po początku")
                old_in, old_out = int(media.get("in_ms", 0)), media.get("out_ms")
                if in_ms < old_in:
                    widened.append((in_ms, old_in))
                if out_ms is not None and old_out is not None and out_ms > int(old_out):
                    widened.append((int(old_out), out_ms))
                if media.get("cuts") and out_ms is not None:
                    # Keep the rough cut inside the new range; a wider range extends the edge pieces.
                    old = media_pieces(media)
                    cuts = [[max(a, in_ms), min(b, out_ms)] for a, b in media["cuts"] if b > in_ms and a < out_ms]
                    cuts = cuts or [[in_ms, out_ms]]
                    if in_ms < media["cuts"][0][0]:
                        cuts[0][0] = in_ms
                    if out_ms > media["cuts"][-1][1]:
                        cuts[-1][1] = out_ms
                    media.update(in_ms=in_ms, out_ms=out_ms, cuts=timemap.snap(cuts, media_fps(media)))
                    new = media_pieces(media)
                    if r.captions and patch.captions is None:
                        r.captions = timemap.remap_captions(list(r.captions), old, new)
                    if r.graphics and patch.graphics is None:
                        r.graphics = timemap.remap_graphics(list(r.graphics), old, new)
                    if r.camera and patch.camera is None:
                        r.camera = timemap.remap_graphics(list(r.camera), old, new)
                    if r.fx and patch.fx is None:
                        r.fx = timemap.remap_graphics(list(r.fx), old, new)
                    r.media = media
                    s.flush()
                    return self._publish(r), widened
                delta = in_ms - media.get("in_ms", 0)
                length = out_ms - in_ms if out_ms is not None else None
                if r.captions and patch.captions is None:
                    r.captions = shift_captions(list(r.captions), delta, length)
                if r.graphics and patch.graphics is None:
                    r.graphics = shift_graphics(list(r.graphics), delta, length)
                if r.camera and patch.camera is None:
                    r.camera = shift_graphics(list(r.camera), delta, length)
                if r.fx and patch.fx is None:
                    r.fx = shift_graphics(list(r.fx), delta, length)
                media["in_ms"], media["out_ms"] = in_ms, out_ms
                r.media = media
            s.flush()
            return self._publish(r), widened

    def delete(self, reel_id: str) -> None:
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            s.delete(r)
        self.bus.publish("reel.deleted", {"id": reel_id})

    def render(self, reel_id: str, target: str) -> dict[str, Any]:
        reel = self.get(reel_id)
        if reel.status != "ready" or not reel.media or reel.captions is None:
            raise ConflictError("Rolka nie jest jeszcze gotowa")
        ensure_space(self.data_dir, Path(self.settings.get().workspace))
        m = reel.media
        captions = [c.model_dump() for c in reel.captions]
        params = {
            "reel_id": reel.id,
            "title": reel.title,
            "source_path": m["source_path"],
            "media": m["probe"],
            "in_ms": m["in_ms"],
            "out_ms": m["out_ms"],
            "segments": m.get("cuts"),  # rough cut: source pieces played back to back
            "spec": reel.spec.model_dump(mode="json"),
            "captions": captions,
            "graphics": self._render_graphics(reel),
            "camera": self._render_camera(reel),
            "fx": self._render_fx(reel),
            # Separate step (own cache): editing a graphic does not re-render the captions.
            "caption_layer": self._caption_layer(reel, captions),
            # Render page of the motion engine (part of the UI build); its file stamp is part of
            # the cache key, so a rebuilt engine re-renders graphics.
            "engine": str(self.ui_dist / "motion.html") if self.ui_dist else "",
        }
        version = hashlib.sha256(
            json.dumps(
                [
                    params["spec"],
                    captions,
                    params["graphics"],
                    params["camera"],
                    params["fx"],
                    m["in_ms"],
                    m["out_ms"],
                    m.get("cuts"),
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()[:6]
        if target == "express":
            params["file_name"] = f"{_safe(reel.title)}.mp4"
            return self.engine.submit(
                "reel-render", title=f"Render: {reel.title}", params=params, owner=f"reel:{reel.id}"
            )
        params["timeline_name"] = f"{_safe(reel.title, 50)} · SF {version}"
        # Media for Resolve live next to the client's reels, not in the cache (which gets cleaned):
        # a timeline must never lose its clips.
        client = _safe((reel.source or {}).get("client") or "Bez klienta")
        params["media_dir"] = str(
            Path(self.settings.get().workspace) / client / "Resolve" / _safe(params["timeline_name"], 80)
        )
        params["copy_source"] = not m.get("original", False)
        params["markers"] = resolve_markers(m, captions, params["graphics"], params["camera"], params["fx"])
        return self.engine.submit(
            "reel-resolve", title=f"Do Resolve: {reel.title}", params=params, owner=f"reel:{reel.id}"
        )

    @staticmethod
    def _caption_layer(reel: ReelOut, captions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The captions as one motion-engine layer over the whole reel (on top of the graphics)."""
        length = reel_length(reel.media)
        if length <= 0 or not any(c.get("words") for c in captions):
            return []
        style = reel.spec.style.model_dump(mode="json")
        return [
            {
                "id": "captions",
                "template": "captions",
                "params": {"chunks": captions, "style": style},
                "start_ms": 0,
                "end_ms": length,
                "x": 0.5,
                "y": style["position"],
                "w": 1.0,
                "rotation": 0,
                "anim_in": "none",
                "anim_out": "none",
                "idle": "none",
                "approved": True,
            }
        ]

    def _list_logo_files(self, params: dict[str, Any] | None) -> dict[str, dict[str, str]]:
        """Logo files of a list template (ranking/tier list): asset id -> {"main": path}."""
        try:
            ids = json.loads((params or {}).get("logos") or "{}")
        except (TypeError, ValueError):
            return {}
        out: dict[str, dict[str, str]] = {}
        for aid in ids.values() if isinstance(ids, dict) else ():
            try:
                files = self.assets.files(str(aid)) if self.assets else {}
            except NotFoundError:
                continue
            if files.get("main"):
                out[str(aid)] = {"main": files["main"]}
        return out

    @staticmethod
    def _render_camera(reel: ReelOut) -> list[dict[str, Any]]:
        """Approved camera moves inside the reel (proposals are left out, like graphics)."""
        length = reel_length(reel.media)
        out = []
        for c in reel.camera:
            end = min(c.end_ms, length) if length > 0 else c.end_ms
            if c.approved and end > c.start_ms:
                out.append({**c.model_dump(mode="json"), "end_ms": end})
        return sorted(out, key=lambda c: (c["start_ms"], c["id"]))

    @staticmethod
    def _render_fx(reel: ReelOut) -> list[dict[str, Any]]:
        """Approved effects inside the reel, plus the picture slide under each split screen."""
        length = reel_length(reel.media)
        out = []
        for x in reel.fx:
            end = min(x.end_ms, length) if length > 0 else x.end_ms
            if x.approved and end > x.start_ms:
                out.append({**x.model_dump(mode="json"), "end_ms": end})
        for g in reel.graphics:
            end = min(g.end_ms, length) if length > 0 else g.end_ms
            params = g.params or {}
            if g.template != "split" or not g.approved or not g.asset_id or params.get("shift") is False:
                continue
            offset = split_slide(params)
            if offset and end > g.start_ms:
                out.append({"id": f"slide-{g.id}", "kind": "slide", "start_ms": g.start_ms, "end_ms": end,
                            "lead_ms": 0, "offset": offset, "approved": True, "note": ""})  # fmt: skip
        return sorted(out, key=lambda x: (x["start_ms"], x["id"]))

    def _render_graphics(self, reel: ReelOut) -> list[dict[str, Any]]:
        """Approved graphics with their library files (proposals not yet approved are left out)."""
        length = reel_length(reel.media)
        out = []
        for g in reel.graphics:
            if not g.approved:
                continue
            files: dict[str, str] = {}
            if not g.asset_id and g.template in ("video_card", "broll", "split"):
                continue  # a b-roll proposal still waiting for its clip
            if g.asset_id:
                try:
                    files = self.assets.files(g.asset_id) if self.assets else {}
                except NotFoundError:
                    log.warning("graphic %s: asset %s is gone", g.id, g.asset_id)
                    if g.template in ("image", "video_card", "broll"):
                        continue
            end = min(g.end_ms, length) if length > 0 else g.end_ms
            if end <= g.start_ms:
                continue
            item = g.model_dump(mode="json")
            item.update(end_ms=end, files={k: v for k, v in files.items() if k in ("main", "base", "reveal", "data")})
            if extra := self._list_logo_files(g.params):
                item["extra_files"] = extra
            out.append(item)
        return sorted(out, key=lambda i: (i["start_ms"], i["id"]))

    def suggest_graphics(self, reel_id: str, req: SuggestIn | None = None) -> dict[str, Any]:
        """Graphics and camera proposals from what is said (free, no LLM), shaped by an effects
        recipe and seeded variants. ``req.reroll``: new variants, same content; ``start_ms``/
        ``ranges``: only those parts of the reel (filling still stretches)."""
        req = req or SuggestIn()
        reel = self.get(reel_id)
        if reel.status != "ready" or not reel.media:
            raise ConflictError("Rolka nie jest jeszcze gotowa")
        g = reel.spec.graphics
        recipe_id = g.recipe if req.recipe is None else req.recipe
        if recipe_id and recipe_id not in self.effects:
            raise ValueError(f"Nie ma przepisu „{recipe_id}”")
        recipe = self.effects.get(recipe_id) or {}
        reroll = int((reel.variety or {}).get("reroll", 0)) + (1 if req.reroll else 0)
        temperature = g.temperature if req.temperature is None else req.temperature
        temperature = max(temperature, float(recipe.get("temperature_min") or 0))
        ranges = None
        if req.ranges is not None:
            length = reel_length(reel.media)
            if not req.ranges or any(a < 0 or a >= b or (length > 0 and b > length) for a, b in req.ranges):
                raise ValueError("Zły fragment rolki")
            ranges = [[a, b] for a, b in sorted(req.ranges)]
        what = recipe.get("name") or "grafiki"
        return self.engine.submit(
            "reel-suggest",
            title=f"Propozycje ({what}): {reel.title}",
            owner=f"reel:{reel.id}",
            params={
                "reel_id": reel.id,
                **self._transcript_params(reel),
                "topics": reel.spec.graphics.topics,
                "camera": reel.spec.graphics.camera,
                "recipe": recipe,
                "recipe_id": recipe_id,
                "reroll": reroll,
                "seed": f"{reel.id}:{reroll}",
                "temperature": temperature,
                "recent": self._recent_looks(reel),
                "ranges": ranges,
                "max_still_ms": g.max_still_ms,
                # Cuts of the rough cut in reel ms (transitions go there).
                "seams": [p.reel_in for p in media_pieces(reel.media)[1:]] if reel.media else [],
                "layout": {
                    "layout": reel.spec.layout,
                    "split": reel.spec.split,
                    "order": reel.spec.order,
                    "caption_y": reel.spec.style.position,
                    "caption_half": _caption_half(reel.spec.style),
                },
                "as_of": date.today().isoformat(),
                # The recording day (Fear & Greed of that day); empty when unknown.
                "recorded_on": self._recorded_day(reel),
            },
        )

    def _recent_looks(self, reel: ReelOut, n: int = 10) -> list[dict[str, Any]]:
        """Fingerprints of the client's latest reels (the director avoids repeating them)."""
        if not reel.format_id:
            return []
        with self.db.session() as s:
            fmt = s.get(Format, reel.format_id)
            q = select(Reel.variety).where(Reel.id != reel.id)
            if fmt is not None and fmt.client:
                q = q.join(Format, Format.id == Reel.format_id).where(Format.client == fmt.client)
            else:
                q = q.where(Reel.format_id == reel.format_id)
            rows = s.execute(q.order_by(Reel.created_at.desc()).limit(n * 3)).scalars().all()
        return [v["fingerprint"] for v in rows if isinstance(v, dict) and v.get("fingerprint")][:n]

    def _suggested(self, job: Job) -> None:
        if job.status != "done" or not job.result or self.assets is None:
            reel_id = job.params.get("reel_id")
            if reel_id and self._autopilot_of(reel_id):
                self._deliver(reel_id)  # graphics are a bonus: a failed proposal never blocks the reel
            return
        plan = job.result["steps"]["suggest"]
        reel = self.get(job.params["reel_id"])
        autopilot = bool((reel.source or {}).get("autopilot"))
        # New proposals replace old ones (in the range only, when filling); the radar's hook stays.
        rng = job.params.get("ranges")

        def replaced(start: int, approved: bool) -> bool:
            return not approved and (rng is None or any(a <= start < b for a, b in rng))

        keep = [g.model_dump() for g in reel.graphics if g.id == "hook" or not replaced(g.start_ms, g.approved)]
        fetch: list[tuple[str, MarketIn]] = []  # candles to download for chart_ta proposals
        logo_ids: dict[str, str] = {}
        for coin_id, logo in (plan.get("logos") or {}).items():
            asset = self.assets.find_by_key(logo["key"])
            if asset is None:
                asset = self.assets.create_from_files(
                    files=logo["files"],
                    name=f"{logo['label']} ({logo.get('symbol', '').upper()})",
                    kind="logo",
                    width=logo["width"],
                    height=logo["height"],
                    tags=" ".join(filter(None, [logo.get("symbol"), coin_id, "coin"])),
                    source={"provider": "coingecko", "key": logo["key"], "url": logo["url"],
                            "license": logo.get("license", "")},
                )  # fmt: skip
            logo_ids[coin_id] = asset.id
        for p in plan.get("items", []):
            start, end = int(p["start_ms"]), int(p["end_ms"])
            if any(g.get("template") == p["template"] and abs(g["start_ms"] - start) < 1500 for g in keep):
                continue
            coin = p.get("coin") or {}
            params = dict(p.get("params") or {})
            gid = str(uuid.uuid4())
            note = p.get("note", "")
            asset_id = logo_ids.get(coin.get("id", ""))
            if p.get("broll"):
                if autopilot:
                    continue  # rendered right away: nobody picks the clip
                note += " · wybierz klip: „Znajdź przebitkę” w inspektorze"
            if m := p.get("market"):
                if autopilot:
                    continue  # the reel is rendered right away: no waiting for candles
                until, exact = self._recorded_time(reel, int(m["at_ms"]))
                req = MarketIn(symbol=m["symbol"], name=m.get("name", ""), coin_id=m.get("coin_id", ""), end=until,
                               interval=m.get("interval", "1h"), count=80, client=self._client_of(reel))  # fmt: skip
                note += f" · notowania do {until[:16].replace('T', ' ')} UTC"
                if not exact:
                    note += " (brak daty nagrania: sprawdź datę)"
                found = self.assets.find_by_key(ohlc_key(req.symbol, req.interval, req.end))
                if found is not None:
                    asset_id = found.id
                else:
                    asset_id = None
                    fetch.append((gid, req))
            if p.get("logo_coins"):
                # Lists (ranking): label -> logo asset, read by the template.
                params["logos"] = json.dumps(
                    {label: logo_ids[c["id"]] for label, c in p["logo_coins"].items() if c["id"] in logo_ids}
                )
            keep.append(
                {
                    "id": gid,
                    "template": p["template"],
                    "params": params,
                    "asset_id": asset_id,
                    "start_ms": start,
                    "end_ms": end,
                    "x": p["x"],
                    "y": p["y"],
                    "w": p["w"],
                    "rotation": p.get("rotation", 0),
                    "anim_in": p["anim_in"],
                    "anim_out": p["anim_out"],
                    "idle": p.get("idle", "auto"),
                    "approved": autopilot,
                    "note": note,
                }
            )
        # Effects (transitions at cuts, shake): like camera moves.
        effects = [x.model_dump() for x in reel.fx if not replaced(x.start_ms, x.approved)]
        for x in plan.get("fx") or []:
            start, end = int(x["start_ms"]), int(x["end_ms"])
            if any(e["start_ms"] < end and start < e["end_ms"] for e in effects):
                continue
            effects.append({
                "id": str(uuid.uuid4()), "kind": x["kind"], "start_ms": start, "end_ms": end,
                "lead_ms": int(x.get("lead_ms") or 0), "strength": float(x.get("strength") or 1.0),
                "direction": x.get("direction") or "left", "approved": autopilot, "note": x.get("note", ""),
            })  # fmt: skip
        # Camera: new proposals replace old ones, approved moves stay.
        moves = [c.model_dump() for c in reel.camera if not replaced(c.start_ms, c.approved)]
        for c in plan.get("camera") or []:
            start, end = int(c["start_ms"]), int(c["end_ms"])
            if any(m["start_ms"] < end and start < m["end_ms"] for m in moves):
                continue
            moves.append({
                "id": str(uuid.uuid4()), "start_ms": start, "end_ms": end, "zoom": float(c.get("zoom") or 1.18),
                "ease_in_ms": int(c.get("ease_in_ms", 350)), "ease_out_ms": int(c.get("ease_out_ms", 450)),
                "target": c.get("target", "speaker"), "focus_x": c.get("focus_x"), "focus_y": c.get("focus_y"),
                "approved": autopilot, "note": c.get("note", ""),
            })  # fmt: skip
        with self.db.session() as s:
            r = s.get(Reel, reel.id)
            if r is None:
                return
            r.graphics = sorted(keep, key=lambda g: g["start_ms"])
            r.camera = sorted(moves, key=lambda c: c["start_ms"])
            r.fx = sorted(effects, key=lambda x: x["start_ms"])
            if rng is None:
                r.variety = {"reroll": job.params.get("reroll", 0), "recipe": job.params.get("recipe_id", ""),
                             "fingerprint": plan.get("fingerprint") or {}}  # fmt: skip
            self._publish(r)
        for gid, req in fetch:
            self.assets.market(req, attach={"reel_id": reel.id, "graphic_id": gid})
        if autopilot:
            self._deliver(reel.id)

    def _recorded_time(self, reel: ReelOut, at_ms: int) -> tuple[str, bool]:
        """Real time (ISO UTC, to the minute) of a reel moment: the recording start plus the source
        position. Without a recording date: now, marked as not exact."""
        m = reel.media or {}
        now = datetime.now(UTC)
        try:
            start = datetime.fromisoformat(str(m["recorded_at"]).replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=UTC)
            src = timemap.to_source(at_ms, media_pieces(m))
            t, exact = min(now, start + timedelta(milliseconds=src)), True
        except (KeyError, TypeError, ValueError):
            t, exact = now, False
        return t.astimezone(UTC).replace(second=0, microsecond=0).isoformat(), exact

    def _recorded_day(self, reel: ReelOut) -> str:
        t, exact = self._recorded_time(reel, reel_length(reel.media) // 2)
        return t[:10] if exact else ""

    def _client_of(self, reel: ReelOut) -> str:
        if not reel.format_id:
            return ""
        with self.db.session() as s:
            fmt = s.get(Format, reel.format_id)
            return fmt.client if fmt is not None else ""

    def attach_market(self, attach: dict[str, Any], asset_id: str | None) -> None:
        """Candles for a chart_ta proposal arrived (or failed: the proposal goes away)."""
        with self.db.session() as s:
            r = s.get(Reel, attach.get("reel_id"))
            if r is None:
                return
            out = []
            for g in r.graphics or []:
                if g.get("id") == attach.get("graphic_id"):
                    if asset_id is None:
                        if g.get("approved"):
                            out.append(g)
                        continue
                    g = {**g, "asset_id": asset_id}
                out.append(g)
            r.graphics = out
            self._publish(r)

    # -- change sets (ReelOps@1, ADR 0007 §1) ------------------------------------------------
    def catalog(self) -> dict[str, Any]:
        """The template catalog from the UI build (cached until the file changes)."""
        path = self.catalog_path
        if path is None or not path.is_file():
            raise ConflictError("Brak katalogu szablonów: zbuduj interfejs (StudioFlow.bat robi to sam)")
        mtime = path.stat().st_mtime
        if self._catalog is None or self._catalog[0] != mtime:
            self._catalog = (mtime, json.loads(path.read_text(encoding="utf-8")))
        return self._catalog[1]

    def apply_change(self, reel_id: str, req: ChangeIn) -> ReelOut:
        """Apply ReelOps as one proposed change set. Fails when nothing could be applied."""
        reel = self.get(reel_id)
        if reel.status != "ready" or not reel.media:
            raise ConflictError("Rolka nie jest jeszcze gotowa")
        change_id = uuid.uuid4().hex[:12]
        layers = change_ops.Layers(
            [g.model_dump() for g in reel.graphics], [c.model_dump() for c in reel.camera],
            [c.model_dump() for c in reel.captions or []], reel_length(reel.media),
            [x.model_dump() for x in reel.fx], [p.reel_in for p in media_pieces(reel.media)[1:]],
        )  # fmt: skip
        res = change_ops.apply(layers, req.ops, self.catalog(), change_id, recipes=set(self.effects))
        if not res.items and not res.recipes:
            raise ValueError("; ".join(res.errors) or "Nic do zmiany")
        record = {"id": change_id, "title": req.title[:200], "source": req.source, "status": "proposed",
                  "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "items": res.items,
                  "summary": req.ops.summary[:300], "notes": res.notes[:20], "errors": res.errors[:20],
                  "before": res.before}  # fmt: skip
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            r.graphics, r.camera, r.captions = res.layers.graphics, res.layers.camera, res.layers.captions
            r.fx = res.layers.fx
            r.changes = [*(r.changes or []), record][-CHANGES_KEPT:]
            out = self._publish(r)
        for recipe in res.recipes:
            self.suggest_graphics(reel_id, SuggestIn(recipe=recipe))
        return out

    def _change_layers(self, reel_id: str, change_id: str | None, action: str) -> ReelOut:
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            sets = list(r.changes or [])
            if change_id is None:  # undo: the newest one that is not undone yet
                change = next((c for c in reversed(sets) if c["status"] != "rejected"), None)
                if change is None:
                    raise ConflictError("Nie ma czego cofnąć")
            else:
                change = next((c for c in sets if c["id"] == change_id), None)
                if change is None:
                    raise NotFoundError(change_id)
            layers = change_ops.Layers(
                list(r.graphics or []), list(r.camera or []), list(r.captions or []), 0, list(r.fx or [])
            )
            if action == "approve":
                layers, status = change_ops.approve(layers, change), "approved"
            else:
                layers, status = change_ops.reject(layers, change), "rejected"
            r.graphics, r.camera, r.captions = layers.graphics, layers.camera, layers.captions
            r.fx = layers.fx
            r.changes = [{**c, "status": status} if c["id"] == change["id"] else c for c in sets]
            return self._publish(r)

    def approve_change(self, reel_id: str, change_id: str) -> ReelOut:
        return self._change_layers(reel_id, change_id, "approve")

    def reject_change(self, reel_id: str, change_id: str) -> ReelOut:
        return self._change_layers(reel_id, change_id, "reject")

    def undo_change(self, reel_id: str) -> ReelOut:
        return self._change_layers(reel_id, None, "reject")

    # -- the assistant's AI request (ADR 0007 §4) ---------------------------------------------
    def _assist_prompt(self, reel: ReelOut, req: AssistIn) -> dict[str, str]:
        if self.prompts_dir is None:
            raise ConflictError("Brak katalogu promptów")
        client = ""
        if reel.format_id:
            with self.db.session() as s:
                fmt = s.get(Format, reel.format_id)
                client = fmt.client if fmt else ""
        recipe = self.effects.get(reel.spec.graphics.recipe or "")
        command = req.text
        if req.mode == "director":
            style = f"przepis „{recipe['name']}”: {recipe.get('description', '')}" if recipe else "styl domowy klienta"
            command = f"Dopracuj całą rolkę ({style}). {req.text}".strip()
        return assist_ctx.render(
            self.prompts_dir / assist_ctx.PROMPT, catalog=self.catalog(), recipes=self.effects, client=client,
            layout=reel.spec.layout, length_ms=reel_length(reel.media),
            captions=[c.model_dump() for c in reel.captions or []],
            graphics=[g.model_dump() for g in reel.graphics], camera=[c.model_dump() for c in reel.camera],
            command=command, playhead_ms=req.clock_ms, director=req.mode == "director",
            fx=[x.model_dump() for x in reel.fx],
            seams=[p.reel_in for p in media_pieces(reel.media)[1:]] if reel.media else [],
        )  # fmt: skip

    def assist_estimate(self, reel_id: str, req: AssistIn) -> AiCost:
        if self.ai is None:
            raise ConflictError("AI niedostępne")
        reel = self.get(reel_id)
        provider, model = self.ai.provider()
        if provider == "none":
            raise ConflictError("Wybierz dostawcę AI w Ustawienia → AI (albo pisz polecenia, które Hub zna bez AI)")
        tokens = assist_ctx.estimate_tokens(self._assist_prompt(reel, req))
        return self.ai.cost(provider, model, tokens, assist_ctx.EST_OUTPUT_TOKENS, estimate=True)

    def assist(self, reel_id: str, req: AssistIn) -> dict[str, Any]:
        """An AI request: the LLM turns the command into ReelOps, applied as a proposal when done."""
        assert self.ai is not None
        reel = self.get(reel_id)
        if reel.status != "ready" or not reel.media:
            raise ConflictError("Rolka nie jest jeszcze gotowa")
        est = self.assist_estimate(reel_id, req)
        if not est.free and not req.confirm_cost:
            raise ConflictError(f"Płatny krok AI (ok. {est.cost_pln} zł): potwierdź koszt")
        self.ai.check_budget(est)
        prompt = self._assist_prompt(reel, req)
        dest = self.data_dir / "reels" / reel.id / f"assist-{uuid.uuid4().hex[:8]}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(prompt, ensure_ascii=False), encoding="utf-8")
        title = ("Dopracuj z AI" if req.mode == "director" else f"Asystent: {req.text}")[:200]
        return self.engine.submit(
            "reel-assist",
            title=f"{title} · {reel.title}"[:300],
            owner=f"reel:{reel.id}",
            params={
                "reel_id": reel.id,
                "prompt_path": str(dest),
                "schema": assist_ctx.SCHEMA,
                "llm_settings": self.ai.llm_settings(),
                "nonce": dest.stem,
                "change_title": title,
                "mode": req.mode,
            },
        )

    def _assist_state(self, reel_id: str, state: dict[str, Any]) -> None:
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is not None:
                r.outputs = {**(r.outputs or {}), "assist": state}
                self._publish(r)

    def _assisted(self, job: Job) -> None:
        reel_id = job.params["reel_id"]
        if job.status != "done" or not job.result:
            msg = (job.error or {}).get("message", "AI nie odpowiedziało")
            self._assist_state(reel_id, {"status": "failed", "error": msg, "job": job.id})
            return
        if self.ai is not None:
            try:
                self.ai.record_job(job, "assist")
            except Exception:
                log.exception("AI usage not recorded")
        try:
            data = json.loads(Path(job.result["steps"]["llm"]["result_path"]).read_text(encoding="utf-8"))
            summary = str(data.get("summary") or "")
            if not data.get("ops"):
                self._assist_state(reel_id, {"status": "empty", "summary": summary, "job": job.id})
                return
            ops: ReelOps = assist_ctx.from_flat(data)
            source = "director" if job.params.get("mode") == "director" else "ai"
            self.apply_change(reel_id, ChangeIn(title=job.params["change_title"], source=source, ops=ops))
            self._assist_state(reel_id, {"status": "done", "summary": summary, "job": job.id})
        except (ValueError, KeyError, OSError, ConflictError) as exc:
            log.warning("assistant result not applied: %s", exc)
            msg = f"Nie udało się zastosować zmian AI: {exc}"
            self._assist_state(reel_id, {"status": "failed", "error": msg, "job": job.id})

    def relayout(self, reel_id: str, merge_range: tuple[int, int] | None = None) -> dict[str, Any]:
        """Re-chunk captions from the transcript with the current style. Without ``merge_range``
        all manual edits are discarded; with it (reel ms) only captions inside it are replaced."""
        reel = self.get(reel_id)
        if reel.status != "ready" or not reel.media:
            raise ConflictError("Rolka nie jest jeszcze gotowa")
        return self.engine.submit(
            "reel-relayout",
            title=f"Napisy: {reel.title}",
            owner=f"reel:{reel.id}",
            params={
                "reel_id": reel.id,
                "style": reel.spec.style.model_dump(),
                **self._transcript_params(reel),
                **({"merge_range": list(merge_range)} if merge_range else {}),
            },
        )

    def _transcript_params(self, reel: ReelOut) -> dict[str, Any]:
        """Transcript for jobs that place things in reel time (captions, graphics plan).

        Without a rough cut the job shifts the transcript by ``shift_ms``; with one, the words are
        mapped to reel time here (cut words left out) and the job gets that copy unshifted."""
        m = reel.media or {}
        if not m.get("cuts"):
            return {
                "transcript_path": m["transcript_path"],
                "shift_ms": m["in_ms"] - m.get("transcribed_in_ms", m["in_ms"]),
                "length_ms": (m["out_ms"] - m["in_ms"]) if m.get("out_ms") is not None else None,
            }
        ps = media_pieces(m)
        key = hashlib.sha256(json.dumps([m["transcript_path"], m["cuts"]]).encode()).hexdigest()[:12]
        dest = self.data_dir / "reels" / reel.id / f"transcript-cut-{key}.json"
        if not dest.is_file():
            data = json.loads(Path(m["transcript_path"]).read_text(encoding="utf-8"))
            offset = int(m.get("transcribed_in_ms", 0))
            data["words"] = timemap.map_words(data.get("words") or [], offset, ps)
            segs = []
            for seg in data.get("segments") or []:
                span = timemap.map_span(int(seg["start_ms"]) + offset, int(seg["end_ms"]) + offset, ps)
                if span:
                    segs.append({**seg, "start_ms": span[0], "end_ms": span[1]})
            data["segments"] = segs
            data["duration_ms"] = reel_length(m)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(dest)
        return {"transcript_path": str(dest), "shift_ms": 0, "length_ms": reel_length(m)}

    # -- rough cut (ADR 0006) ----------------------------------------------------------
    def rough_cut(
        self, reel_id: str, max_pause_ms: int = 220, *, retakes: bool = True, auto: bool = False
    ) -> dict[str, Any]:
        """Cut pauses, fillers and (optionally) retakes out of the reel's range (no AI). ``auto``:
        the format's cut right after preparation; the autopilot continues when it ends."""
        reel = self.get(reel_id)
        if reel.status != "ready" or not reel.media:
            raise ConflictError("Rolka nie jest jeszcze gotowa")
        return self.engine.submit(
            "reel-roughcut",
            title=f"Cięcie pauz i dubli: {reel.title}",
            owner=f"reel:{reel.id}",
            params={
                "reel_id": reel.id,
                "transcript_path": reel.media["transcript_path"],
                "max_pause_ms": int(max_pause_ms),
                "retakes": bool(retakes),
                "auto": auto,
            },
        )

    def _rough_cut_done(self, job: Job) -> None:
        reel_id = str(job.params["reel_id"])
        try:
            self._apply_rough_cut(job)
        finally:
            if job.params.get("auto"):
                self._autopilot_continue(reel_id)  # the automatic cut never blocks the reel

    def _apply_rough_cut(self, job: Job) -> None:
        if job.status != "done" or not job.result:
            return
        plan = job.result["steps"]["plan"]
        with self.db.session() as s:
            r = s.get(Reel, job.params["reel_id"])
            if r is None or not r.media:
                return
            media = dict(r.media)
            fps = media_fps(media)
            off, lo, hi = int(media.get("transcribed_in_ms", 0)), int(media["in_ms"]), int(media["out_ms"])
            keep = [[max(lo, a + off), min(hi, b + off)] for a, b in plan["keep"] if b + off > lo and a + off < hi]
            cuts = timemap.snap(keep, fps)
            if not cuts:
                log.warning("rough cut of %s kept nothing; ignored", r.id)
                return
            old = media_pieces(media)
            media["cuts"] = cuts
            media["cut_removed"] = [
                {**x, "start_ms": int(x["start_ms"]) + off, "end_ms": int(x["end_ms"]) + off}
                for x in plan.get("removed") or []
                if int(x["end_ms"]) + off > lo and int(x["start_ms"]) + off < hi
            ]
            new = media_pieces(media)
            if r.captions:
                r.captions = timemap.remap_captions(list(r.captions), old, new)
            if r.graphics:
                r.graphics = timemap.remap_graphics(list(r.graphics), old, new)
            if r.camera:
                r.camera = timemap.remap_graphics(list(r.camera), old, new)
            if r.fx:
                r.fx = timemap.remap_graphics(list(r.fx), old, new)
            r.media = media
            self._publish(r)

    def restore_cut(self, reel_id: str, start_ms: int, end_ms: int) -> ReelOut:
        """Put one cut-out fragment (source ms) back into the reel; its captions come back from
        the transcript, the rest of the captions keep their edits."""
        if end_ms <= start_ms:
            raise ValueError("Pusty fragment")
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            if not r.media or not r.media.get("cuts"):
                raise ConflictError("Rolka nie ma cięć")
            media = dict(r.media)
            fps = media_fps(media)
            a, b = max(int(media["in_ms"]), start_ms), min(int(media["out_ms"]), end_ms)
            if b <= a:
                raise ValueError("Fragment jest poza zakresem rolki")
            old = media_pieces(media)
            media["cuts"] = timemap.snap([*media["cuts"], [a, b]], fps)
            media["cut_removed"] = [
                x for x in media.get("cut_removed") or [] if not (int(x["start_ms"]) >= a and int(x["end_ms"]) <= b)
            ]
            new = media_pieces(media)
            if r.captions:
                r.captions = timemap.remap_captions(list(r.captions), old, new)
            if r.graphics:
                r.graphics = timemap.remap_graphics(list(r.graphics), old, new)
            if r.camera:
                r.camera = timemap.remap_graphics(list(r.camera), old, new)
            if r.fx:
                r.fx = timemap.remap_graphics(list(r.fx), old, new)
            r.media = media
            s.flush()
            out = self._publish(r)
        span = timemap.map_span(a, b, new)
        if span:
            self.relayout(reel_id, merge_range=span)
        return out

    def clear_rough_cut(self, reel_id: str) -> ReelOut:
        """Back to the whole range: graphics move back, captions are laid out again."""
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                raise NotFoundError(reel_id)
            if not r.media or not r.media.get("cuts"):
                return self._publish(r)
            media = dict(r.media)
            old = media_pieces(media)
            media.pop("cuts", None)
            media.pop("cut_removed", None)
            new = media_pieces(media)
            if r.graphics:
                r.graphics = timemap.remap_graphics(list(r.graphics), old, new)
            if r.camera:
                r.camera = timemap.remap_graphics(list(r.camera), old, new)
            if r.fx:
                r.fx = timemap.remap_graphics(list(r.fx), old, new)
            if r.captions:
                r.captions = timemap.remap_captions(list(r.captions), old, new)
            r.media = media
            s.flush()
            out = self._publish(r)
        self.relayout(reel_id)  # restored parts need their captions back
        return out

    def _relayouted(self, job: Job) -> None:
        if job.status != "done" or not job.result:
            return
        with self.db.session() as s:
            r = s.get(Reel, job.params["reel_id"])
            if r is None:
                return
            caps = job.result["steps"]["captions"]["captions"]
            if job.params.get("shift_ms"):
                caps = shift_captions(caps, int(job.params["shift_ms"]), job.params.get("length_ms"))
            if rng := job.params.get("merge_range"):
                # Restored fragment: new captions inside it, everything else (with edits) stays.
                a, b = int(rng[0]), int(rng[1])
                inside = [c for c in caps if a <= (int(c["start_ms"]) + int(c["end_ms"])) // 2 < b]
                keep = [c for c in r.captions or [] if not (a <= (int(c["start_ms"]) + int(c["end_ms"])) // 2 < b)]
                caps = sorted([*keep, *inside], key=lambda c: int(c["start_ms"]))
            r.captions = caps
            self._publish(r)

    def _active_job(self, reel_id: str) -> bool:
        with self.db.session() as s:
            return (
                s.scalar(select(Job.id).where(Job.owner == f"reel:{reel_id}", Job.status.in_(("queued", "running"))))
                is not None
            )

    # -- completion hooks (run on job worker threads) ------------------------------------
    def _prepared(self, job: Job) -> None:
        reel_id = job.params.get("reel_id")
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                return
            if job.status != "done" or not job.result:
                r.status = "failed"
                r.outputs = {**(r.outputs or {}), "error": (job.error or {}).get("message", "Błąd")}
                self._publish(r)
                return
            st = job.result["steps"]
            ingest, probe = st["ingest"], st["probe"]
            # ingest.in/out_ms: the prepared (transcribed) window with handles; trim_*: the reel.
            window_in = int(ingest.get("in_ms") or 0)
            in_ms = ingest.get("trim_in_ms")
            in_ms = window_in if in_ms is None else int(in_ms)
            out_ms = ingest.get("trim_out_ms")
            if out_ms is None:
                out_ms = ingest.get("out_ms") if ingest.get("out_ms") is not None else probe["duration_ms"]
            out_ms = min(int(out_ms), int(probe["duration_ms"]))
            r.media = {
                "source_path": ingest["path"],
                "original": ingest.get("original", False),
                "source_title": ingest.get("title"),
                "in_ms": in_ms,
                "out_ms": out_ms,
                "transcribed_in_ms": window_in,
                "probe": probe,
                # Real time at the start of the source file (market data of the minute spoken about).
                "recorded_at": ingest.get("recorded_at") or probe.get("creation_time"),
                "recorded_kind": ingest.get("recorded_kind") or ("camera" if probe.get("creation_time") else None),
                "frame_path": st["frame"]["path"],
                "transcript_path": st["transcribe"]["transcript_path"],
                "asr": {k: st["transcribe"].get(k) for k in ("device", "model", "language")},
            }
            if r.title == "Nowa rolka" and ingest.get("title"):
                r.title = str(ingest["title"])[:300]
            r.captions = shift_captions(st["captions"]["captions"], in_ms - window_in, out_ms - in_ms)
            hook = (r.source or {}).get("hook")
            ap = (r.source or {}).get("autopilot") or {}
            if hook and not any(g.get("id") == "hook" for g in r.graphics or []) and ap.get("graphics", True):
                # The moment's hook from the radar on screen at the start: approved by the autopilot,
                # a proposal (AI colour) when the reel was made by hand.
                r.graphics = [hook_graphic(hook, approved=bool(ap)), *(r.graphics or [])]
            r.status = "ready"
            outputs = dict(r.outputs or {})
            outputs.pop("error", None)
            r.outputs = outputs
            self._publish(r)
        if reel_id:
            self._after_prepare(str(reel_id))

    def _after_prepare(self, reel_id: str) -> None:
        """The format's automatic cut first (graphics are planned on the cut reel), then the autopilot."""
        reel = self.get(reel_id)
        mode = reel.spec.auto_cut
        if mode != "off" and reel.media and not reel.media.get("cuts"):
            try:
                self.rough_cut(reel_id, retakes=mode == "all", auto=True)
                return
            except Exception as exc:  # noqa: BLE001 - the reel stays usable without the cut
                log.warning("automatic cut of %s skipped: %s", reel_id, exc)
        self._autopilot_continue(reel_id)

    # -- autopilot -------------------------------------------------------------------------
    def _autopilot_of(self, reel_id: str) -> dict[str, Any] | None:
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            return ((r.source or {}).get("autopilot") or None) if r else None

    def _autopilot_stage(self, reel_id: str, stage: str, error: str | None = None) -> None:
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                return
            state = {"stage": stage, **({"error": error} if error else {})}
            r.outputs = {**(r.outputs or {}), "autopilot": state}
            self._publish(r)

    def _autopilot_continue(self, reel_id: str) -> None:
        ap = self._autopilot_of(reel_id)
        if not ap or self.get(reel_id).status != "ready":
            return
        if ap.get("graphics", True) and self.assets is not None:
            try:
                self.suggest_graphics(reel_id)
                self._autopilot_stage(reel_id, "graphics")
                return
            except Exception as exc:  # noqa: BLE001 - continue without graphics
                log.warning("autopilot graphics skipped: %s", exc)
        self._deliver(reel_id)

    def _deliver(self, reel_id: str) -> None:
        ap = self._autopilot_of(reel_id)
        if not ap:
            return
        target = ap.get("deliver", "express")
        if target == "none":
            self._autopilot_stage(reel_id, "done")
            return
        try:
            self.render(reel_id, target)
            self._autopilot_stage(reel_id, "rendering")
        except Exception as exc:  # noqa: BLE001 - e.g. Resolve closed: the reel stays ready for a manual send
            self._autopilot_stage(reel_id, "error", str(exc))

    def _rendered(self, job: Job) -> None:
        if job.status != "done" or not job.result:
            reel_id = job.params.get("reel_id")
            if job.status == "failed" and reel_id and self._autopilot_of(reel_id):
                self._autopilot_stage(reel_id, "error", (job.error or {}).get("message", "Błąd"))
            return
        reel_id = job.params["reel_id"]
        produced = Path(job.result["steps"]["render"]["path"])
        with self.db.session() as s:
            r = s.get(Reel, reel_id)
            if r is None:
                return
            client = _safe((r.source or {}).get("client") or "Bez klienta")
            folder = Path(self.settings.get().workspace) / client
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / f"{datetime.now():%Y-%m-%d} {produced.name}"
            n = 2
            while dest.exists():
                dest = folder / f"{datetime.now():%Y-%m-%d} {produced.stem} ({n}){produced.suffix}"
                n += 1
            shutil.copy2(produced, dest)
            r.outputs = {
                **(r.outputs or {}),
                "express": {
                    "path": str(dest),
                    "job": job.id,
                    "encoder": job.result["steps"]["render"].get("encoder"),
                    "at": datetime.now().isoformat(timespec="seconds"),
                },
            }
            if (r.source or {}).get("autopilot"):
                r.outputs = {**r.outputs, "autopilot": {"stage": "done"}}
            self._publish(r)

    def _sent_to_resolve(self, job: Job) -> None:
        if job.status != "done" or not job.result:
            reel_id = job.params.get("reel_id")
            if job.status == "failed" and reel_id and self._autopilot_of(reel_id):
                self._autopilot_stage(reel_id, "error", (job.error or {}).get("message", "Błąd"))
            return
        with self.db.session() as s:
            r = s.get(Reel, job.params["reel_id"])
            if r is None:
                return
            res = job.result["steps"]["resolve"]
            r.outputs = {
                **(r.outputs or {}),
                "resolve": {**res, "job": job.id, "at": datetime.now().isoformat(timespec="seconds")},
            }
            if (r.source or {}).get("autopilot"):
                r.outputs = {**r.outputs, "autopilot": {"stage": "done"}}
            self._publish(r)
