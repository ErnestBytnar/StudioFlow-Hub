import { useEffect, useRef } from "react";
import type { Asset, CaptionChunk, CaptionStyle, GraphicItem, ReelSpec } from "../api/client";
import { animState } from "../lib/anim";
import { assetImage } from "../lib/assetImages";
import { activeChunk, activeWordIndex, displayWord } from "../lib/captions";
import { fitCrop, slots } from "../lib/geometry";

const SINGLE = new Set(["a", "i", "o", "u", "w", "z"]);

function splitLines(words: string[], lines: number): number[][] {
  const n = words.length;
  if (lines < 2 || n < 2) return [words.map((_, i) => i)];
  let best = -1;
  let bestCost = Number.POSITIVE_INFINITY;
  for (let k = 1; k < n; k++) {
    if (SINGLE.has(words[k - 1].toLowerCase())) continue;
    const a = words.slice(0, k).join(" ").length;
    const b = words.slice(k).join(" ").length;
    if (Math.abs(a - b) < bestCost) {
      bestCost = Math.abs(a - b);
      best = k;
    }
  }
  if (best < 0) return [words.map((_, i) => i)];
  return [Array.from({ length: best }, (_, i) => i), Array.from({ length: n - best }, (_, i) => best + i)];
}

function popScale(elapsed: number): number {
  if (elapsed < 80) return 0.7 + 0.38 * (elapsed / 80);
  if (elapsed < 150) return 1.08 - 0.08 * ((elapsed - 80) / 70);
  return 1;
}

function drawCaptions(
  ctx: CanvasRenderingContext2D,
  chunk: CaptionChunk,
  ms: number,
  st: CaptionStyle,
  k: number,
) {
  const words = chunk.words.map((w) => displayWord(w.text, st));
  if (!words.length) return;
  const anim = st.animation;
  const perWord = anim === "highlight" || anim === "pop_highlight" || anim === "reveal";
  const active = perWord ? activeWordIndex(chunk, ms) : -1;
  const pop = anim === "pop" || anim === "pop_highlight" ? popScale(ms - chunk.start_ms) : 1;
  const size = st.size * k;
  const font = (s: number) => `bold ${s}px "${st.font}", "Arial Black", sans-serif`;
  const lines = splitLines(words, st.lines);
  const lineH = size * 1.15;
  const cx = 540 * k;
  const cy0 = 1920 * st.position * k - ((lines.length - 1) * lineH) / 2;
  ctx.lineJoin = "round";
  ctx.textBaseline = "middle";
  lines.forEach((idxs, li) => {
    const scales = idxs.map((i) => (i === active && anim !== "reveal" ? 1.12 : 1) * pop);
    ctx.font = font(size);
    const space = ctx.measureText(" ").width;
    const widths = idxs.map((i, j) => {
      ctx.font = font(size * scales[j]);
      return ctx.measureText(words[i]).width;
    });
    const total = widths.reduce((a, b) => a + b, 0) + space * (idxs.length - 1);
    let x = cx - total / 2;
    const y = cy0 + li * lineH;
    idxs.forEach((i, j) => {
      const hidden = anim === "reveal" && i > active;
      ctx.font = font(size * scales[j]);
      if (!hidden) {
        if (st.outline > 0) {
          ctx.lineWidth = st.outline * 2 * k;
          ctx.strokeStyle = st.outline_color;
          ctx.strokeText(words[i], x, y);
        }
        ctx.fillStyle = i === active && anim !== "reveal" ? st.highlight : st.color;
        ctx.fillText(words[i], x, y);
      }
      x += widths[j] + space;
    });
  });
}

/** Height of a graphic as a fraction of the output height (from its picture's aspect). */
export function graphicHeight(g: GraphicItem, asset: Asset | undefined, outW = 1080, outH = 1920): number {
  if (!asset?.width) return g.w * 0.5;
  return (g.w * outW * (asset.height / asset.width)) / outH;
}

function drawGraphics(
  ctx: CanvasRenderingContext2D,
  graphics: GraphicItem[],
  assets: Map<string, Asset>,
  ms: number,
  k: number,
) {
  for (const g of graphics) {
    if (ms < g.start_ms || ms >= g.end_ms) continue;
    const a = assets.get(g.asset_id);
    if (!a) continue;
    const chart = a.layers.includes("reveal");
    const base = assetImage(a.id, chart ? "base" : "main");
    if (!base) continue;
    const st = animState(ms - g.start_ms, g.end_ms - g.start_ms, g.anim_in, g.anim_out);
    if (st.alpha <= 0.001 || st.scale <= 0.01) continue;
    const w = g.w * 1080 * k * st.scale;
    const h = (w * base.naturalHeight) / base.naturalWidth;
    const x = (g.x + st.dx) * 1080 * k - w / 2;
    const y = (g.y + st.dy) * 1920 * k - h / 2;
    ctx.globalAlpha = st.alpha;
    ctx.drawImage(base, x, y, w, h);
    const rev = chart ? assetImage(a.id, "reveal") : null;
    if (rev && st.reveal > 0) {
      ctx.drawImage(rev, 0, 0, rev.naturalWidth * st.reveal, rev.naturalHeight, x, y, w * st.reveal, h);
    }
    ctx.globalAlpha = 1;
    if (!g.approved) {
      // Proposal (not approved): dashed AI-colour frame; it is not rendered until approved.
      ctx.setLineDash([8 * k, 6 * k]);
      ctx.strokeStyle = "#a78bfa";
      ctx.lineWidth = 3 * k;
      ctx.strokeRect(x, y, w, h);
      ctx.setLineDash([]);
    }
  }
}

interface Props {
  media: () => HTMLVideoElement | HTMLImageElement | null;
  spec: ReelSpec;
  captions: CaptionChunk[];
  graphics?: GraphicItem[];
  assets?: Map<string, Asset>;
  timeMs: () => number;
  srcW: number;
  srcH: number;
}

/** Live 9:16 preview drawn from the source element: same layout math as the render. */
export function PreviewCanvas({ media, spec, captions, graphics = [], assets, timeMs, srcW, srcH }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ spec, captions, graphics, assets });
  live.current = { spec, captions, graphics, assets };

  useEffect(() => {
    let raf = 0;
    const draw = () => {
      raf = requestAnimationFrame(draw);
      const canvas = ref.current;
      const el = media();
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const k = canvas.width / 1080;
      ctx.fillStyle = "#000";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      const { spec: sp, captions: caps, graphics: gs, assets: am } = live.current;
      const natW = el instanceof HTMLVideoElement ? el.videoWidth : (el?.naturalWidth ?? 0);
      const natH = el instanceof HTMLVideoElement ? el.videoHeight : (el?.naturalHeight ?? 0);
      if (el && natW && natH) {
        for (const slot of slots(sp)) {
          const region = sp.layout === "full" ? undefined : sp.regions?.[slot.role];
          const c = fitCrop(region, srcW, srcH, slot.w / slot.h);
          ctx.drawImage(
            el,
            c.x * natW,
            c.y * natH,
            c.w * natW,
            c.h * natH,
            slot.x * k,
            slot.y * k,
            slot.w * k,
            slot.h * k,
          );
        }
      }
      const ms = timeMs();
      if (am) drawGraphics(ctx, gs, am, ms, k);
      const chunk = activeChunk(caps, ms);
      if (chunk) drawCaptions(ctx, chunk, ms, sp.style, k);
    };
    draw();
    return () => cancelAnimationFrame(raf);
  }, [media, timeMs, srcW, srcH]);

  return (
    <canvas
      ref={ref}
      width={540}
      height={960}
      className="h-full max-h-[62vh] w-auto rounded border border-line bg-black"
    />
  );
}
