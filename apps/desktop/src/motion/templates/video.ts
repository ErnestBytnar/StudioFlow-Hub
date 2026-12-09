/** Library video clips in the engine (ADR 0007 §8): a card with a neon frame and full-screen
 * b-roll that can shrink into a card (the MaxData look). The clip frame comes from
 * ``AssetSource.video``: a <video> element in the preview, extracted frames in the render. */

import { clamp, easeInOutCubic, easeOutBack, lerp, span } from "../ease";
import { cardRadius, font, noShadow, rgba, roundRect, shadow } from "../paint";
import type { Ctx2D, Frame, ImageLike, Size, Template } from "../types";
import { bool, num, str } from "./util";

const ASPECTS: Record<string, number> = { "16:9": 9 / 16, "1:1": 1, "4:5": 5 / 4, "9:16": 16 / 9 };

/** Clip time (ms) shown at the graphic's time ``f.t``: from ``from_ms`` on (the source loops). */
export const clipMs = (f: Frame) => Math.max(0, num(f, "from_ms", 0)) + f.t;

function clipOf(f: Frame): ImageLike | null {
  if (!f.assetId || !f.assets.video) return null;
  return f.assets.video(f.assetId, clipMs(f));
}

/** Draws ``im`` to cover the box (centre crop), with an optional slow push-in. */
function cover(ctx: Ctx2D, im: ImageLike, x: number, y: number, w: number, h: number, zoom = 1): void {
  const k = Math.max(w / im.width, h / im.height) * zoom;
  const dw = im.width * k;
  const dh = im.height * k;
  ctx.drawImage(im.source, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
}

function placeholder(ctx: Ctx2D, x: number, y: number, w: number, h: number, r: number): void {
  ctx.save();
  roundRect(ctx, x, y, w, h, r);
  ctx.fillStyle = "rgba(255,255,255,0.08)";
  ctx.fill();
  ctx.beginPath();
  const s = Math.min(w, h) * 0.16;
  ctx.moveTo(x + w / 2 - s * 0.4, y + h / 2 - s / 2);
  ctx.lineTo(x + w / 2 + s * 0.6, y + h / 2);
  ctx.lineTo(x + w / 2 - s * 0.4, y + h / 2 + s / 2);
  ctx.closePath();
  ctx.fillStyle = "rgba(255,255,255,0.35)";
  ctx.fill();
  ctx.restore();
}

/** The clip in a rounded box with the card look: neon (glowing accent line), card or bare. */
function framedClip(
  ctx: Ctx2D,
  f: Frame,
  x: number,
  y: number,
  w: number,
  h: number,
  look: string,
  zoom: number,
): void {
  const r = look === "none" ? cardRadius(f.brand, h) * 0.5 : cardRadius(f.brand, h);
  const im = clipOf(f);
  ctx.save();
  roundRect(ctx, x, y, w, h, r);
  shadow(ctx, f, `rgba(0,0,0,${0.6 * f.brand.shadow})`, 34, 12);
  ctx.fillStyle = "#000";
  ctx.fill();
  noShadow(ctx);
  ctx.clip();
  if (im) cover(ctx, im, x, y, w, h, zoom);
  ctx.restore();
  if (!im) placeholder(ctx, x, y, w, h, r);
  if (look === "neon") {
    ctx.save();
    roundRect(ctx, x, y, w, h, r);
    shadow(ctx, f, rgba(f.brand.accent, 0.95 * Math.max(0.3, f.brand.glow) * (0.8 + 0.2 * f.pulse)), 26);
    ctx.strokeStyle = f.brand.accent;
    ctx.lineWidth = 7;
    ctx.stroke();
    noShadow(ctx);
    ctx.strokeStyle = rgba("#FFFFFF", 0.7);
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.restore();
  } else if (look === "card") {
    ctx.save();
    roundRect(ctx, x, y, w, h, r);
    ctx.strokeStyle = f.brand.card_color;
    ctx.lineWidth = 14;
    ctx.stroke();
    ctx.restore();
  }
}

/** Small caption on a pill under (or over) the clip, e.g. the source of the footage. */
function label(ctx: Ctx2D, f: Frame, text: string, cx: number, y: number, maxW: number): void {
  if (!text) return;
  ctx.save();
  ctx.font = font(f.brand.font_body, 700, 34);
  const tw = Math.min(maxW, ctx.measureText(text).width);
  const w = tw + 48;
  roundRect(ctx, cx - w / 2, y, w, 58, 29);
  ctx.fillStyle = rgba(f.brand.card_color, 0.86);
  ctx.fill();
  ctx.fillStyle = f.brand.text;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, cx, y + 30, maxW);
  ctx.restore();
}

const LABEL_H = 76;

export const videoCard: Template = {
  id: "video_card",
  designW: 900,
  pad: 60,
  params: [
    { key: "frame", kind: "select", default: "neon", options: ["neon", "card", "none"] },
    { key: "aspect", kind: "select", default: "16:9", options: ["16:9", "1:1", "4:5", "9:16"] },
    { key: "label", kind: "text", default: "" },
    { key: "from_ms", kind: "number", default: 0, min: 0, max: 600000, step: 100 },
    // Stock search phrase of a director proposal still waiting for its clip.
    { key: "query", kind: "text", default: "", hidden: true },
  ],
  defaults: { w: 0.86, duration_ms: 4000, anim_in: "pop", anim_out: "fade", idle: "none" },
  size(_ctx, f): Size {
    const h = 900 * (ASPECTS[str(f, "aspect")] ?? 9 / 16);
    return { w: 900, h: h + (str(f, "label") ? LABEL_H : 0) };
  },
  draw(ctx, f, s) {
    const h = 900 * (ASPECTS[str(f, "aspect")] ?? 9 / 16);
    // A slow push-in keeps a still clip alive (2% over 4 s).
    const zoom = 1 + 0.02 * clamp(f.t / 4000);
    framedClip(ctx, f, 0, 0, s.w, h, str(f, "frame"), zoom);
    label(ctx, f, str(f, "label"), s.w / 2, h + 18, s.w - 80);
  },
};

/** Card rectangle (design units of the 1080x1920 frame) that full-screen b-roll shrinks into. */
export function cardRect(where: string, aspect: number): { x: number; y: number; w: number; h: number } {
  const w = 930;
  const h = w * aspect;
  const cy = where === "top" ? 560 : where === "bottom" ? 1360 : 960;
  return { x: (1080 - w) / 2, y: cy - h / 2, w, h };
}

const SHRINK_MS = 650;

export const broll: Template = {
  id: "broll",
  designW: 1080,
  pad: 0,
  params: [
    { key: "to_card", kind: "select", default: "none", options: ["none", "top", "middle", "bottom"] },
    { key: "card_at_ms", kind: "number", default: 1500, min: 0, max: 60000, step: 100 },
    { key: "aspect", kind: "select", default: "16:9", options: ["16:9", "1:1", "4:5"] },
    { key: "label", kind: "text", default: "" },
    { key: "from_ms", kind: "number", default: 0, min: 0, max: 600000, step: 100 },
    // Stock search phrase of a director proposal still waiting for its clip.
    { key: "query", kind: "text", default: "", hidden: true },
  ],
  defaults: { w: 1, duration_ms: 3000, anim_in: "fade", anim_out: "fade", idle: "none" },
  size() {
    return { w: 1080, h: 1920 };
  },
  draw(ctx, f, s) {
    const where = str(f, "to_card");
    const card = cardRect(where, ASPECTS[str(f, "aspect")] ?? 9 / 16);
    const at = num(f, "card_at_ms", 1500);
    // 0 = full screen, 1 = card; a slight overshoot lands the card.
    const u = where === "none" ? 0 : clamp(span(f.t, at, SHRINK_MS));
    const e = u <= 0 ? 0 : u >= 1 ? 1 : easeInOutCubic(u) * 0.85 + easeOutBack(u) * 0.15;
    const x = lerp(0, card.x, e);
    const y = lerp(0, card.y, e);
    const w = lerp(s.w, card.w, e);
    const h = lerp(s.h, card.h, e);
    const zoom = 1.06 - 0.06 * clamp(f.t / Math.max(1, f.dur));
    if (e <= 0) {
      const im = clipOf(f);
      ctx.save();
      ctx.fillStyle = "#000";
      ctx.fillRect(0, 0, s.w, s.h);
      if (im) cover(ctx, im, 0, 0, s.w, s.h, zoom);
      ctx.restore();
    } else {
      framedClip(ctx, f, x, y, w, h, "neon", zoom);
    }
    if (e >= 1) label(ctx, f, str(f, "label"), s.w / 2, card.y + card.h + 18, card.w - 80);
    else if (where === "none") label(ctx, f, str(f, "label"), s.w / 2, s.h * 0.8, s.w - 160);
  },
};

const WIPE_MS = 420;

/** Picture of a split: the library clip, or a picture when the graphic shows a photo. */
function mediaOf(f: Frame): ImageLike | null {
  if (!f.assetId) return null;
  return str(f, "media") === "image" ? f.assets.image(f.assetId, "main") : clipOf(f);
}

/** Region of the split (design units of the 1080x1920 frame) once fully in. */
export function splitRect(side: string, ratio: number): { x: number; y: number; w: number; h: number } {
  const h = Math.round(1920 * clamp(ratio, 0.25, 0.75));
  return { x: 0, y: side === "bottom" ? 1920 - h : 0, w: 1080, h };
}

export const split: Template = {
  id: "split",
  designW: 1080,
  pad: 0,
  params: [
    { key: "half", kind: "select", default: "top", options: ["top", "bottom"] },
    { key: "ratio", kind: "number", default: 0.5, min: 0.25, max: 0.75, step: 0.05 },
    { key: "label", kind: "text", default: "" },
    { key: "divider", kind: "bool", default: true },
    // The camera picture moves so the speaker sits in the other half (lib/fx.ts splitSlide).
    { key: "shift", kind: "bool", default: true },
    { key: "from_ms", kind: "number", default: 0, min: 0, max: 600000, step: 100 },
    // Stock search phrase of a director proposal still waiting for its clip.
    { key: "query", kind: "text", default: "", hidden: true },
    { key: "media", kind: "select", default: "video", options: ["video", "image"], hidden: true },
  ],
  defaults: { w: 1, duration_ms: 3000, anim_in: "none", anim_out: "none", idle: "none" },
  size() {
    return { w: 1080, h: 1920 };
  },
  draw(ctx, f, s) {
    const side = str(f, "half");
    const full = splitRect(side, num(f, "ratio", 0.5));
    // The half wipes in from its frame edge and back out at the end.
    const inU = easeInOutCubic(clamp(f.t / WIPE_MS));
    const outU = easeInOutCubic(clamp((f.dur - f.t) / (WIPE_MS * 0.7)));
    const u = Math.min(inU, outU);
    if (u <= 0) return;
    const h = full.h * u;
    const y = side === "bottom" ? s.h - h : 0;
    const im = mediaOf(f);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, y, s.w, h);
    ctx.clip();
    ctx.fillStyle = "#000";
    ctx.fillRect(0, y, s.w, h);
    // The picture keeps its full-size framing while the region opens (a reveal, not a squash).
    if (im) cover(ctx, im, 0, full.y, s.w, full.h, 1.04 - 0.04 * clamp(f.t / Math.max(1, f.dur)));
    ctx.restore();
    const edge = side === "bottom" ? y : y + h;
    if (bool(f, "divider")) {
      ctx.save();
      shadow(ctx, f, rgba(f.brand.accent, 0.9 * Math.max(0.3, f.brand.glow)), 22);
      ctx.fillStyle = f.brand.accent;
      ctx.fillRect(0, edge - 4, s.w, 8);
      noShadow(ctx);
      ctx.restore();
    }
    const text = str(f, "label");
    if (text && u >= 1) label(ctx, f, text, s.w / 2, side === "bottom" ? edge + 26 : edge - 84, s.w - 160);
  },
};
