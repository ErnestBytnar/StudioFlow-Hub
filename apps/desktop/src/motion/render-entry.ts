/** Render page for plugin sf.motion (headless Edge): the same engine as the preview, driven
 * frame by frame. Only the part of the frame a graphic can cover is sent back (PNG, base64).
 * An item with template "captions" is the reel's caption layer (params: chunks, style). */

import "./fonts";
import { type CapChunk, type CapStyle, captionBounds, captionFontSpecs, drawCaptions } from "./captions";
import { brandOf, clipBounds, drawItem, ensureFonts } from "./engine";
import type { AssetRole, AssetSource, Brand, ImageLike, MotionItem } from "./types";

interface Job {
  items: MotionItem[];
  brand: Partial<Brand>;
  outW: number;
  outH: number;
  fps: number;
  /** asset id -> role -> URL (served by the plugin). */
  assets: Record<string, Partial<Record<AssetRole | "data", string>>>;
  /** Library clips: asset id -> frames extracted by the plugin at the reel's frame rate. */
  videos?: Record<string, VideoFrames>;
}

interface VideoFrames {
  /** URL prefix; frame k is ``${base}${k:05d}.jpg``. */
  base: string;
  /** Clip time of frame 0 and the clip's length, ms (clip times loop over the length). */
  first_ms: number;
  length_ms: number;
  fps: number;
  count: number;
}

interface Bounds {
  x: number;
  y: number;
  w: number;
  h: number;
}

const images = new Map<string, ImageLike>();
const data = new Map<string, unknown>();
const videos = new Map<string, VideoFrames>();
/** Decoded clip frames, least recently used first (a few seconds of frames stay decoded). */
const clipFrames = new Map<string, ImageLike>();
const CLIP_CACHE = 240;
/** Frames the last draw asked for and did not have yet: loaded, then the frame is drawn again. */
const missing = new Map<string, string>();

function videoFrame(id: string, ms: number): ImageLike | null {
  const v = videos.get(id);
  if (!v || v.count <= 0) return null;
  const m = v.length_ms > 0 ? ms % v.length_ms : ms;
  const k = Math.max(0, Math.min(v.count - 1, Math.round(((m - v.first_ms) * v.fps) / 1000)));
  const key = `${id}/${k}`;
  const im = clipFrames.get(key);
  if (im) {
    clipFrames.delete(key);
    clipFrames.set(key, im);
    return im;
  }
  missing.set(key, `${v.base}${String(k).padStart(5, "0")}.jpg`);
  return null;
}

async function loadMissing(): Promise<void> {
  const want = [...missing.entries()];
  missing.clear();
  await Promise.all(
    want.map(([key, url]) => loadImage(url).then((im) => void (im && clipFrames.set(key, im)))),
  );
  while (clipFrames.size > CLIP_CACHE) clipFrames.delete(clipFrames.keys().next().value as string);
}

const source: AssetSource = {
  image: (id, role) => images.get(`${id}/${role}`) ?? null,
  data: (id) => data.get(id) ?? null,
  video: videoFrame,
};

let job: Job | null = null;
let brand: Brand = brandOf(null);
let bounds: (Bounds | null)[] = [];
const canvas = document.createElement("canvas");
const ctx = canvas.getContext("2d", { willReadFrequently: true }) as CanvasRenderingContext2D;

async function loadImage(url: string): Promise<ImageLike | null> {
  const im = new Image();
  im.decoding = "sync";
  im.src = url;
  try {
    await im.decode();
  } catch {
    return null;
  }
  return { width: im.naturalWidth, height: im.naturalHeight, source: im };
}

async function load(j: Job): Promise<{ bounds: (Bounds | null)[] }> {
  job = j;
  brand = brandOf(j.brand);
  canvas.width = j.outW;
  canvas.height = j.outH;
  videos.clear();
  clipFrames.clear();
  for (const [id, v] of Object.entries(j.videos ?? {})) videos.set(id, v);
  const waits: Promise<void>[] = [ensureFonts(brand)];
  for (const [id, roles] of Object.entries(j.assets)) {
    for (const [role, url] of Object.entries(roles)) {
      if (!url) continue;
      if (role === "data") {
        waits.push(
          fetch(url)
            .then((r) => r.json())
            .then((d) => void data.set(id, d))
            .catch(() => undefined),
        );
      } else {
        waits.push(loadImage(url).then((im) => void (im && images.set(`${id}/${role}`, im))));
      }
    }
  }
  for (const it of j.items) {
    const cap = captionsOf(it);
    if (cap && document.fonts) {
      for (const f of captionFontSpecs(cap.style)) {
        waits.push(
          document.fonts.load(f, "ĄĘŚĆŻŹŁÓŃąęśćżźłóń 0123456789").then(
            () => undefined,
            () => undefined,
          ),
        );
      }
    }
  }
  await Promise.all(waits);
  bounds = j.items.map((it) => {
    const cap = captionsOf(it);
    return cap ? captionBounds(cap.chunks, cap.style) : clipBounds(it, opts(), j.fps);
  });
  return { bounds };
}

function captionsOf(it: MotionItem): { chunks: CapChunk[]; style: CapStyle } | null {
  if (it.template !== "captions" || !it.params) return null;
  return { chunks: (it.params.chunks ?? []) as CapChunk[], style: it.params.style as CapStyle };
}

const opts = () => ({
  outW: job?.outW ?? 1080,
  outH: job?.outH ?? 1920,
  brand,
  assets: source,
  motionBlur: true,
});

/** A copy of the graphic's area encoded as PNG, base64. ``toBlob`` copies the pixels right away
 * and encodes off the main thread, so several frames are encoded in parallel (callers await the
 * promises later). Transparent pixels compress to almost nothing; FFmpeg decodes the PNG stream. */
function pngBase64(b: Bounds): Promise<string> {
  const crop = document.createElement("canvas");
  crop.width = b.w;
  crop.height = b.h;
  (crop.getContext("2d") as CanvasRenderingContext2D).drawImage(canvas, b.x, b.y, b.w, b.h, 0, 0, b.w, b.h);
  return new Promise<Blob>((resolve, reject) =>
    crop.toBlob((x) => (x ? resolve(x) : reject(new Error("PNG"))), "image/png"),
  ).then(
    (blob) =>
      new Promise<string>((resolve, reject) => {
        const r = new FileReader();
        r.onload = () => resolve(String(r.result).slice(String(r.result).indexOf(",") + 1));
        r.onerror = () => reject(r.error);
        r.readAsDataURL(blob);
      }),
  );
}

function same(a: Uint8ClampedArray, b: Uint8ClampedArray): boolean {
  if (a.length !== b.length) return false;
  const x = new Uint32Array(a.buffer, a.byteOffset, a.length >> 2);
  const y = new Uint32Array(b.buffer, b.byteOffset, b.length >> 2);
  for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return false;
  return true;
}

let last: { index: number; pixels: Uint8ClampedArray } | null = null;
/** Time spent per stage (ms), logged by the plugin: draw, read pixels, encode. */
const stats = { draw: 0, read: 0, encode: 0, frames: 0, held: 0 };

/** PNG of item ``index`` at reel times ``times`` (ms), cropped to its bounds, base64.
 * "=" = identical to the previous frame (a graphic holding still costs nothing). */
async function frames(index: number, times: number[]): Promise<string[]> {
  if (!job) throw new Error("load() first");
  const item = job.items[index];
  const cap = captionsOf(item);
  const b = bounds[index];
  if (!b) return times.map(() => "");
  const out: (string | Promise<string>)[] = [];
  const paint = () => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(b.x, b.y, b.w, b.h);
    if (cap) drawCaptions(ctx, cap.chunks, ms0, cap.style);
    else drawItem(ctx, item, ms0, opts());
  };
  let ms0 = 0;
  for (const ms of times) {
    const t0 = performance.now();
    ms0 = ms;
    paint();
    if (missing.size > 0) {
      // A clip frame was not decoded yet: load it and draw the frame again.
      await loadMissing();
      paint();
    }
    const t1 = performance.now();
    const px = ctx.getImageData(b.x, b.y, b.w, b.h).data;
    stats.draw += t1 - t0;
    stats.read += performance.now() - t1;
    stats.frames += 1;
    if (last && last.index === index && same(px, last.pixels)) {
      stats.held += 1;
      out.push("=");
      continue;
    }
    last = { index, pixels: px };
    out.push(pngBase64(b));
  }
  const t2 = performance.now();
  const done = await Promise.all(out); // encoding runs in parallel; this is the time left waiting
  stats.encode += performance.now() - t2;
  return done;
}

declare global {
  interface Window {
    sfMotion: { ready: boolean; load: typeof load; frames: typeof frames; stats: typeof stats };
  }
}

window.sfMotion = { ready: true, load, frames, stats };
