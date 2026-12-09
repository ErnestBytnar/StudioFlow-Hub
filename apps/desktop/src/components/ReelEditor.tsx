import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type Asset,
  api,
  type CameraMove,
  type CaptionChunk,
  type CaptionStyle,
  type FxItem,
  fileUrl,
  type GraphicItem,
  type Reel,
  type ReelSpec,
} from "../api/client";
import { t } from "../i18n";
import { cameraFrames } from "../lib/camera";
import { chunkText, editChunkText } from "../lib/captions";
import { stillGaps } from "../lib/dynamics";
import { fxFrames, splitSlides } from "../lib/fx";
import { defaultRegion, slots } from "../lib/geometry";
import { formatMs, parseClockMs } from "../lib/time";
import { type CutMedia, piecesOf, pieceZoom, reelLength, skipTo, toReel, toSource } from "../lib/timemap";
import { CAPTION_PRESETS, EMPHASIS_MODES } from "../motion/captions";
import { CLIENT_LOOKS, type ClientLook } from "../motion/looks";
import { useUi } from "../store";
import { AssistBar } from "./AssistBar";
import { CameraPanel, newCameraMove } from "./CameraPanel";
import { ChangesBar } from "./ChangesBar";
import { DynamicsBar } from "./DynamicsBar";
import { applyRecipe, EffectsPanel, reroll } from "./EffectsPanel";
import { FxPanel, newFxItem } from "./FxPanel";
import { GraphicsOverlay } from "./GraphicsOverlay";
import { fillGraphic, GraphicsPanel, graphicFromAsset } from "./GraphicsPanel";
import { Library } from "./Library";
import { PreviewCanvas } from "./PreviewCanvas";
import { SourceStage } from "./SourceStage";

const FONTS = ["Arial Black", "Impact", "Segoe UI Black", "Bahnschrift", "Montserrat", "Arial", "Verdana"];

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: the control is passed as children
    <label className="flex items-center justify-between gap-3 py-1">
      <span className="text-mid">{label}</span>
      {children}
    </label>
  );
}

type Patch = {
  spec?: ReelSpec;
  captions?: CaptionChunk[];
  graphics?: GraphicItem[];
  camera?: CameraMove[];
  fx?: FxItem[];
};

function useDebouncedSave(reel: Reel) {
  const qc = useQueryClient();
  const timer = useRef<number | undefined>(undefined);
  const pending = useRef<Patch>({});
  const save = useCallback(
    (patch: Patch) => {
      // Merge: spec, captions and graphics edited within the debounce window all get saved.
      pending.current = { ...pending.current, ...patch };
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(async () => {
        const body = pending.current;
        pending.current = {};
        const updated = await api.patchReel(reel.id, body);
        qc.setQueryData<Reel[]>(["reels"], (old = []) => old.map((r) => (r.id === updated.id ? updated : r)));
      }, 400);
    },
    [reel.id, qc],
  );
  return save;
}

function Preparing({ reel }: { reel: Reel }) {
  const { data: jobs = [] } = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const job = jobs.find((j) => j.owner === `reel:${reel.id}` && j.recipe === "reel-prepare");
  const retry = useMutation({ mutationFn: () => api.prepareReel(reel.id) });
  return (
    <div className="mx-auto mt-16 max-w-lg space-y-3 text-center">
      <h2 className="text-lg">{reel.status === "failed" ? t("editor.failed") : t("editor.preparing")}</h2>
      {job && (
        <>
          <div className="h-2 overflow-hidden rounded bg-bg-3">
            <div
              className="h-full bg-accent transition-[width]"
              style={{ width: `${Math.round(job.progress * 100)}%` }}
            />
          </div>
          <p className="text-mid">{String(job.error?.message ?? job.message)}</p>
          <ol className="text-left text-xs text-lo">
            {job.steps.map((s) => (
              <li
                key={String(s.id)}
                className={s.status === "done" ? "text-ok" : s.status === "running" ? "text-accent" : ""}
              >
                {String(s.title)} {s.cached ? `(${t("jobs.cached")})` : ""}
              </li>
            ))}
          </ol>
        </>
      )}
      {reel.status === "failed" && (
        <button type="button" className="btn" onClick={() => retry.mutate()}>
          {t("reels.retry")}
        </button>
      )}
    </div>
  );
}

/** Real time (ISO, UTC) of a source moment: the recording start plus the source position. */
function recordedAt(media: Record<string, unknown> | null | undefined, sourceMs: number): string | undefined {
  const start = typeof media?.recorded_at === "string" ? Date.parse(media.recorded_at) : Number.NaN;
  return Number.isFinite(start) ? new Date(start + sourceMs).toISOString() : undefined;
}

export function ReelEditor({ reel }: { reel: Reel }) {
  if (reel.status !== "ready" || !reel.media || !reel.captions) return <Preparing reel={reel} />;
  return <Editor reel={reel} />;
}

function Editor({ reel }: { reel: Reel }) {
  const qc = useQueryClient();
  const media = reel.media as Record<string, unknown> &
    CutMedia & {
      probe: { width: number; height: number };
    };
  const srcW = media.probe.width;
  const srcH = media.probe.height;
  const [spec, setSpec] = useState<ReelSpec>(reel.spec);
  const [captions, setCaptions] = useState<CaptionChunk[]>(reel.captions ?? []);
  const save = useDebouncedSave(reel);
  const serverCaps = JSON.stringify(reel.captions);
  const lastServerCaps = useRef(serverCaps);
  useEffect(() => {
    // Adopt captions changed on the server (e.g. relayout job), not our own echoes.
    if (serverCaps !== lastServerCaps.current) {
      lastServerCaps.current = serverCaps;
      if (serverCaps !== JSON.stringify(captions)) setCaptions(reel.captions ?? []);
    }
  }, [serverCaps, reel.captions, captions]);

  const [graphics, setGraphics] = useState<GraphicItem[]>(reel.graphics ?? []);
  const serverGfx = JSON.stringify(reel.graphics);
  const lastServerGfx = useRef(serverGfx);
  useEffect(() => {
    // Adopt graphics changed on the server (proposals job), not our own echoes.
    if (serverGfx !== lastServerGfx.current) {
      lastServerGfx.current = serverGfx;
      if (serverGfx !== JSON.stringify(graphics)) setGraphics(reel.graphics ?? []);
    }
  }, [serverGfx, reel.graphics, graphics]);
  const updateGraphics = useCallback(
    (next: GraphicItem[]) => {
      setGraphics(next);
      save({ graphics: next });
    },
    [save],
  );
  const [camera, setCamera] = useState<CameraMove[]>(reel.camera ?? []);
  const serverCam = JSON.stringify(reel.camera);
  const lastServerCam = useRef(serverCam);
  useEffect(() => {
    // Adopt camera moves changed on the server (proposals, cuts), not our own echoes.
    if (serverCam !== lastServerCam.current) {
      lastServerCam.current = serverCam;
      if (serverCam !== JSON.stringify(camera)) setCamera(reel.camera ?? []);
    }
  }, [serverCam, reel.camera, camera]);
  const updateCamera = useCallback(
    (next: CameraMove[]) => {
      setCamera(next);
      save({ camera: next });
    },
    [save],
  );
  const [fx, setFx] = useState<FxItem[]>(reel.fx ?? []);
  const serverFx = JSON.stringify(reel.fx);
  const lastServerFx = useRef(serverFx);
  useEffect(() => {
    // Adopt effects changed on the server (proposals, cuts), not our own echoes.
    if (serverFx !== lastServerFx.current) {
      lastServerFx.current = serverFx;
      if (serverFx !== JSON.stringify(fx)) setFx(reel.fx ?? []);
    }
  }, [serverFx, reel.fx, fx]);
  const updateFx = useCallback(
    (next: FxItem[]) => {
      setFx(next);
      save({ fx: next });
    },
    [save],
  );
  const fps = media.probe.fps ? media.probe.fps.num / media.probe.fps.den : 25;
  const cameraPreview = useMemo(() => cameraFrames(camera, fps), [camera, fps]);
  const fxPreview = useMemo(() => fxFrames([...splitSlides(graphics), ...fx], fps), [graphics, fx, fps]);
  const [selectedGfx, setSelectedGfx] = useState<string | null>(null);
  const [libraryOpen, setLibraryOpen] = useState(false);
  /** A b-roll proposal waiting for its clip: the next library pick fills it. */
  const [fillFor, setFillFor] = useState<{ id: string; query: string } | null>(null);
  const { data: allAssets = [] } = useQuery({ queryKey: ["assets", "all"], queryFn: () => api.assets() });
  const assets = useMemo(() => new Map(allAssets.map((a) => [a.id, a] as [string, Asset])), [allAssets]);

  const updateSpec = useCallback(
    (next: ReelSpec) => {
      setSpec(next);
      save({ spec: next });
    },
    [save],
  );

  // Ensure every slot has a region (first reel of a client). Idempotent.
  useEffect(() => {
    if (spec.layout === "full") return;
    const missing = slots(spec).filter((s) => !spec.regions?.[s.role]);
    if (!missing.length) return;
    const regions = { ...(spec.regions ?? {}) };
    for (const s of missing) regions[s.role] = defaultRegion(s.role, s.w / s.h, srcW, srcH);
    updateSpec({ ...spec, regions });
  }, [spec, srcW, srcH, updateSpec]);

  const updateStyle = (patch: Partial<CaptionStyle>) =>
    updateSpec({ ...spec, style: { ...spec.style, ...patch } });
  const updateCaptions = (next: CaptionChunk[]) => {
    setCaptions(next);
    save({ captions: next });
  };

  // --- playback -------------------------------------------------------------------
  const videoRef = useRef<HTMLVideoElement>(null);
  const imgRef = useRef<HTMLImageElement>(null);
  const [videoOk, setVideoOk] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [clock, setClock] = useState(0);
  // A rough cut plays the kept source pieces back to back (lib/timemap).
  const cutsKey = JSON.stringify([media.in_ms, media.out_ms, media.cuts ?? null]);
  // biome-ignore lint/correctness/useExhaustiveDependencies: recomputed only when the cut changes
  const pieces = useMemo(() => piecesOf(media), [cutsKey]);
  const inMs = pieces[0]?.srcIn ?? media.in_ms;
  const lengthMs = reelLength(pieces);
  const reelTime = useCallback(
    (srcMs: number) => toReel(srcMs, pieces) ?? toReel(skipTo(srcMs, pieces) ?? inMs, pieces) ?? 0,
    [pieces, inMs],
  );
  const timeMs = useCallback(() => {
    const v = videoRef.current;
    return v && videoOk ? reelTime(v.currentTime * 1000) : 0;
  }, [reelTime, videoOk]);
  // Until the video has a decoded frame (or if it cannot play), draw the still frame instead.
  const mediaEl = useCallback(() => {
    const v = videoRef.current;
    return videoOk && v && v.readyState >= 2 ? v : imgRef.current;
  }, [videoOk]);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    // Checked every animation frame while playing: cut-out parts are jumped over on time
    // (timeupdate fires only ~4x a second).
    let raf = 0;
    const tick = () => {
      const to = skipTo(v.currentTime * 1000, pieces, 25);
      if (to !== null) v.currentTime = to / 1000;
      setClock(reelTime(v.currentTime * 1000));
      if (!v.paused) raf = requestAnimationFrame(tick);
    };
    const onPlay = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(tick);
    };
    const onTime = () => setClock(reelTime(v.currentTime * 1000));
    const onMeta = () => {
      v.currentTime = toSource(500, pieces) / 1000;
    };
    v.addEventListener("play", onPlay);
    v.addEventListener("timeupdate", onTime);
    v.addEventListener("loadedmetadata", onMeta);
    return () => {
      cancelAnimationFrame(raf);
      v.removeEventListener("play", onPlay);
      v.removeEventListener("timeupdate", onTime);
      v.removeEventListener("loadedmetadata", onMeta);
    };
  }, [pieces, reelTime]);

  const togglePlay = useCallback(() => {
    const v = videoRef.current;
    if (!v || !videoOk) return;
    if (v.paused) {
      v.play();
      setPlaying(true);
    } else {
      v.pause();
      setPlaying(false);
    }
  }, [videoOk]);

  const seams = useMemo(() => pieces.slice(1).map((p) => p.reelIn), [pieces]);
  const dynamics = useMemo(
    () => stillGaps(lengthMs, seams, graphics, camera, spec.graphics.max_still_ms ?? 3000),
    [lengthMs, seams, graphics, camera, spec.graphics.max_still_ms],
  );
  const rerollNow = useCallback(() => reroll(reel.id, spec), [reel.id, spec]);
  const addFxHere = useCallback(
    () =>
      updateFx([...fx, newFxItem("whip", timeMs(), seams, lengthMs)].sort((a, b) => a.start_ms - b.start_ms)),
    [fx, timeMs, seams, lengthMs, updateFx],
  );
  const addCameraHere = useCallback(
    () =>
      updateCamera([...camera, newCameraMove(timeMs(), lengthMs)].sort((a, b) => a.start_ms - b.start_ms)),
    [camera, timeMs, lengthMs, updateCamera],
  );
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      const typing =
        ["INPUT", "TEXTAREA", "SELECT"].includes(tag) || (e.target as HTMLElement).isContentEditable;
      if (e.code === "Space" && !typing && tag !== "BUTTON") {
        e.preventDefault();
        togglePlay();
      } else if (e.code === "KeyZ" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        addCameraHere();
      } else if (e.code === "KeyT" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        addFxHere();
      } else if (e.code === "KeyR" && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        rerollNow();
      }
    };
    const onRecipe = (e: Event) => applyRecipe(reel.id, spec, (e as CustomEvent<string>).detail, updateSpec);
    window.addEventListener("keydown", onKey);
    window.addEventListener("sf:camera-here", addCameraHere);
    window.addEventListener("sf:fx-here", addFxHere);
    window.addEventListener("sf:reroll", rerollNow);
    window.addEventListener("sf:recipe", onRecipe);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("sf:camera-here", addCameraHere);
      window.removeEventListener("sf:fx-here", addFxHere);
      window.removeEventListener("sf:reroll", rerollNow);
      window.removeEventListener("sf:recipe", onRecipe);
    };
  }, [togglePlay, addCameraHere, addFxHere, rerollNow, reel.id, spec, updateSpec]);

  const seek = (ms: number) => {
    const v = videoRef.current;
    if (v) v.currentTime = toSource(ms, pieces) / 1000;
  };
  // A proposal (assistant, AI): jump to it and select its graphic, ready to drag on the preview.
  const seekRef = useRef(seek);
  seekRef.current = seek;
  const showChange = useCallback((ms: number, graphicId: string | null) => {
    seekRef.current(ms);
    if (graphicId) setSelectedGfx(graphicId);
  }, []);

  // --- actions --------------------------------------------------------------------
  const setReelId = useUi((s) => s.openReel);
  const render = useMutation({
    mutationFn: (target: "express" | "resolve") => api.render(reel.id, target),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const relayout = useMutation({ mutationFn: () => api.relayout(reel.id) });
  const remove = useMutation({
    mutationFn: () => api.deleteReel(reel.id),
    onSuccess: () => setReelId(null),
  });
  const unapproved = captions.filter((c) => !c.approved).length;
  const client = String(reel.source.client ?? "");
  const addGraphic = (asset: Asset) => {
    const target = fillFor ? graphics.find((x) => x.id === fillFor.id) : undefined;
    setFillFor(null);
    setLibraryOpen(false);
    if (target) {
      updateGraphics(graphics.map((x) => (x.id === target.id ? fillGraphic(target, asset) : x)));
      setSelectedGfx(target.id);
      return;
    }
    const g = graphicFromAsset(asset, spec.graphics, clock, lengthMs);
    updateGraphics([...graphics, g].sort((a, b) => a.start_ms - b.start_ms));
    setSelectedGfx(g.id);
  };

  return (
    <div className="flex h-full min-h-0">
      {/* source + preview */}
      <div className="flex min-w-0 flex-1 flex-col gap-3 overflow-auto p-4">
        <div className="flex items-center gap-3">
          <input
            className="field min-w-0 flex-1 text-base"
            defaultValue={reel.title}
            onBlur={(e) => e.target.value !== reel.title && api.patchReel(reel.id, { title: e.target.value })}
          />
          <button
            type="button"
            className="btn text-xs text-mid"
            onClick={() => confirm(t("reels.confirmDelete", { title: reel.title })) && remove.mutate()}
          >
            {t("reels.delete")}
          </button>
        </div>
        <div className="flex shrink-0 gap-4">
          {libraryOpen && (
            <div className="flex h-[75vh] min-w-0 flex-1 flex-col">
              <div className="mb-1 flex items-center justify-between">
                <span className="label">{t("library.title")}</span>
                <button
                  type="button"
                  className="btn text-xs"
                  onClick={() => {
                    setLibraryOpen(false);
                    setFillFor(null);
                  }}
                >
                  {t("editor.closeLibrary")}
                </button>
              </div>
              <Library
                key={fillFor?.id ?? "library"}
                stockQuery={fillFor?.query}
                onPick={addGraphic}
                client={client}
                recordedAt={recordedAt(media, toSource(clock, pieces))}
                recordedKind={String(media?.recorded_kind ?? "")}
              />
            </div>
          )}
          {/* Kept mounted (hidden) while the library is open: the video drives the preview. */}
          <div className={`min-w-0 flex-1 ${libraryOpen ? "hidden" : ""}`}>
            <div className="label mb-1">{t("editor.source")}</div>
            <SourceStage
              spec={spec}
              srcW={srcW}
              srcH={srcH}
              onRegions={(regions) => updateSpec({ ...spec, regions })}
            >
              <img
                ref={imgRef}
                src={fileUrl(reel.id, "frame")}
                alt=""
                className="absolute inset-0 size-full"
              />
              {videoOk && (
                // biome-ignore lint/a11y/useMediaCaption: source preview; captions are drawn in the 9:16 preview
                <video
                  ref={videoRef}
                  src={fileUrl(reel.id, "source")}
                  poster={fileUrl(reel.id, "frame")}
                  className="absolute inset-0 size-full"
                  preload="auto"
                  onError={() => setVideoOk(false)}
                  onPause={() => setPlaying(false)}
                  onPlay={() => setPlaying(true)}
                />
              )}
            </SourceStage>
            <DynamicsBar reelId={reel.id} lengthMs={lengthMs} dynamics={dynamics} onSeek={seek} />
            <AssistBar reel={reel} clockMs={clock} lengthMs={lengthMs} onSeek={seek} />
            <ChangesBar reel={reel} onShow={showChange} />
            {!videoOk && <p className="mt-1 text-xs text-warn">{t("editor.noVideo")}</p>}
            {videoOk && (
              <div className="mt-2 flex items-center gap-3">
                <button type="button" className="btn w-20" onClick={togglePlay} title={t("editor.play")}>
                  {playing ? "❚❚" : "▶"}
                </button>
                <input
                  type="range"
                  min={0}
                  max={lengthMs}
                  value={clock}
                  onChange={(e) => seek(Number(e.target.value))}
                  className="flex-1 accent-[var(--color-accent)]"
                />
                <span className="tc text-mid">
                  {formatMs(clock)} / {formatMs(lengthMs)}
                </span>
              </div>
            )}
            <TrimFields reel={reel} />
            <RoughCut
              reel={reel}
              lengthMs={lengthMs}
              zoom={spec.cut_zoom ?? 1}
              onZoom={(cut_zoom) => updateSpec({ ...spec, cut_zoom })}
              auto={spec.auto_cut ?? "off"}
              onAuto={(auto_cut) => updateSpec({ ...spec, auto_cut })}
              reelAt={reelTime}
              onSeek={(ms) => seek(Math.max(0, ms))}
            />
          </div>
          <div className="flex shrink-0 flex-col items-center">
            <div className="label mb-1 self-start">{t("editor.preview")}</div>
            <GraphicsOverlay
              graphics={graphics}
              brand={spec.brand}
              selectedId={selectedGfx}
              clockMs={clock}
              onSelect={setSelectedGfx}
              onChange={(id, patch) =>
                updateGraphics(graphics.map((g) => (g.id === id ? { ...g, ...patch } : g)))
              }
            >
              <PreviewCanvas
                media={mediaEl}
                spec={spec}
                captions={captions}
                graphics={graphics}
                timeMs={timeMs}
                srcW={srcW}
                srcH={srcH}
                zoomAt={(ms) => pieceZoom(ms, pieces, spec.cut_zoom ?? 1)}
                camera={cameraPreview}
                fx={fxPreview}
                fps={fps}
              />
            </GraphicsOverlay>
          </div>
        </div>
        <Outputs reel={reel} />
      </div>

      {/* inspector */}
      <aside className="w-96 shrink-0 space-y-4 overflow-auto border-l border-line bg-bg-1 p-4">
        <div className="flex gap-2">
          <button
            type="button"
            className="btn btn-primary flex-1"
            disabled={render.isPending}
            onClick={() => render.mutate("express")}
          >
            {t("editor.renderExpress")}
          </button>
          <button
            type="button"
            className="btn flex-1"
            disabled={render.isPending}
            onClick={() => render.mutate("resolve")}
          >
            {t("editor.sendResolve")}
          </button>
        </div>
        {render.error && <p className="text-xs text-err">{(render.error as Error).message}</p>}

        <section>
          <div className="label mb-1">{t("editor.layout")}</div>
          <Field label={t("editor.layout")}>
            <select
              className="field"
              value={spec.layout}
              onChange={(e) => updateSpec({ ...spec, layout: e.target.value as ReelSpec["layout"] })}
            >
              {(["face_chart", "single", "full"] as const).map((l) => (
                <option key={l} value={l}>
                  {t(`editor.layouts.${l}`)}
                </option>
              ))}
            </select>
          </Field>
          {spec.layout === "face_chart" && (
            <>
              <Field label={t("editor.split")}>
                <input
                  type="range"
                  min={0.25}
                  max={0.6}
                  step={0.01}
                  value={spec.split}
                  onChange={(e) => updateSpec({ ...spec, split: Number(e.target.value) })}
                />
              </Field>
              <Field label={t("editor.order")}>
                <select
                  className="field"
                  value={spec.order}
                  onChange={(e) => updateSpec({ ...spec, order: e.target.value as ReelSpec["order"] })}
                >
                  <option value="face_top">{t("editor.orders.face_top")}</option>
                  <option value="chart_top">{t("editor.orders.chart_top")}</option>
                </select>
              </Field>
            </>
          )}
        </section>

        <PictureSound spec={spec} onChange={updateSpec} />

        <EffectsPanel
          reelId={reel.id}
          spec={spec}
          variant={Number(reel.variety?.reroll ?? 0)}
          clockMs={clock}
          onSpec={updateSpec}
        />

        <CameraPanel
          reelId={reel.id}
          camera={camera}
          clockMs={clock}
          lengthMs={lengthMs}
          onChange={updateCamera}
          onSeek={seek}
        />

        <FxPanel
          fx={fx}
          seams={seams}
          clockMs={clock}
          lengthMs={lengthMs}
          onChange={updateFx}
          onSeek={seek}
        />

        <GraphicsPanel
          reelId={reel.id}
          graphics={graphics}
          assets={assets}
          selectedId={selectedGfx}
          clockMs={clock}
          lengthMs={lengthMs}
          defaults={spec.graphics}
          brand={spec.brand}
          onBrand={(b) => updateSpec({ ...spec, brand: b })}
          onSelect={(id, at) => {
            setSelectedGfx(id);
            if (at !== undefined) seek(at);
          }}
          onChange={updateGraphics}
          onOpenLibrary={() => setLibraryOpen(true)}
          onFindBroll={(id, query) => {
            setFillFor({ id, query });
            setLibraryOpen(true);
          }}
          onDefaults={(d) => updateSpec({ ...spec, graphics: d })}
        />

        <StylePanel
          style={spec.style}
          onChange={updateStyle}
          onRelayout={() => relayout.mutate()}
          onLook={async (look) => {
            // Caption style + brand together; then re-split the captions for the new style.
            const next = {
              ...spec,
              style: { ...spec.style, ...look.style } as CaptionStyle,
              brand: { ...spec.brand, ...look.brand } as ReelSpec["brand"],
            };
            updateSpec(next);
            await api.patchReel(reel.id, { spec: next });
            relayout.mutate();
          }}
        />

        <section>
          <div className="mb-1 flex items-center justify-between">
            <span className="label">{t("editor.captions")}</span>
            {unapproved > 0 && (
              <button
                type="button"
                className="text-xs text-ai hover:underline"
                onClick={() => updateCaptions(captions.map((c) => ({ ...c, approved: true })))}
              >
                ✓ {unapproved}
              </button>
            )}
          </div>
          {unapproved > 0 && <p className="mb-2 text-xs text-ai">{t("editor.aiNote")}</p>}
          <div className="space-y-1">
            {captions.map((c, i) => (
              <div key={c.id} className="flex items-center gap-2">
                <button
                  type="button"
                  className="tc w-12 shrink-0 text-left text-xs text-lo hover:text-accent"
                  onClick={() => seek(c.start_ms)}
                >
                  {formatMs(c.start_ms)}
                </button>
                <input
                  className={`field min-w-0 flex-1 py-1 ${c.approved ? "" : "text-ai"}`}
                  value={chunkText(c)}
                  onFocus={() => seek(c.start_ms)}
                  onChange={(e) => {
                    const next = [...captions];
                    next[i] = { ...editChunkText(c, e.target.value), approved: true };
                    updateCaptions(next);
                  }}
                />
                <button
                  type="button"
                  title={t("editor.deleteChunk")}
                  className="text-lo hover:text-err"
                  onClick={() => updateCaptions(captions.filter((x) => x.id !== c.id))}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        </section>

        <SaveFormat reel={reel} spec={spec} />
      </aside>
    </div>
  );
}

const LOUDNESS = [-14, -16, -12] as const;

/** Camera colour (S-Log3 -> Rec.709) and loudness: part of the client's format. */
function PictureSound({ spec, onChange }: { spec: ReelSpec; onChange: (s: ReelSpec) => void }) {
  const color = spec.color ?? { input: "rec709", exposure: 0 };
  const audio = spec.audio ?? { loudness: -14, voice: false };
  const slog = color.input === "slog3";
  return (
    <section>
      <div className="label mb-1">{t("editor.picture.title")}</div>
      <Field label={t("editor.picture.input")}>
        <select
          className="field w-44"
          title={t("editor.picture.inputHint")}
          value={color.input}
          onChange={(e) =>
            onChange({ ...spec, color: { ...color, input: e.target.value as "rec709" | "slog3" } })
          }
        >
          <option value="rec709">{t("editor.picture.rec709")}</option>
          <option value="slog3">{t("editor.picture.slog3")}</option>
        </select>
      </Field>
      {slog && (
        <Field label={t("editor.picture.exposure", { ev: (color.exposure ?? 0).toFixed(1) })}>
          <input
            type="range"
            className="w-44"
            min={-2}
            max={2}
            step={0.1}
            title={t("editor.picture.exposureHint")}
            value={color.exposure ?? 0}
            onDoubleClick={() => onChange({ ...spec, color: { ...color, exposure: 0 } })}
            onChange={(e) => onChange({ ...spec, color: { ...color, exposure: Number(e.target.value) } })}
          />
        </Field>
      )}
      <Field label={t("editor.picture.loudness")}>
        <select
          className="field w-44"
          title={t("editor.picture.loudnessHint")}
          value={audio.loudness == null ? "off" : String(audio.loudness)}
          onChange={(e) =>
            onChange({
              ...spec,
              audio: { ...audio, loudness: e.target.value === "off" ? null : Number(e.target.value) },
            })
          }
        >
          {LOUDNESS.map((v) => (
            <option key={v} value={String(v)}>
              {t("editor.picture.lufs", { value: String(v).replace("-", "−") })}
            </option>
          ))}
          <option value="off">{t("editor.picture.loudnessOff")}</option>
        </select>
      </Field>
      <label className="flex items-center gap-2 py-1 text-mid" title={t("editor.picture.voiceHint")}>
        <input
          type="checkbox"
          checked={audio.voice ?? false}
          onChange={(e) => onChange({ ...spec, audio: { ...audio, voice: e.target.checked } })}
        />
        {t("editor.picture.voice")}
      </label>
    </section>
  );
}

function StylePanel({
  style,
  onChange,
  onRelayout,
  onLook,
}: {
  style: CaptionStyle;
  onChange: (p: Partial<CaptionStyle>) => void;
  onRelayout: () => void;
  onLook: (look: ClientLook) => void;
}) {
  const classic = (style.preset ?? "classic") === "classic";
  return (
    <section>
      <div className="label mb-1">{t("editor.style")}</div>
      <div className="mb-2">
        <span className="label">{t("captions.looks")}</span>
        <div className="mt-1 flex flex-wrap gap-1">
          {CLIENT_LOOKS.map((l) => (
            <button
              key={l.id}
              type="button"
              className="btn px-2 py-1 text-xs"
              title={t("captions.lookHint")}
              onClick={() => onLook(l)}
            >
              <span
                className="mr-1 inline-block h-2 w-2 rounded-full"
                style={{ background: l.style.highlight ?? "#fff" }}
              />
              {t(`captions.lookNames.${l.id}`)}
            </button>
          ))}
        </div>
      </div>
      <Field label={t("captions.preset")}>
        <select
          className="field w-44"
          value={style.preset ?? "classic"}
          onChange={(e) => onChange({ preset: e.target.value as CaptionStyle["preset"] })}
        >
          {CAPTION_PRESETS.map((p) => (
            <option key={p} value={p}>
              {t(`captions.presets.${p}`)}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t("captions.emphasis")}>
        <select
          className="field w-44"
          title={t("captions.emphasisHint")}
          value={style.emphasis ?? "auto"}
          onChange={(e) => onChange({ emphasis: e.target.value as CaptionStyle["emphasis"] })}
        >
          {EMPHASIS_MODES.map((m) => (
            <option key={m} value={m}>
              {t(`captions.emphasisModes.${m}`)}
            </option>
          ))}
        </select>
      </Field>
      {classic && (
        <>
          <Field label={t("editor.font")}>
            <input
              className="field w-44"
              list="sf-fonts"
              value={style.font}
              onChange={(e) => onChange({ font: e.target.value })}
            />
            <datalist id="sf-fonts">
              {FONTS.map((f) => (
                <option key={f} value={f} />
              ))}
            </datalist>
          </Field>
          <Field label={t("editor.animation")}>
            <select
              className="field w-44"
              value={style.animation}
              onChange={(e) => onChange({ animation: e.target.value as CaptionStyle["animation"] })}
            >
              {(["pop_highlight", "highlight", "pop", "reveal", "none"] as const).map((a) => (
                <option key={a} value={a}>
                  {t(`editor.animations.${a}`)}
                </option>
              ))}
            </select>
          </Field>
        </>
      )}
      <Field label={t("editor.size")}>
        <input
          type="range"
          min={40}
          max={140}
          value={style.size}
          onChange={(e) => onChange({ size: Number(e.target.value) })}
        />
      </Field>
      <Field label={t("editor.position")}>
        <input
          type="range"
          min={0.1}
          max={0.9}
          step={0.01}
          value={style.position}
          onChange={(e) => onChange({ position: Number(e.target.value) })}
        />
      </Field>
      <Field label={t("editor.color")}>
        <input type="color" value={style.color} onChange={(e) => onChange({ color: e.target.value })} />
      </Field>
      <Field label={classic ? t("editor.highlight") : t("captions.keyColor")}>
        <input
          type="color"
          value={style.highlight}
          onChange={(e) => onChange({ highlight: e.target.value })}
        />
      </Field>
      {classic && (
        <>
          <Field label={t("editor.outline")}>
            <input
              type="range"
              min={0}
              max={16}
              value={style.outline}
              onChange={(e) => onChange({ outline: Number(e.target.value) })}
            />
          </Field>
          <Field label={t("editor.uppercase")}>
            <input
              type="checkbox"
              checked={style.uppercase}
              onChange={(e) => onChange({ uppercase: e.target.checked })}
            />
          </Field>
        </>
      )}
      <Field label={t("editor.punctuation")}>
        <input
          type="checkbox"
          checked={style.punctuation}
          onChange={(e) => onChange({ punctuation: e.target.checked })}
        />
      </Field>
      <div className="mt-1 flex items-end gap-2">
        <label className="flex-1">
          <span className="label">{t("editor.maxWords")}</span>
          <input
            type="number"
            min={1}
            max={12}
            className="field w-full"
            value={style.max_words}
            onChange={(e) => onChange({ max_words: Number(e.target.value) })}
          />
        </label>
        <label className="flex-1">
          <span className="label">{t("editor.maxChars")}</span>
          <input
            type="number"
            min={4}
            max={60}
            className="field w-full"
            value={style.max_chars}
            onChange={(e) => onChange({ max_chars: Number(e.target.value) })}
          />
        </label>
        <label className="flex-1">
          <span className="label">{t("editor.lines")}</span>
          <select
            className="field w-full"
            value={style.lines}
            onChange={(e) => onChange({ lines: Number(e.target.value) })}
          >
            <option value={1}>1</option>
            <option value={2}>2</option>
          </select>
        </label>
      </div>
      <button
        type="button"
        className="btn mt-2 w-full text-xs"
        title={t("editor.relayoutHint")}
        onClick={onRelayout}
      >
        {t("editor.relayout")}
      </button>
      {!classic && <p className="mt-1 text-xs text-fg-2">{t("captions.starHint")}</p>}
    </section>
  );
}

function TrimFields({ reel }: { reel: Reel }) {
  const media = reel.media as { in_ms: number; out_ms: number };
  const [err, setErr] = useState("");
  const commit = (which: "in_ms" | "out_ms", text: string) => {
    const ms = parseClockMs(text);
    if (ms === null) return setErr(t("reels.timeHint"));
    setErr("");
    if (ms !== media[which]) api.patchReel(reel.id, { [which]: ms }).catch((e: Error) => setErr(e.message));
  };
  return (
    <div className="mt-3 flex items-center gap-2 text-xs">
      <span className="label">{t("editor.trim")}</span>
      <input
        key={`i${media.in_ms}`}
        className="field tc w-24 py-1"
        defaultValue={formatMs(media.in_ms)}
        onBlur={(e) => commit("in_ms", e.target.value)}
      />
      <span className="text-lo">–</span>
      <input
        key={`o${media.out_ms}`}
        className="field tc w-24 py-1"
        defaultValue={formatMs(media.out_ms)}
        onBlur={(e) => commit("out_ms", e.target.value)}
      />
      {err && <span className="text-err">{err}</span>}
    </div>
  );
}

/** Rough cut of raw footage (ADR 0006): pauses, fillers and retakes cut without AI. */
interface CutItem {
  start_ms: number;
  end_ms: number;
  reason: "silence" | "filler" | "retake";
  text: string;
}

/** What the rough cut removed (AI colour: a machine decision), worth a look: retakes, fillers
 * and pauses over a second. A click shows the place in the preview; "Przywróć" puts it back. */
function CutReview({
  reel,
  items,
  reelAt,
  onSeek,
}: {
  reel: Reel;
  items: CutItem[];
  reelAt: (srcMs: number) => number;
  onSeek: (reelMs: number) => void;
}) {
  const shown = useMemo(
    () => items.filter((x) => x.reason !== "silence" || x.end_ms - x.start_ms >= 1000),
    [items],
  );
  const parent = useRef<HTMLDivElement>(null);
  const virt = useVirtualizer({
    count: shown.length,
    getScrollElement: () => parent.current,
    estimateSize: () => 30,
  });
  const restore = useMutation({
    mutationFn: (x: CutItem) => api.restoreCut(reel.id, x.start_ms, x.end_ms),
  });
  if (!shown.length) return null;
  return (
    <div className="mt-2 w-full">
      <div className="label mb-1">{t("editor.roughCut.review", { count: String(shown.length) })}</div>
      <div ref={parent} className="max-h-56 overflow-auto rounded border border-line bg-bg-1">
        <div className="relative w-full" style={{ height: virt.getTotalSize() }}>
          {virt.getVirtualItems().map((row) => {
            const x = shown[row.index];
            const at = reelAt(x.start_ms);
            return (
              <div
                key={`${x.start_ms}-${x.reason}`}
                className="absolute inset-x-0 flex items-center gap-2 px-2 text-xs"
                style={{ top: row.start, height: row.size }}
              >
                <span className="tc w-14 shrink-0 text-lo">{formatMs(at)}</span>
                <button
                  type="button"
                  className="min-w-0 flex-1 truncate text-left text-ai"
                  title={t("editor.roughCut.seekHint")}
                  onClick={() => onSeek(at - 1000)}
                >
                  <span className="mr-2 text-lo">{t(`editor.roughCut.reasons.${x.reason}`)}</span>
                  <span className="line-through">{x.text || formatMs(x.end_ms - x.start_ms)}</span>
                </button>
                <button
                  type="button"
                  className="btn shrink-0 px-2 py-0.5 text-xs"
                  disabled={restore.isPending}
                  onClick={() => restore.mutate(x)}
                >
                  {t("editor.roughCut.restore")}
                </button>
              </div>
            );
          })}
        </div>
      </div>
      {restore.error && <p className="mt-1 text-xs text-err">{(restore.error as Error).message}</p>}
    </div>
  );
}

type AutoCut = "off" | "pauses" | "all";

function RoughCut({
  reel,
  lengthMs,
  zoom,
  onZoom,
  auto,
  onAuto,
  reelAt,
  onSeek,
}: {
  reel: Reel;
  lengthMs: number;
  zoom: number;
  onZoom: (zoom: number) => void;
  auto: AutoCut;
  onAuto: (auto: AutoCut) => void;
  reelAt: (srcMs: number) => number;
  onSeek: (reelMs: number) => void;
}) {
  const qc = useQueryClient();
  const media = reel.media as unknown as CutMedia & { cut_removed?: CutItem[] };
  const cut = useMutation({
    mutationFn: () => api.roughCut(reel.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });
  const clear = useMutation({ mutationFn: () => api.clearRoughCut(reel.id) });
  const cuts = media.cuts ?? [];
  const removed = media.cut_removed ?? [];
  const count = (reason: string) => removed.filter((r) => r.reason === reason).length;
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
      {cuts.length ? (
        <>
          <span className="text-ai">
            {t("editor.roughCut.done", {
              saved: formatMs(media.out_ms - media.in_ms - lengthMs),
              parts: String(cuts.length),
              retakes: String(count("retake")),
              fillers: String(count("filler")),
            })}
          </span>
          <label className="flex items-center gap-1" title={t("editor.roughCut.zoomHint")}>
            <span className="text-mid">{t("editor.roughCut.zoom")}</span>
            <select className="field py-1" value={zoom} onChange={(e) => onZoom(Number(e.target.value))}>
              {[1, 1.1, 1.15, 1.2, 1.3].map((z) => (
                <option key={z} value={z}>
                  {z === 1 ? t("editor.roughCut.noZoom") : `${Math.round(z * 100)}%`}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="btn py-1 text-xs"
            disabled={clear.isPending}
            onClick={() => clear.mutate()}
            title={t("editor.roughCut.clearHint")}
          >
            {t("editor.roughCut.clear")}
          </button>
        </>
      ) : (
        <button
          type="button"
          className="btn py-1 text-xs"
          disabled={cut.isPending}
          onClick={() => cut.mutate()}
          title={t("editor.roughCut.hint")}
        >
          {t("editor.roughCut.run")}
        </button>
      )}
      <label className="flex items-center gap-1" title={t("editor.roughCut.autoHint")}>
        <span className="text-mid">{t("editor.roughCut.auto")}</span>
        <select className="field py-1" value={auto} onChange={(e) => onAuto(e.target.value as AutoCut)}>
          {(["off", "pauses", "all"] as const).map((v) => (
            <option key={v} value={v}>
              {t(`editor.roughCut.autoModes.${v}`)}
            </option>
          ))}
        </select>
      </label>
      {(cut.error || clear.error) && (
        <span className="text-err">{((cut.error || clear.error) as Error).message}</span>
      )}
      {cuts.length > 0 && <CutReview reel={reel} items={removed} reelAt={reelAt} onSeek={onSeek} />}
    </div>
  );
}

function Outputs({ reel }: { reel: Reel }) {
  const express = reel.outputs.express as { path: string; at: string; encoder: string } | undefined;
  const resolve = reel.outputs.resolve as { timeline: string; warnings?: string[] } | undefined;
  if (!express && !resolve) return null;
  return (
    <div className="space-y-1 rounded border border-line bg-bg-1 p-3">
      {express && (
        <div className="flex items-center gap-3">
          <span className="label">{t("editor.output")}</span>
          <span className="min-w-0 flex-1 truncate text-mid" title={express.path}>
            {express.path}
          </span>
          <a
            className="btn text-xs"
            href={fileUrl(reel.id, "output", express.at)}
            target="_blank"
            rel="noreferrer"
          >
            {t("editor.open")}
          </a>
          <button type="button" className="btn text-xs" onClick={() => api.reveal(reel.id)}>
            {t("editor.reveal")}
          </button>
        </div>
      )}
      {resolve && (
        <div className="text-ok">
          {t("editor.resolveDone", { name: resolve.timeline })}
          {resolve.warnings?.length ? (
            <span className="ml-2 text-warn">({resolve.warnings.join(", ")})</span>
          ) : null}
        </div>
      )}
    </div>
  );
}

function SaveFormat({ reel, spec }: { reel: Reel; spec: ReelSpec }) {
  const qc = useQueryClient();
  const { data: formats = [] } = useQuery({ queryKey: ["formats"], queryFn: api.formats });
  const current = useMemo(() => formats.find((f) => f.id === reel.format_id), [formats, reel.format_id]);
  const [client, setClient] = useState((reel.source.client as string) || "");
  const [name, setName] = useState("Rolka z VOD");
  const [done, setDone] = useState(false);
  const mutate = useMutation({
    mutationFn: () =>
      current
        ? api.updateFormat(current.id, { client: current.client, name: current.name, spec })
        : api.createFormat({ client, name, spec }),
    onSuccess: () => {
      setDone(true);
      qc.invalidateQueries({ queryKey: ["formats"] });
    },
  });
  return (
    <section className="border-t border-line pt-3">
      {current ? (
        <div className="text-xs text-mid">
          {current.client} – {current.name}
        </div>
      ) : (
        <div className="flex gap-2">
          <input
            className="field min-w-0 flex-1"
            placeholder={t("editor.client")}
            value={client}
            onChange={(e) => setClient(e.target.value)}
          />
          <input
            className="field min-w-0 flex-1"
            placeholder={t("editor.formatName")}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
      )}
      <button
        type="button"
        className="btn mt-2 w-full"
        disabled={!current && (!client.trim() || !name.trim())}
        onClick={() => mutate.mutate()}
      >
        {current ? t("editor.updateFormat") : t("editor.saveFormat")}
      </button>
      {done && <p className="mt-1 text-xs text-ok">{t("editor.saved")}</p>}
    </section>
  );
}
