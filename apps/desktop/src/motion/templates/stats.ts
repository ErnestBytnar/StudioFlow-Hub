/** Number templates (ADR 0007 §8): drum counter and pictogram grid ("1 na 10 osób"). */

import { clamp, easeOutCubic, span, spring } from "../ease";
import { parseNumber, richRuns } from "../format";
import { colorOf, font, noShadow, rgba, roundRect, shade, shadow } from "../paint";
import type { Ctx2D, Frame, Template } from "../types";
import { num, str, textWidth } from "./util";

const COLORS = ["accent", "up", "down", "white"] as const;

// -- drum counter ---------------------------------------------------------------------------------

export interface DrumCell {
  ch: string;
  /** Position on the 0-9 strip (continuous; the digit shown is floor(pos) % 10), null = static. */
  pos: number | null;
}

const ROLL_START = 120;
const ROLL_MS = 1400;

/** Slot-machine digits: every digit column spins (the right ones more) and they land left to
 * right, each on its digit of the final text. ``t`` = ms since the graphic started. */
export function drumCells(text: string, t: number): DrumCell[] {
  const chars = [...text];
  if (!parseNumber(text)) return chars.map((ch) => ({ ch, pos: null }));
  const digits = chars.filter((c) => c >= "0" && c <= "9").length;
  let j = -1;
  return chars.map((ch) => {
    if (ch < "0" || ch > "9") return { ch, pos: null };
    j++;
    const turns = 1 + Math.min(3, j);
    const end = 0.55 + (0.45 * j) / Math.max(1, digits - 1);
    const u = clamp((t - ROLL_START) / (ROLL_MS * end));
    const total = turns * 10 + Number(ch);
    // A small overshoot just before landing (the next digit peeks in), exact at u = 1.
    const settle = u > 0.85 ? 0.3 * Math.sin(Math.PI * ((u - 0.85) / 0.15)) : 0;
    return { ch, pos: u >= 1 ? total : total * easeOutCubic(u) + settle };
  });
}

const CT = { size: 150, label: 34, tileX: 14, gap: 10 };

function digitW(ctx: Ctx2D, f: Frame): number {
  const fnt = font(f.brand.font_display, 900, CT.size);
  return Math.max(...[..."0123456789"].map((d) => textWidth(ctx, d, fnt)));
}

function cellW(ctx: Ctx2D, f: Frame, c: DrumCell, dw: number): number {
  if (c.pos !== null) return dw + (f.p.tiles !== false ? CT.tileX * 2 : 0);
  return textWidth(ctx, c.ch, font(f.brand.font_display, 900, CT.size * (c.ch === " " ? 0.6 : 1)));
}

export const counter: Template = {
  id: "counter",
  designW: 820,
  pad: 60,
  params: [
    { key: "value", kind: "text", default: "82 000 $" },
    { key: "label", kind: "text", default: "" },
    { key: "color", kind: "select", default: "accent", options: COLORS },
    { key: "tiles", kind: "bool", default: true },
  ],
  defaults: { w: 0.72, duration_ms: 2600, anim_in: "pop", anim_out: "fade", idle: "none" },
  size(ctx, f) {
    const cells = drumCells(str(f, "value"), 0);
    const dw = digitW(ctx, f);
    const w = cells.reduce((a, c) => a + cellW(ctx, f, c, dw) + CT.gap, -CT.gap);
    const label = str(f, "label").toUpperCase();
    const lw = label ? textWidth(ctx, label, font(f.brand.font_body, 800, CT.label)) + CT.label * 1.4 : 0;
    return { w: Math.max(w, lw, 100), h: CT.size * 1.3 + (label ? CT.label * 1.6 + 16 : 0) };
  },
  draw(ctx, f, s) {
    const color = colorOf(f.p.color, f.brand);
    const tiles = f.p.tiles !== false;
    const cells = drumCells(str(f, "value"), f.t);
    const dw = digitW(ctx, f);
    const rowW = cells.reduce((a, c) => a + cellW(ctx, f, c, dw) + CT.gap, -CT.gap);
    const h = CT.size * 1.3;
    let x = (s.w - rowW) / 2;
    ctx.save();
    ctx.font = font(f.brand.font_display, 900, CT.size);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const c of cells) {
      const w = cellW(ctx, f, c, dw);
      if (c.pos === null) {
        shadow(ctx, f, "rgba(0,0,0,0.7)", 18, 6);
        ctx.fillStyle = color;
        ctx.font = font(f.brand.font_display, 900, CT.size * (c.ch === " " ? 0.6 : 1));
        ctx.fillText(c.ch, x + w / 2, h / 2 + 6);
        ctx.font = font(f.brand.font_display, 900, CT.size);
        x += w + CT.gap;
        continue;
      }
      if (tiles) {
        ctx.save();
        shadow(ctx, f, `rgba(0,0,0,${0.55 * f.brand.shadow})`, 22, 8);
        roundRect(ctx, x, 0, w, h, 8 + 12 * f.brand.radius);
        const g = ctx.createLinearGradient(0, 0, 0, h);
        g.addColorStop(0, shade(f.brand.card_color, 0.14));
        g.addColorStop(0.5, f.brand.card_color);
        g.addColorStop(1, shade(f.brand.card_color, -0.2));
        ctx.fillStyle = g;
        ctx.fill();
        noShadow(ctx);
        ctx.fillStyle = "rgba(0,0,0,0.35)"; // the drum's middle seam
        ctx.fillRect(x, h / 2 - 1.5, w, 3);
        ctx.restore();
      }
      // The strip: the current digit and the next one, moved by the fraction.
      ctx.save();
      roundRect(ctx, x, 0, w, h, 8 + 12 * f.brand.radius);
      ctx.clip();
      const base = Math.floor(c.pos);
      const frac = c.pos - base;
      const step = h * 0.86;
      const g = ctx.createLinearGradient(0, 0, 0, h);
      g.addColorStop(0, shade(color, 0.5));
      g.addColorStop(0.55, color);
      g.addColorStop(1, shade(color, -0.15));
      ctx.fillStyle = g;
      if (frac > 0.02) shadow(ctx, f, rgba(color, 0.6 * f.brand.glow), 12);
      else shadow(ctx, f, rgba(color, 0.85 * f.brand.glow), 26 * f.brand.glow);
      for (const k of [0, 1]) {
        const y = h / 2 + 6 - (frac - k) * step;
        ctx.fillText(String((((base + k) % 10) + 10) % 10), x + w / 2, y);
      }
      ctx.restore();
      x += w + CT.gap;
    }
    ctx.restore();
    const label = str(f, "label").toUpperCase();
    if (label) {
      const a = easeOutCubic(span(f.t, 260, 320));
      ctx.save();
      ctx.globalAlpha = a;
      ctx.font = font(f.brand.font_body, 800, CT.label);
      const lw = ctx.measureText(label).width + CT.label * 1.4;
      const lh = CT.label * 1.6;
      const y = h + 16 + (1 - a) * 14;
      roundRect(ctx, (s.w - lw) / 2, y, lw, lh, lh / 2);
      ctx.fillStyle = rgba(f.brand.card_color, 0.8);
      ctx.fill();
      ctx.fillStyle = f.brand.text;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(label, s.w / 2, y + lh / 2 + 2);
      ctx.restore();
    }
  },
};

// -- pictograms ----------------------------------------------------------------------------------

export const PICTO_ICONS = ["person", "coin", "home", "wallet"] as const;

function drawPicto(ctx: Ctx2D, kind: string, cx: number, cy: number, s: number): void {
  ctx.beginPath();
  if (kind === "coin") {
    ctx.arc(cx, cy, s * 0.44, 0, Math.PI * 2);
    ctx.fill();
    ctx.save();
    ctx.globalCompositeOperation = "destination-out";
    ctx.lineWidth = s * 0.06;
    ctx.beginPath();
    ctx.arc(cx, cy, s * 0.32, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  } else if (kind === "home") {
    ctx.moveTo(cx, cy - s * 0.46);
    ctx.lineTo(cx + s * 0.46, cy - s * 0.04);
    ctx.lineTo(cx + s * 0.34, cy - s * 0.04);
    ctx.lineTo(cx + s * 0.34, cy + s * 0.42);
    ctx.lineTo(cx - s * 0.34, cy + s * 0.42);
    ctx.lineTo(cx - s * 0.34, cy - s * 0.04);
    ctx.lineTo(cx - s * 0.46, cy - s * 0.04);
    ctx.closePath();
    ctx.fill();
  } else if (kind === "wallet") {
    roundRect(ctx, cx - s * 0.44, cy - s * 0.3, s * 0.88, s * 0.62, s * 0.1);
    ctx.fill();
    ctx.save();
    ctx.globalCompositeOperation = "destination-out";
    ctx.beginPath();
    ctx.arc(cx + s * 0.24, cy + s * 0.01, s * 0.07, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  } else {
    ctx.arc(cx, cy - s * 0.27, s * 0.17, 0, Math.PI * 2);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(cx - s * 0.3, cy + s * 0.46);
    ctx.lineTo(cx - s * 0.3, cy + s * 0.12);
    ctx.quadraticCurveTo(cx - s * 0.3, cy - s * 0.06, cx - s * 0.1, cy - s * 0.06);
    ctx.lineTo(cx + s * 0.1, cy - s * 0.06);
    ctx.quadraticCurveTo(cx + s * 0.3, cy - s * 0.06, cx + s * 0.3, cy + s * 0.12);
    ctx.lineTo(cx + s * 0.3, cy + s * 0.46);
    ctx.closePath();
    ctx.fill();
  }
}

const PG = { cell: 150, icon: 112, text: 50 };
const APPEAR = 45;

/** When icon ``i`` pops in and when the highlighted ones fill (ms since the graphic started). */
export function pictoTimes(count: number, filled: number): { appear: number[]; fill: number[] } {
  const appear = Array.from({ length: count }, (_, i) => 120 + i * APPEAR);
  const start = 120 + count * APPEAR + 260;
  const fill = Array.from(
    { length: Math.min(filled, count) },
    (_, k) => start + k * Math.max(40, 600 / filled),
  );
  return { appear, fill };
}

export const pictograms: Template = {
  id: "pictograms",
  designW: 900,
  pad: 40,
  params: [
    { key: "text", kind: "text", default: "*1 na 10* osób" },
    { key: "total", kind: "number", default: 10, min: 2, max: 50, step: 1 },
    { key: "filled", kind: "number", default: 1, min: 0, max: 50, step: 1 },
    { key: "cols", kind: "number", default: 5, min: 2, max: 10, step: 1 },
    { key: "icon", kind: "select", default: "person", options: PICTO_ICONS },
    { key: "color", kind: "select", default: "accent", options: COLORS },
  ],
  defaults: { w: 0.78, duration_ms: 3600, anim_in: "fade", anim_out: "fade", idle: "none" },
  size(ctx, f) {
    const count = Math.round(clamp(num(f, "total", 10), 2, 50));
    const cols = Math.round(clamp(num(f, "cols", 5), 2, 10));
    const rows = Math.ceil(count / cols);
    const text = str(f, "text").replace(/\*/g, "");
    const tw = text ? textWidth(ctx, text, font(f.brand.font_display, 900, PG.text)) : 0;
    return { w: Math.max(cols * PG.cell, tw + 20), h: rows * PG.cell + (text ? PG.text * 1.5 : 0) };
  },
  draw(ctx, f, s) {
    const color = colorOf(f.p.color, f.brand);
    const count = Math.round(clamp(num(f, "total", 10), 2, 50));
    const cols = Math.round(clamp(num(f, "cols", 5), 2, 10));
    const filled = Math.round(clamp(num(f, "filled", 1), 0, count));
    const kind = str(f, "icon") || "person";
    const text = str(f, "text");
    const times = pictoTimes(count, filled);
    let top = 0;
    if (text) {
      const runs = richRuns(text);
      const fnt = font(f.brand.font_display, 900, PG.text);
      const total = runs.reduce((a, r) => a + textWidth(ctx, r.text, fnt), 0);
      const a = easeOutCubic(span(f.t, 0, 300));
      ctx.save();
      ctx.globalAlpha = a;
      ctx.font = fnt;
      ctx.textBaseline = "middle";
      shadow(ctx, f, "rgba(0,0,0,0.75)", 16, 5);
      let x = (s.w - total) / 2;
      for (const r of runs) {
        ctx.fillStyle = r.hi ? color : f.brand.text;
        ctx.fillText(r.text, x, PG.text * 0.62 + (1 - a) * 12);
        x += ctx.measureText(r.text).width;
      }
      ctx.restore();
      top = PG.text * 1.5;
    }
    const gridW = cols * PG.cell;
    const x0 = (s.w - gridW) / 2;
    for (let i = 0; i < count; i++) {
      const u = span(f.t, times.appear[i], 320);
      if (u <= 0) continue;
      const cx = x0 + (i % cols) * PG.cell + PG.cell / 2;
      const cy = top + Math.floor(i / cols) * PG.cell + PG.cell / 2;
      const on = i < filled ? span(f.t, times.fill[i], 260) : 0;
      const bump = on > 0 && on < 1 ? 1 + 0.25 * Math.sin(on * Math.PI) : 1;
      const k = spring(u, 0.55, 11) * bump;
      ctx.save();
      ctx.translate(cx, cy);
      ctx.scale(k, k);
      if (on > 0) shadow(ctx, f, rgba(color, 0.9 * f.brand.glow), 22 * on);
      else shadow(ctx, f, "rgba(0,0,0,0.5)", 10, 3);
      ctx.fillStyle = on > 0 ? color : rgba(f.brand.text, 0.32);
      if (on > 0 && on < 1) ctx.globalAlpha = 0.5 + 0.5 * on;
      drawPicto(ctx, kind, 0, 0, PG.icon);
      ctx.restore();
    }
  },
};
