import { useEffect, useRef } from "react";
import type { CaptionChunk, GraphicItem, ReelSpec } from "../api/client";
import { type CameraFrames, cameraAt } from "../lib/camera";
import { gradeSlog3 } from "../lib/color";
import { type FxFrames, type FxValues, fxAt, slideAt } from "../lib/fx";
import { fitCrop, slots, ZOOM_ROLES, zoomCrop } from "../lib/geometry";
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

/** An effect on the camera picture (under graphics), like the render's ffmpeg graph: the frame
 * so far is copied and drawn back moved, zoomed, blurred or brightened. */
function applyFx(ctx: CanvasRenderingContext2D, copy: HTMLCanvasElement, v: FxValues & { kind: string }) {
  const c = ctx.canvas;
  const W = c.width;
  const H = c.height;
  if (copy.width !== W || copy.height !== H) {
    copy.width = W;
    copy.height = H;
  }
  const cc = copy.getContext("2d");
  if (!cc) return;
  cc.clearRect(0, 0, W, H);
  cc.drawImage(c, 0, 0);
  ctx.save();
  if (v.kind === "flash") {
    ctx.fillStyle = `rgba(255,255,255,${v.flash})`;
    ctx.fillRect(0, 0, W, H);
  } else {
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, W, H);
    if (v.kind === "whip") {
      ctx.filter = `blur(${Math.max(0, v.blur * W * 0.3).toFixed(1)}px)`;
      const x = v.dx * W;
      ctx.drawImage(copy, x, 0);
      ctx.drawImage(copy, x + (v.dx < 0 ? W : -W), 0);
    } else if (v.kind === "zoom") {
      ctx.drawImage(copy, (W - W * v.zoom) / 2, (H - H * v.zoom) / 2, W * v.zoom, H * v.zoom);
    } else {
      const m = 1.14;
      const x = (W - W * m) / 2 + v.dx * W;
      const y = (H - H * m) / 2 + v.dy * H;
      ctx.drawImage(copy, x, y, W * m, H * m);
      if (v.rgb > 0) {
        // Colour split (rgbashift in the render): tinted ghosts left and right.
        const r = (v.rgb * W) / 1080;
        ctx.globalCompositeOperation = "screen";
        ctx.globalAlpha = 0.45;
        ctx.filter = "sepia(1) saturate(6) hue-rotate(-40deg)";
        ctx.drawImage(copy, x - r, y, W * m, H * m);
        ctx.filter = "sepia(1) saturate(6) hue-rotate(160deg)";
        ctx.drawImage(copy, x + r, y, W * m, H * m);
      }
    }
  }
  ctx.restore();
}

interface Props {
  media: () => HTMLVideoElement | HTMLImageElement | null;
  spec: ReelSpec;
  captions: CaptionChunk[];
  graphics?: GraphicItem[];
  timeMs: () => number;
  srcW: number;
  srcH: number;
  /** Punch-in of the speaker layers at a reel time (rough cut); 1 = none. */
  zoomAt?: (ms: number) => number;
  /** Camera moves (frame-snapped at ``fps``): smooth zooms on top of the punch-in. */
  camera?: CameraFrames[];
  /** Transitions and picture effects (frame-snapped at ``fps``). */
  fx?: FxFrames[];
  fps?: number;
}

/** Live 9:16 preview drawn from the source element: same layout math as the render. */
export function PreviewCanvas({
  media,
  spec,
  captions,
  graphics = [],
  timeMs,
  srcW,
  srcH,
  zoomAt,
  camera = [],
  fx = [],
  fps = 25,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const copy = useRef<HTMLCanvasElement | null>(null);
  const live = useRef({ spec, captions, graphics, zoomAt, camera, fx, fps });
  live.current = { spec, captions, graphics, zoomAt, camera, fx, fps };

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
      const {
        spec: sp,
        captions: caps,
        graphics: gs,
        zoomAt: zoomOf,
        camera: cam,
        fx: effects,
        fps: rate,
      } = live.current;
      const ms = timeMs();
      const zoom = zoomOf ? zoomOf(ms) : 1;
      const natW = el instanceof HTMLVideoElement ? el.videoWidth : (el?.naturalWidth ?? 0);
      const natH = el instanceof HTMLVideoElement ? el.videoHeight : (el?.naturalHeight ?? 0);
      if (el && natW && natH) {
        for (const slot of slots(sp)) {
          const region = sp.layout === "full" ? undefined : sp.regions?.[slot.role];
          const fit = fitCrop(region, srcW, srcH, slot.w / slot.h);
          const base = ZOOM_ROLES.includes(slot.role) ? zoomCrop(fit, zoom) : fit;
          const move = cameraAt(cam, slot.role, ms, rate);
          const c = move ? zoomCrop(base, move.zoom, move.ax, move.ay) : base;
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
        if (sp.color?.input === "slog3") {
          // Same conversion as the LUT in the render, on the camera layers only (before graphics).
          try {
            const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
            gradeSlog3(img.data, sp.color.exposure ?? 0);
            ctx.putImageData(img, 0, 0);
          } catch {
            // a cross-origin source taints the canvas: show it ungraded
          }
        }
      }
      const slide = slideAt(effects, ms, rate);
      if (slide) {
        // Split screen: the picture moves down or up; the band it uncovers stays under the split.
        copy.current ??= document.createElement("canvas");
        const c = copy.current;
        if (c.width !== canvas.width || c.height !== canvas.height) {
          c.width = canvas.width;
          c.height = canvas.height;
        }
        const cc = c.getContext("2d");
        if (cc) {
          cc.clearRect(0, 0, c.width, c.height);
          cc.drawImage(canvas, 0, 0);
          ctx.drawImage(c, 0, Math.round(slide * canvas.height));
        }
      }
      const fxNow = fxAt(effects, ms, rate);
      if (fxNow) {
        copy.current ??= document.createElement("canvas");
        applyFx(ctx, copy.current, fxNow);
      }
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
