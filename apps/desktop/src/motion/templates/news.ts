/** Breaking news bar (ADR 0007 §8): "PILNE" block, headline, scrolling topics, glitch entrance. */

import { clamp, easeOutCubic, rand, span } from "../ease";
import { colorOf, font, noShadow, onColor, rgba, shade, shadow } from "../paint";
import type { Ctx2D, Frame, Size, Template } from "../types";
import { bool, str, textWidth } from "./util";

const BR = { bar: 124, ticker: 62, label: 58, head: 50, tick: 32, speed: 0.16 };
export const GLITCH_MS = 380;

/** Glitch offsets for the entrance: deterministic per 40 ms step (preview = render). */
export function glitchAt(t: number): { on: boolean; dx: number; bands: number[] } {
  if (t >= GLITCH_MS) return { on: false, dx: 0, bands: [0, 0, 0] };
  const step = Math.floor(t / 40);
  const on = rand(step * 31 + 7) > 0.3;
  const dx = on ? (rand(step * 17 + 3) - 0.5) * 36 : 0;
  const bands = [0, 1, 2].map((b) => (on ? (rand(step * 53 + b * 11) - 0.5) * 60 : 0));
  return { on, dx, bands };
}

function paint(ctx: Ctx2D, f: Frame, s: Size, tint: string | null): void {
  const color = colorOf(f.p.color ?? "down", f.brand);
  const label = (str(f, "label") || "PILNE").toUpperCase();
  const live = bool(f, "live");
  const t = f.t;
  // Label block.
  const lf = font(f.brand.font_display, 900, BR.label);
  const lw = textWidth(ctx, label, lf) + BR.label * 0.9 + (live ? 40 : 0);
  ctx.save();
  if (!tint) shadow(ctx, f, rgba(color, 0.7 * f.brand.glow), 24);
  ctx.fillStyle = tint ?? color;
  ctx.fillRect(0, 0, lw, BR.bar);
  noShadow(ctx);
  ctx.fillStyle = tint ?? onColor(color);
  ctx.font = lf;
  ctx.textBaseline = "middle";
  ctx.fillText(label, BR.label * 0.45 + (live ? 40 : 0), BR.bar / 2 + 4);
  if (live && Math.floor(t / 500) % 2 === 0) {
    ctx.beginPath();
    ctx.arc(BR.label * 0.45 + 12, BR.bar / 2, 11, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
  // Headline: wipes in from the label.
  const u = easeOutCubic(span(t, 140, 360));
  if (u > 0) {
    const x0 = lw;
    const w = (s.w - lw) * u;
    ctx.save();
    ctx.fillStyle = tint ?? rgba(f.brand.card_color, 0.92);
    ctx.fillRect(x0, 0, w, BR.bar);
    ctx.beginPath();
    ctx.rect(x0, 0, w, BR.bar);
    ctx.clip();
    const text = str(f, "text");
    let size = BR.head;
    const room = s.w - lw - 48;
    const tw = textWidth(ctx, text, font(f.brand.font_display, 800, size));
    if (tw > room) size *= room / tw;
    ctx.font = font(f.brand.font_display, 800, size);
    ctx.fillStyle = tint ?? f.brand.text;
    ctx.textBaseline = "middle";
    ctx.fillText(text, x0 + 24, BR.bar / 2 + 3);
    ctx.restore();
  }
  // Ticker: topics scrolling to the left.
  const v = easeOutCubic(span(t, 300, 300));
  const topics = str(f, "ticker").trim();
  if (v > 0 && topics) {
    const y0 = BR.bar;
    const h = BR.ticker * v;
    ctx.save();
    ctx.fillStyle = tint ?? shade(color, -0.45);
    ctx.fillRect(0, y0, s.w, h);
    ctx.beginPath();
    ctx.rect(0, y0, s.w, h);
    ctx.clip();
    const line = `${topics.split(/\s*[•|·]\s*/).join("   •   ")}   •   `;
    const tf = font(f.brand.font_body, 700, BR.tick);
    const lwid = textWidth(ctx, line, tf);
    ctx.font = tf;
    ctx.fillStyle = tint ?? f.brand.text;
    ctx.textBaseline = "middle";
    const off = (t * BR.speed) % Math.max(1, lwid);
    for (let x = -off; x < s.w; x += lwid) ctx.fillText(line, x + 20, y0 + BR.ticker / 2 + 2);
    ctx.restore();
  }
}

export const breaking: Template = {
  id: "breaking",
  designW: 1080,
  pad: 60,
  params: [
    { key: "label", kind: "text", default: "PILNE" },
    { key: "text", kind: "text", default: "Bitcoin powyżej 100 tys. dolarów" },
    { key: "ticker", kind: "text", default: "BTC 100 400 $ • ETH 3 900 $ • SOL 210 $" },
    { key: "color", kind: "select", default: "down", options: ["down", "accent", "up", "white"] },
    { key: "live", kind: "bool", default: true },
  ],
  defaults: { w: 1, duration_ms: 4000, anim_in: "none", anim_out: "fade", idle: "none" },
  size(_ctx, f) {
    return { w: 1080, h: BR.bar + (str(f, "ticker").trim() ? BR.ticker : 0) };
  },
  draw(ctx, f, s) {
    const g = glitchAt(f.t);
    if (!g.on) {
      paint(ctx, f, s, null);
      return;
    }
    // Entrance glitch: colour-split ghosts and three bands shifted sideways.
    ctx.save();
    ctx.globalAlpha = 0.55;
    ctx.translate(g.dx + 10, 0);
    paint(ctx, f, s, "#00E5FF");
    ctx.translate(-20, 0);
    paint(ctx, f, s, "#FF2E63");
    ctx.restore();
    const band = s.h / 3;
    for (let b = 0; b < 3; b++) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(-60, b * band, s.w + 120, band);
      ctx.clip();
      ctx.translate(clamp(g.bands[b], -40, 40), 0);
      paint(ctx, f, s, null);
      ctx.restore();
    }
  },
};
