/** Motion engine: draws reel graphics at any time t, the same way in the preview and the render. */

import { type State, stateAt } from "./presets";
import { chart, coinBadge, image, priceCard } from "./templates/cards";
import { ranking, tierList } from "./templates/lists";
import { callout, drawMark, flash, levelLine, progressBar } from "./templates/marks";
import { breaking } from "./templates/news";
import { taScene } from "./templates/scene";
import { fearGreed } from "./templates/sentiment";
import { counter, pictograms } from "./templates/stats";
import { chartTa } from "./templates/ta";
import { bigNumber, hookTitle, lowerThird, wordStamp } from "./templates/text";
import { broll, split, videoCard } from "./templates/video";
import type { AssetSource, Brand, Ctx2D, Frame, MotionItem, Params, Size, Template } from "./types";
import { DEFAULT_BRAND } from "./types";

export const TEMPLATES: Record<string, Template> = Object.fromEntries(
  [
    priceCard,
    bigNumber,
    chart,
    chartTa,
    taScene,
    fearGreed,
    coinBadge,
    callout,
    drawMark,
    levelLine,
    hookTitle,
    wordStamp,
    lowerThird,
    progressBar,
    flash,
    ranking,
    tierList,
    counter,
    pictograms,
    breaking,
    image,
    videoCard,
    broll,
    split,
  ].map((t) => [t.id, t]),
);
export const TEMPLATE_IDS = Object.keys(TEMPLATES);
/** Templates drawn from a library file: added from the library, not from the template list. */
export const FROM_LIBRARY: readonly string[] = ["image", "chart", "chart_ta", "video_card", "broll", "split"];
/** Templates showing a video clip. Proposed without one (b-roll), they wait for the editor to
 * pick a stock clip by the `query` phrase; they are never rendered empty. */
export const CLIP_TEMPLATES: readonly string[] = ["video_card", "broll", "split"];

export const templateOf = (id: string | undefined | null): Template => TEMPLATES[id ?? ""] ?? image;

export function resolveParams(tpl: Template, params: Record<string, unknown> | null | undefined): Params {
  const out: Params = {};
  for (const spec of tpl.params) {
    const v = params?.[spec.key];
    out[spec.key] = v === undefined || v === null ? spec.default : (v as Params[string]);
  }
  return out;
}

export function brandOf(b: Partial<Brand> | null | undefined): Brand {
  return { ...DEFAULT_BRAND, ...(b ?? {}) };
}

export interface RenderOpts {
  outW: number;
  outH: number;
  /** Canvas pixels per output pixel (preview canvases are smaller than the output). */
  scale?: number;
  brand: Brand;
  assets: AssetSource;
  motionBlur?: boolean;
}

function newCanvas(w: number, h: number): OffscreenCanvas | HTMLCanvasElement {
  if (typeof OffscreenCanvas !== "undefined") return new OffscreenCanvas(w, h);
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

/** Text measuring without a canvas (Node tests): an estimate from the font size. */
function stubCtx(): Ctx2D {
  const stub = {
    font: "16px sans-serif",
    letterSpacing: "0px",
    save() {},
    restore() {},
    measureText(text: string) {
      const size = Number(/(\d+(?:\.\d+)?)px/.exec(stub.font)?.[1] ?? 16);
      return { width: text.length * size * 0.62 };
    },
  };
  return stub as unknown as Ctx2D;
}

let scratch: Ctx2D | null = null;
export function measureCtx(): Ctx2D {
  if (!scratch) {
    const hasCanvas = typeof OffscreenCanvas !== "undefined" || typeof document !== "undefined";
    scratch = hasCanvas ? (newCanvas(8, 8).getContext("2d") as Ctx2D) : stubCtx();
  }
  return scratch;
}

function frameOf(item: MotionItem, tpl: Template, t: number, opts: RenderOpts, px: number, pulse = 0): Frame {
  const dur = item.end_ms - item.start_ms;
  return {
    t,
    dur,
    inMs: 0,
    p: resolveParams(tpl, item.params),
    brand: opts.brand,
    assets: opts.assets,
    assetId: item.asset_id ?? null,
    px,
    animIn: item.anim_in,
    pulse,
  };
}

export interface Layout {
  tpl: Template;
  size: Size; // design units
  unit: number; // output pixels per design unit
  w: number; // content size, output pixels
  h: number;
}

export function layoutOf(item: MotionItem, opts: RenderOpts): Layout {
  const tpl = templateOf(item.template);
  const unit = (item.w * opts.outW) / tpl.designW;
  const size = tpl.size(measureCtx(), frameOf(item, tpl, 0, opts, unit));
  return { tpl, size, unit, w: size.w * unit, h: size.h * unit };
}

/** Static box of a graphic (no animation), as fractions of the output frame. */
export function boxOf(
  item: MotionItem,
  opts: RenderOpts,
): { x0: number; y0: number; x1: number; y1: number } {
  const L = layoutOf(item, opts);
  const hw = L.w / 2 / opts.outW;
  const hh = L.h / 2 / opts.outH;
  return { x0: item.x - hw, y0: item.y - hh, x1: item.x + hw, y1: item.y + hh };
}

const idleOf = (item: MotionItem, tpl: Template) =>
  !item.idle || item.idle === "auto" ? tpl.defaults.idle : item.idle;

export function stateOf(item: MotionItem, L: Layout, t: number): State {
  return stateAt(t, item.end_ms - item.start_ms, item.anim_in, item.anim_out, idleOf(item, L.tpl), L.w, L.h);
}

const layers = new Map<string, OffscreenCanvas | HTMLCanvasElement>();

/** The template's content at time t, drawn into its own canvas (device pixels, with padding). */
function paintLayer(item: MotionItem, L: Layout, t: number, opts: RenderOpts, pulse: number) {
  const k = opts.scale ?? 1;
  const dev = L.unit * k;
  const pad = L.tpl.pad;
  const lw = Math.max(1, Math.ceil((L.size.w + pad * 2) * dev));
  const lh = Math.max(1, Math.ceil((L.size.h + pad * 2) * dev));
  let c = layers.get(item.id);
  if (!c) {
    c = newCanvas(lw, lh);
    layers.set(item.id, c);
    if (layers.size > 64) layers.delete(layers.keys().next().value as string);
  }
  if (c.width !== lw || c.height !== lh) {
    c.width = lw;
    c.height = lh;
  }
  const lc = c.getContext("2d") as Ctx2D;
  lc.setTransform(1, 0, 0, 1, 0, 0);
  lc.clearRect(0, 0, lw, lh);
  lc.setTransform(dev, 0, 0, dev, pad * dev, pad * dev);
  lc.globalAlpha = 1;
  lc.filter = "none";
  L.tpl.draw(lc, frameOf(item, L.tpl, t, opts, dev, pulse), L.size);
  return { canvas: c, contentW: L.size.w * dev, padPx: pad * dev };
}

function composite(
  ctx: Ctx2D,
  item: MotionItem,
  layer: ReturnType<typeof paintLayer>,
  st: State,
  opts: RenderOpts,
  alphaMul: number,
): void {
  const k = opts.scale ?? 1;
  const c = layer.canvas;
  ctx.save();
  ctx.globalAlpha = st.alpha * alphaMul;
  if (st.blur > 0.3) ctx.filter = `blur(${(st.blur * k).toFixed(2)}px)`;
  ctx.translate((item.x * opts.outW + st.dx) * k, (item.y * opts.outH + st.dy) * k);
  ctx.rotate((((item.rotation ?? 0) + st.rot) * Math.PI) / 180);
  ctx.scale(st.scale, st.scale);
  if (st.wipeFrom > 0 || st.wipeTo < 1) {
    const left = -c.width / 2 + layer.padPx;
    const x0 = st.wipeFrom > 0 ? left + layer.contentW * st.wipeFrom : -c.width / 2;
    const x1 = st.wipeTo < 1 ? left + layer.contentW * st.wipeTo : c.width / 2;
    ctx.beginPath();
    ctx.rect(x0, -c.height / 2, Math.max(0, x1 - x0), c.height);
    ctx.clip();
  }
  ctx.drawImage(c as CanvasImageSource, -c.width / 2, -c.height / 2);
  ctx.restore();
}

const SHUTTER_MS = 18;

/** Draw one graphic at reel time ``ms`` onto ``ctx`` (output or preview canvas). */
export function drawItem(ctx: Ctx2D, item: MotionItem, ms: number, opts: RenderOpts): void {
  const t = ms - item.start_ms;
  const dur = item.end_ms - item.start_ms;
  if (t < 0 || t > dur || dur <= 0) return;
  const L = layoutOf(item, opts);
  const st = stateOf(item, L, t);
  if (st.alpha <= 0.002 || st.scale <= 0.005) return;
  const layer = paintLayer(item, L, t, opts, st.pulse);
  if (opts.motionBlur !== false && t > SHUTTER_MS) {
    // Motion blur: faint copies along the path of the last ~half frame when moving fast.
    const prev = stateOf(item, L, t - SHUTTER_MS);
    const k = opts.scale ?? 1;
    const move = Math.hypot(st.dx - prev.dx, st.dy - prev.dy) * k + Math.abs(st.scale - prev.scale) * L.w * k;
    if (move > 3) {
      const n = Math.min(5, Math.ceil(move / 7));
      for (let i = 0; i < n; i++) {
        const u = i / n;
        const gt = t - SHUTTER_MS * (1 - u);
        composite(ctx, item, layer, stateOf(item, L, gt), opts, 0.18 + 0.2 * u);
      }
    }
  }
  composite(ctx, item, layer, st, opts, 1);
}

/** Pixel rectangle (output pixels) that holds every frame of the graphic: the render
 * transfers only this part of each frame. */
export function clipBounds(
  item: MotionItem,
  opts: RenderOpts,
  fps: number,
): { x: number; y: number; w: number; h: number } | null {
  const L = layoutOf(item, opts);
  const dur = item.end_ms - item.start_ms;
  const pad = L.tpl.pad * L.unit;
  const hw = L.w / 2 + pad;
  const hh = L.h / 2 + pad;
  let x0 = Number.POSITIVE_INFINITY;
  let y0 = Number.POSITIVE_INFINITY;
  let x1 = Number.NEGATIVE_INFINITY;
  let y1 = Number.NEGATIVE_INFINITY;
  const frames = Math.max(1, Math.ceil((dur / 1000) * fps));
  for (let i = 0; i <= frames; i++) {
    const t = Math.min(dur, (i * 1000) / fps);
    for (const tt of [t, t - SHUTTER_MS]) {
      if (tt < 0) continue;
      const st = stateOf(item, L, tt);
      if (st.alpha <= 0.002) continue;
      const rot = (((item.rotation ?? 0) + st.rot) * Math.PI) / 180;
      const c = Math.abs(Math.cos(rot));
      const s = Math.abs(Math.sin(rot));
      const ex = (hw * c + hh * s) * st.scale + st.blur * 2;
      const ey = (hw * s + hh * c) * st.scale + st.blur * 2;
      const cx = item.x * opts.outW + st.dx;
      const cy = item.y * opts.outH + st.dy;
      x0 = Math.min(x0, cx - ex);
      x1 = Math.max(x1, cx + ex);
      y0 = Math.min(y0, cy - ey);
      y1 = Math.max(y1, cy + ey);
    }
  }
  if (!Number.isFinite(x0)) return null;
  const X0 = Math.max(0, Math.floor(x0) - 2);
  const Y0 = Math.max(0, Math.floor(y0) - 2);
  const X1 = Math.min(opts.outW, Math.ceil(x1) + 2);
  const Y1 = Math.min(opts.outH, Math.ceil(y1) + 2);
  if (X1 - X0 < 2 || Y1 - Y0 < 2) return null;
  return { x: X0, y: Y0, w: X1 - X0, h: Y1 - Y0 };
}

/** Font faces the brand uses, to load before the first frame. */
export function fontSpecs(brand: Brand): string[] {
  return [900, 800, 700, 600].flatMap((w) => [
    `${w} 40px "${brand.font_display}"`,
    `${w} 40px "${brand.font_body}"`,
  ]);
}

export async function ensureFonts(brand: Brand): Promise<void> {
  if (typeof document === "undefined" || !document.fonts) return;
  await Promise.all(
    fontSpecs(brand).map((f) => document.fonts.load(f, "ĄĘŚĆŻŹŁÓŃ 0123456789$%").catch(() => [])),
  );
}
