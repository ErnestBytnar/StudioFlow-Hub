import { useEffect, useRef } from "react";
import type { CaptionChunk, GraphicItem, ReelSpec } from "../api/client";
import { fitCrop, slots } from "../lib/geometry";
import { drawCaptions } from "../motion/captions";
import { boxOf, brandOf, drawItem } from "../motion/engine";
import { previewAssets } from "../motion/preview";
import type { Brand } from "../motion/types";

/** Draw the reel's graphics with the motion engine (the same code renders the final clips). */
function drawGraphics(
  ctx: CanvasRenderingContext2D,
  graphics: GraphicItem[],
  brand: Brand,
  ms: number,
  k: number,
) {
  const opts = { outW: 1080, outH: 1920, scale: k, brand, assets: previewAssets, motionBlur: true };
  for (const g of graphics) {
    if (ms < g.start_ms || ms >= g.end_ms) continue;
    drawItem(ctx, g, ms, opts);
    if (!g.approved) {
      // Proposal (not approved): dashed AI-colour frame; it is not rendered until approved.
      const b = boxOf(g, opts);
      ctx.save();
      ctx.setLineDash([8 * k, 6 * k]);
      ctx.strokeStyle = "#a78bfa";
      ctx.lineWidth = 3 * k;
      ctx.strokeRect(b.x0 * 1080 * k, b.y0 * 1920 * k, (b.x1 - b.x0) * 1080 * k, (b.y1 - b.y0) * 1920 * k);
      ctx.restore();
    }
  }
}

interface Props {
  media: () => HTMLVideoElement | HTMLImageElement | null;
  spec: ReelSpec;
  captions: CaptionChunk[];
  graphics?: GraphicItem[];
  timeMs: () => number;
  srcW: number;
  srcH: number;
}

/** Live 9:16 preview drawn from the source element: same layout math as the render. */
export function PreviewCanvas({ media, spec, captions, graphics = [], timeMs, srcW, srcH }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ spec, captions, graphics });
  live.current = { spec, captions, graphics };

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
      const { spec: sp, captions: caps, graphics: gs } = live.current;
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
      drawGraphics(ctx, gs, brandOf(sp.brand), ms, k);
      drawCaptions(ctx, caps, ms, sp.style, { scale: k });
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
