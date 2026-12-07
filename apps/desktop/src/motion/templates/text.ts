/** Text templates: big kinetic number, hook title, word stamp, lower third. */

import { clamp, easeInOutCubic, easeOutCubic, easeOutExpo, rand, span, spring } from "../ease";
import { countText, parseNumber, richWords } from "../format";
import {
  card,
  colorOf,
  font,
  noShadow,
  onColor,
  rgba,
  roundRect,
  shade,
  shadow,
  textShadow,
  triangle,
} from "../paint";
import type { Ctx2D, Frame, Size, Template } from "../types";
import { bool, num, str, textWidth, tracking } from "./util";

const COLORS = ["accent", "up", "down", "white"] as const;

// -- big number -----------------------------------------------------------------------------

const BN = { size: 210, label: 34 };
const COUNT_END = 820;

export const bigNumber: Template = {
  id: "big_number",
  designW: 700,
  pad: 140,
  params: [
    { key: "value", kind: "text", default: "82k" },
    { key: "label", kind: "text", default: "" },
    { key: "color", kind: "select", default: "accent", options: COLORS },
    { key: "count", kind: "bool", default: true },
    { key: "sparks", kind: "bool", default: true },
  ],
  defaults: { w: 0.62, duration_ms: 2200, anim_in: "zoom_blur", anim_out: "pop", idle: "pulse" },
  size(ctx, f) {
    const w = textWidth(ctx, str(f, "value"), font(f.brand.font_display, 900, BN.size));
    const label = str(f, "label").toUpperCase();
    const lw = label ? textWidth(ctx, label, font(f.brand.font_body, 800, BN.label), 4) + BN.label * 1.4 : 0;
    return { w: Math.max(w, lw, 120) + 20, h: BN.size * 0.98 + (label ? BN.label * 1.6 + 18 : 0) + 30 };
  },
  draw(ctx, f, s) {
    const t = f.t;
    const color = colorOf(f.p.color, f.brand);
    const label = str(f, "label").toUpperCase();
    let y = 0;
    if (label) {
      const h = BN.label * 1.6;
      ctx.save();
      ctx.font = font(f.brand.font_body, 800, BN.label);
      tracking(ctx, 4);
      const lw = ctx.measureText(label).width + BN.label * 1.4;
      const a = easeOutCubic(span(t, 200, 300));
      ctx.globalAlpha = a;
      roundRect(ctx, (s.w - lw) / 2, (1 - a) * 16, lw, h, h / 2);
      ctx.fillStyle = rgba(f.brand.card_color, 0.78);
      ctx.fill();
      ctx.fillStyle = f.brand.text;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(label, s.w / 2, (1 - a) * 16 + h / 2 + 2);
      ctx.restore();
      y = h + 18;
    }
    const value = str(f, "value");
    const counting = f.p.count !== false && parseNumber(value) !== null;
    const u = counting ? easeOutExpo(span(t, 40, COUNT_END - 40)) : 1;
    const text = countText(value, u);
    // Landing punch when the count reaches the final value.
    const land = t - COUNT_END;
    const punch =
      counting && land > 0 ? 1 + 0.08 * Math.exp(-land / 110) * Math.sin(Math.min(Math.PI, land / 40)) : 1;
    const cy = y + (BN.size * 0.98) / 2;
    ctx.save();
    ctx.translate(s.w / 2, cy);
    ctx.scale(punch, punch);
    ctx.font = font(f.brand.font_display, 900, BN.size);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.lineJoin = "round";
    shadow(ctx, f, "rgba(0,0,0,0.7)", 24, 8);
    ctx.lineWidth = 16;
    ctx.strokeStyle = "rgba(8,10,16,0.92)";
    ctx.strokeText(text, 0, 8);
    noShadow(ctx);
    shadow(ctx, f, rgba(color, 0.95 * f.brand.glow), 46 * f.brand.glow * (0.75 + 0.25 * f.pulse));
    const g = ctx.createLinearGradient(0, -BN.size / 2, 0, BN.size / 2);
    g.addColorStop(0, shade(color, 0.55));
    g.addColorStop(0.55, color);
    g.addColorStop(1, shade(color, -0.12));
    ctx.fillStyle = g;
    ctx.fillText(text, 0, 8);
    ctx.restore();
    // Underline sweep.
    const ul = easeInOutCubic(span(t, 380, 420));
    if (ul > 0) {
      const nw =
        Math.min(s.w - 40, textWidth(ctx, value, font(f.brand.font_display, 900, BN.size))) * 0.62 * ul;
      ctx.save();
      shadow(ctx, f, rgba(color, 0.9 * f.brand.glow), 20);
      roundRect(ctx, s.w / 2 - nw / 2, y + BN.size * 0.98 + 6, nw, 12, 6);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.restore();
    }
    if (bool(f, "sparks") && land > 0 && land < 520) {
      const k = land / 520;
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineCap = "round";
      shadow(ctx, f, rgba(color, 0.9), 12);
      for (let i = 0; i < 12; i++) {
        const ang = (i / 12) * Math.PI * 2 + rand(i) * 0.4;
        const r0 = s.w * 0.36 + easeOutCubic(k) * 120;
        const len = 46 * (1 - k);
        const ry = 0.42;
        ctx.globalAlpha = 1 - k;
        ctx.lineWidth = 7 * (1 - k) + 1;
        ctx.beginPath();
        ctx.moveTo(s.w / 2 + Math.cos(ang) * r0, cy + Math.sin(ang) * r0 * ry);
        ctx.lineTo(s.w / 2 + Math.cos(ang) * (r0 + len), cy + Math.sin(ang) * (r0 + len) * ry);
        ctx.stroke();
      }
      ctx.restore();
    }
  },
};

// -- hook title -----------------------------------------------------------------------------

interface Placed {
  text: string;
  hi: boolean;
  x: number;
  w: number;
  line: number;
}

const HT = { maxW: 900, gap: 0.28, lineH: 1.22 };

function layoutWords(ctx: Ctx2D, f: Frame): { words: Placed[]; lines: number[]; size: number } {
  const size = num(f, "size", 76);
  const upper = f.p.uppercase !== false;
  const words = richWords(str(f, "text"));
  const fnt = font(f.brand.font_display, 900, size);
  const space = size * HT.gap;
  const placed: Placed[] = [];
  const lines: number[] = [0];
  let x = 0;
  let line = 0;
  for (const w of words) {
    const text = upper ? w.text.toUpperCase() : w.text;
    const ww = textWidth(ctx, text, fnt);
    // Polish typography: never leave a one-letter word at the end of a line.
    if (x > 0 && x + ww > HT.maxW) {
      const prev = placed[placed.length - 1];
      line += 1;
      lines.push(0);
      x = 0;
      if (prev && prev.text.length === 1 && prev.line === line - 1) {
        prev.line = line;
        prev.x = 0;
        lines[line - 1] -= prev.w + space;
        x = prev.w + space;
      }
    }
    placed.push({ text, hi: w.hi, x, w: ww, line });
    x += ww + space;
    lines[line] = x - space;
  }
  return { words: placed, lines, size };
}

export const hookTitle: Template = {
  id: "hook_title",
  designW: 980,
  pad: 70,
  params: [
    { key: "text", kind: "textarea", default: "Nikt wam *tego* nie powie" },
    { key: "style", kind: "select", default: "box", options: ["box", "marker", "plain"] },
    { key: "size", kind: "number", default: 76, min: 40, max: 140, step: 2 },
    { key: "uppercase", kind: "bool", default: true },
  ],
  defaults: { w: 0.9, duration_ms: 2400, anim_in: "none", anim_out: "fade", idle: "none" },
  size(ctx, f) {
    const { lines, size } = layoutWords(ctx, f);
    const padX = size * 0.45;
    return { w: Math.max(...lines, 100) + padX * 2, h: lines.length * size * HT.lineH + size * 0.3 };
  },
  draw(ctx, f, s) {
    const t = f.t;
    const { words, lines, size } = layoutWords(ctx, f);
    const style = str(f, "style");
    const lh = size * HT.lineH;
    const padX = size * 0.45;
    const fnt = font(f.brand.font_display, 900, size);
    // Line boxes wipe in, then words pop one by one.
    if (style === "box") {
      lines.forEach((lw, i) => {
        const u = easeOutCubic(span(t, i * 110, 300));
        if (u <= 0) return;
        const w = (lw + padX * 2) * u;
        const x = (s.w - lw - padX * 2) / 2;
        ctx.save();
        shadow(ctx, f, `rgba(0,0,0,${0.5 * f.brand.shadow})`, 24, 8);
        roundRect(ctx, x, size * 0.15 + i * lh, w, lh - 6, cardRadiusSmall(f));
        ctx.fillStyle = rgba(f.brand.card_color, 0.9);
        ctx.fill();
        ctx.restore();
      });
    }
    words.forEach((w, i) => {
      const start = 90 + i * 75;
      const k = spring(span(t, start, 420), 0.5, 10);
      if (k <= 0.001) return;
      const lw = lines[w.line];
      const x = (s.w - lw) / 2 + w.x + w.w / 2;
      const y = size * 0.15 + w.line * lh + lh / 2 - 3;
      ctx.save();
      ctx.translate(x, y + (1 - k) * 30);
      ctx.scale(0.6 + 0.4 * k, 0.6 + 0.4 * k);
      ctx.globalAlpha = clamp(k * 2.5);
      if (w.hi && style === "marker") {
        const m = easeOutCubic(span(t, start + 120, 260));
        ctx.save();
        ctx.rotate(-0.03);
        roundRect(ctx, -w.w / 2 - size * 0.16, -size * 0.58, (w.w + size * 0.32) * m, size * 1.1, 10);
        ctx.fillStyle = f.brand.accent;
        ctx.fill();
        ctx.restore();
      }
      ctx.font = fnt;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      if (style !== "box") {
        ctx.lineJoin = "round";
        ctx.lineWidth = size * 0.16;
        ctx.strokeStyle = "rgba(8,10,16,0.95)";
        if (!(w.hi && style === "marker")) {
          shadow(ctx, f, "rgba(0,0,0,0.6)", 14, 4);
          ctx.strokeText(w.text, 0, 4);
          noShadow(ctx);
        }
      }
      ctx.fillStyle = w.hi ? (style === "marker" ? onColor(f.brand.accent) : f.brand.accent) : f.brand.text;
      ctx.fillText(w.text, 0, 4);
      ctx.restore();
    });
  },
};

const cardRadiusSmall = (f: Frame) => 6 + 14 * f.brand.radius;

// -- word stamp -----------------------------------------------------------------------------

const WS = { size: 92, padX: 40, padY: 22, icon: 78 };

function drawIcon(ctx: Ctx2D, kind: string, cx: number, cy: number, s: number, color: string): void {
  ctx.save();
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  ctx.lineWidth = s * 0.14;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  if (kind === "up" || kind === "down") triangle(ctx, cx, cy, s * 0.95, kind === "up");
  else if (kind === "warn") {
    ctx.beginPath();
    ctx.moveTo(cx, cy - s * 0.5);
    ctx.lineTo(cx + s * 0.55, cy + s * 0.45);
    ctx.lineTo(cx - s * 0.55, cy + s * 0.45);
    ctx.closePath();
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(cx, cy - s * 0.16);
    ctx.lineTo(cx, cy + s * 0.14);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(cx, cy + s * 0.3, s * 0.06, 0, Math.PI * 2);
    ctx.fill();
  } else if (kind === "check") {
    ctx.beginPath();
    ctx.moveTo(cx - s * 0.4, cy);
    ctx.lineTo(cx - s * 0.1, cy + s * 0.3);
    ctx.lineTo(cx + s * 0.45, cy - s * 0.35);
    ctx.stroke();
  } else if (kind === "cross") {
    ctx.beginPath();
    ctx.moveTo(cx - s * 0.35, cy - s * 0.35);
    ctx.lineTo(cx + s * 0.35, cy + s * 0.35);
    ctx.moveTo(cx + s * 0.35, cy - s * 0.35);
    ctx.lineTo(cx - s * 0.35, cy + s * 0.35);
    ctx.stroke();
  }
  ctx.restore();
}

export const wordStamp: Template = {
  id: "word_stamp",
  designW: 560,
  pad: 70,
  params: [
    { key: "text", kind: "text", default: "UWAGA" },
    { key: "color", kind: "select", default: "down", options: COLORS },
    {
      key: "icon",
      kind: "select",
      default: "warn",
      options: ["none", "up", "down", "warn", "check", "cross"],
    },
    { key: "shape", kind: "select", default: "stamp", options: ["stamp", "tag"] },
  ],
  defaults: { w: 0.5, duration_ms: 1600, anim_in: "stamp", anim_out: "fade", idle: "none", rotation: -6 },
  size(ctx, f) {
    const tw = textWidth(ctx, str(f, "text").toUpperCase(), font(f.brand.font_display, 900, WS.size));
    const icon = str(f, "icon") !== "none" ? WS.icon + 20 : 0;
    return { w: tw + icon + WS.padX * 2, h: WS.size * 1.05 + WS.padY * 2 };
  },
  draw(ctx, f, s) {
    const color = colorOf(f.p.color, f.brand);
    const tag = str(f, "shape") === "tag";
    const r = 8 + 10 * f.brand.radius;
    ctx.save();
    shadow(ctx, f, `rgba(0,0,0,${0.55 * f.brand.shadow})`, 26, 8);
    roundRect(ctx, 0, 0, s.w, s.h, r);
    ctx.fillStyle = tag ? color : "rgba(8,10,16,0.55)";
    ctx.fill();
    noShadow(ctx);
    if (!tag) {
      shadow(ctx, f, rgba(color, 0.8 * f.brand.glow), 18);
      ctx.strokeStyle = color;
      ctx.lineWidth = 7;
      roundRect(ctx, 3.5, 3.5, s.w - 7, s.h - 7, r);
      ctx.stroke();
      noShadow(ctx);
      ctx.lineWidth = 2.5;
      roundRect(ctx, 14, 14, s.w - 28, s.h - 28, Math.max(2, r - 8));
      ctx.stroke();
    }
    const fg = tag ? onColor(color) : color;
    let x = WS.padX;
    const icon = str(f, "icon");
    if (icon !== "none") {
      drawIcon(ctx, icon, x + WS.icon / 2, s.h / 2, WS.icon, fg);
      x += WS.icon + 20;
    }
    ctx.font = font(f.brand.font_display, 900, WS.size);
    ctx.textBaseline = "middle";
    ctx.fillStyle = fg;
    if (!tag) textShadow(ctx, f);
    ctx.fillText(str(f, "text").toUpperCase(), x, s.h / 2 + 4);
    ctx.restore();
  },
};

// -- lower third ----------------------------------------------------------------------------

const LT = { title: 50, sub: 30, padX: 28, bar: 10 };

export const lowerThird: Template = {
  id: "lower_third",
  designW: 760,
  pad: 50,
  params: [
    { key: "title", kind: "text", default: "Obserwuj po więcej" },
    { key: "subtitle", kind: "text", default: "Nowa analiza codziennie" },
  ],
  defaults: { w: 0.66, duration_ms: 3500, anim_in: "none", anim_out: "wipe", idle: "none" },
  size(ctx, f) {
    const tw = textWidth(ctx, str(f, "title"), font(f.brand.font_display, 900, LT.title));
    const sw = str(f, "subtitle")
      ? textWidth(ctx, str(f, "subtitle"), font(f.brand.font_body, 600, LT.sub))
      : 0;
    const h1 = LT.title * 1.5;
    const h2 = sw ? LT.sub * 1.6 : 0;
    return { w: LT.bar + 14 + Math.max(tw, sw) + LT.padX * 2, h: h1 + (h2 ? h2 + 8 : 0) };
  },
  draw(ctx, f, s: Size) {
    const t = f.t;
    const h1 = LT.title * 1.5;
    const h2 = LT.sub * 1.6;
    const bar = easeOutCubic(span(t, 0, 260));
    ctx.save();
    shadow(ctx, f, rgba(f.brand.accent, 0.8 * f.brand.glow), 16);
    ctx.fillStyle = f.brand.accent;
    roundRect(ctx, 0, (s.h * (1 - bar)) / 2, LT.bar, s.h * bar, LT.bar / 2);
    ctx.fill();
    ctx.restore();
    const x0 = LT.bar + 14;
    const tw = textWidth(ctx, str(f, "title"), font(f.brand.font_display, 900, LT.title)) + LT.padX * 2;
    const u1 = easeInOutCubic(span(t, 140, 420));
    if (u1 > 0) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(x0, 0, tw * u1, h1);
      ctx.clip();
      card(ctx, f, x0, 0, tw, h1);
      ctx.fillStyle = f.brand.text;
      ctx.font = font(f.brand.font_display, 900, LT.title);
      ctx.textBaseline = "middle";
      ctx.fillText(str(f, "title"), x0 + LT.padX - (1 - u1) * 40, h1 / 2 + 3);
      ctx.restore();
    }
    const sub = str(f, "subtitle");
    const u2 = easeInOutCubic(span(t, 380, 420));
    if (sub && u2 > 0) {
      ctx.font = font(f.brand.font_body, 600, LT.sub);
      const sw = ctx.measureText(sub).width + LT.padX * 2;
      ctx.save();
      ctx.beginPath();
      ctx.rect(x0, h1 + 8, sw * u2, h2);
      ctx.clip();
      roundRect(ctx, x0, h1 + 8, sw, h2, 6 + 8 * f.brand.radius);
      ctx.fillStyle = f.brand.accent;
      ctx.fill();
      ctx.fillStyle = onColor(f.brand.accent);
      ctx.textBaseline = "middle";
      ctx.fillText(sub, x0 + LT.padX, h1 + 8 + h2 / 2 + 2);
      ctx.restore();
    }
  },
};
