/** Drawing primitives shared by the templates (all in design units). */

import { clamp } from "./ease";
import type { Brand, Ctx2D, Frame, ImageLike } from "./types";

export function rgba(hex: string, a: number): string {
  let h = hex.replace("#", "");
  if (h.length === 3) h = h.replace(/./g, (c) => c + c);
  const n = Number.parseInt(h.slice(0, 6), 16);
  if (Number.isNaN(n)) return `rgba(255,255,255,${a})`;
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${clamp(a)})`;
}

/** Relative luminance 0..1 (to pick dark or light text on a colour). */
export function luminance(hex: string): number {
  const h = hex.replace("#", "").padEnd(6, "0");
  const c = [0, 2, 4].map((i) => {
    const v = Number.parseInt(h.slice(i, i + 2), 16) / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}

export const onColor = (bg: string) => (luminance(bg) > 0.45 ? "#0B0D12" : "#FFFFFF");

export function font(family: string, weight: number, size: number): string {
  // Bebas Neue has a single (already heavy) weight: never let the browser fake a bolder one.
  if (family === "Bebas Neue") return `400 ${size * 1.12}px "Bebas Neue", "Arial Narrow", sans-serif`;
  return `${weight} ${size}px "${family}", "Segoe UI", Arial, sans-serif`;
}

/** Canvas shadows ignore the transform: scale them to device pixels. */
export function shadow(ctx: Ctx2D, f: Frame, color: string, blur: number, offY = 0): void {
  ctx.shadowColor = color;
  ctx.shadowBlur = blur * f.px;
  ctx.shadowOffsetX = 0;
  ctx.shadowOffsetY = offY * f.px;
}

export function noShadow(ctx: Ctx2D): void {
  ctx.shadowColor = "transparent";
  ctx.shadowBlur = 0;
  ctx.shadowOffsetX = 0;
  ctx.shadowOffsetY = 0;
}

export function roundRect(ctx: Ctx2D, x: number, y: number, w: number, h: number, r: number): void {
  const rr = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

export const cardRadius = (b: Brand, h: number) => b.radius * Math.min(h, 140) * 0.42;

/** Card background in the brand's style. ``shine`` 0..1 sweeps a light band across it. */
export function card(
  ctx: Ctx2D,
  f: Frame,
  x: number,
  y: number,
  w: number,
  h: number,
  opts: { shine?: number; tint?: string } = {},
): void {
  const b = f.brand;
  const r = cardRadius(b, h);
  if (b.card === "minimal") return;
  ctx.save();
  roundRect(ctx, x, y, w, h, r);
  shadow(ctx, f, `rgba(0,0,0,${0.55 * b.shadow})`, 38, 14);
  if (b.card === "solid") {
    ctx.fillStyle = b.card_color;
    ctx.fill();
  } else if (b.card === "neon") {
    ctx.fillStyle = rgba(b.card_color, 0.82);
    ctx.fill();
  } else {
    ctx.fillStyle = rgba(b.card_color, 0.66);
    ctx.fill();
  }
  noShadow(ctx);
  ctx.clip();
  if (b.card === "glass") {
    const g = ctx.createLinearGradient(x, y, x + w * 0.4, y + h);
    g.addColorStop(0, "rgba(255,255,255,0.20)");
    g.addColorStop(0.5, "rgba(255,255,255,0.06)");
    g.addColorStop(1, "rgba(255,255,255,0.02)");
    ctx.fillStyle = g;
    ctx.fillRect(x, y, w, h);
  }
  if (opts.tint) {
    const g = ctx.createLinearGradient(x, y, x + w, y);
    g.addColorStop(0, rgba(opts.tint, 0.22));
    g.addColorStop(0.6, rgba(opts.tint, 0));
    ctx.fillStyle = g;
    ctx.fillRect(x, y, w, h);
  }
  if (b.card === "solid") {
    ctx.fillStyle = b.accent;
    ctx.fillRect(x, y, 9, h);
  }
  const s = opts.shine ?? 0;
  if (s > 0 && s < 1) {
    const cx = x - w * 0.3 + w * 1.6 * s;
    const g = ctx.createLinearGradient(cx - 90, y, cx + 90, y + h * 0.4);
    g.addColorStop(0, "rgba(255,255,255,0)");
    g.addColorStop(0.5, "rgba(255,255,255,0.22)");
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g;
    ctx.fillRect(x, y, w, h);
  }
  ctx.restore();
  ctx.save();
  roundRect(ctx, x + 1, y + 1, w - 2, h - 2, r);
  if (b.card === "neon") {
    shadow(ctx, f, rgba(b.accent, 0.9), 22 * b.glow * (0.75 + 0.25 * f.pulse));
    ctx.strokeStyle = b.accent;
    ctx.lineWidth = 3.5;
  } else if (b.card === "glass") {
    ctx.strokeStyle = "rgba(255,255,255,0.26)";
    ctx.lineWidth = 2;
  } else {
    ctx.strokeStyle = "rgba(255,255,255,0.08)";
    ctx.lineWidth = 2;
  }
  ctx.stroke();
  ctx.restore();
}

/** Text shadow so text stays readable over busy video (stronger without a card). */
export function textShadow(ctx: Ctx2D, f: Frame, strong = false): void {
  const minimal = f.brand.card === "minimal";
  shadow(
    ctx,
    f,
    `rgba(0,0,0,${minimal || strong ? 0.85 : 0.45})`,
    minimal || strong ? 16 : 8,
    minimal ? 4 : 2,
  );
}

/** Round logo (or a coin disk with the symbol when there is no logo). */
export function coinDisk(
  ctx: Ctx2D,
  f: Frame,
  cx: number,
  cy: number,
  r: number,
  img: ImageLike | null,
  symbol: string,
  color: string,
  spin = 1,
): void {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.scale(Math.max(0.04, Math.abs(spin)), 1);
  shadow(ctx, f, rgba(color, 0.85 * f.brand.glow), 30 * f.brand.glow * (0.7 + 0.3 * f.pulse));
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, Math.PI * 2);
  if (img) {
    ctx.fillStyle = "rgba(255,255,255,0.95)";
    ctx.fill();
    noShadow(ctx);
    ctx.save();
    ctx.clip();
    const k = (2 * r) / Math.max(img.width, img.height);
    ctx.drawImage(img.source, -img.width * k * 0.5, -img.height * k * 0.5, img.width * k, img.height * k);
    ctx.restore();
  } else {
    const g = ctx.createRadialGradient(-r * 0.35, -r * 0.4, r * 0.1, 0, 0, r);
    g.addColorStop(0, rgba(color, 1));
    g.addColorStop(1, shade(color, -0.35));
    ctx.fillStyle = g;
    ctx.fill();
    noShadow(ctx);
    ctx.fillStyle = onColor(color);
    const sym = symbol.slice(0, 4).toUpperCase();
    ctx.font = font(f.brand.font_display, 900, r * (sym.length <= 1 ? 1.2 : sym.length <= 3 ? 0.62 : 0.5));
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(sym === "BTC" ? "₿" : sym, 0, r * 0.05);
  }
  noShadow(ctx);
  ctx.beginPath();
  ctx.arc(0, 0, r - 1, 0, Math.PI * 2);
  ctx.strokeStyle = "rgba(255,255,255,0.55)";
  ctx.lineWidth = 2.5;
  ctx.stroke();
  ctx.restore();
}

/** Darken (amount < 0) or lighten a hex colour. */
export function shade(hex: string, amount: number): string {
  const h = hex.replace("#", "").padEnd(6, "0");
  const ch = [0, 2, 4].map((i) => Number.parseInt(h.slice(i, i + 2), 16));
  const out = ch.map((c) => Math.round(amount < 0 ? c * (1 + amount) : c + (255 - c) * amount));
  return `#${out.map((c) => clamp(c, 0, 255).toString(16).padStart(2, "0")).join("")}`;
}

/** Pill with text; returns its width. ``x`` is the left edge, ``cy`` the vertical centre. */
export function pill(
  ctx: Ctx2D,
  f: Frame,
  x: number,
  cy: number,
  text: string,
  color: string,
  size: number,
  filled = false,
): number {
  ctx.font = font(f.brand.font_body, 800, size);
  const tw = ctx.measureText(text).width;
  const ph = size * 1.55;
  const pw = tw + size * 1.1;
  ctx.save();
  roundRect(ctx, x, cy - ph / 2, pw, ph, ph / 2);
  ctx.fillStyle = filled ? color : rgba(color, 0.2);
  ctx.fill();
  if (!filled) {
    ctx.strokeStyle = rgba(color, 0.6);
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  ctx.fillStyle = filled ? onColor(color) : shade(color, 0.25);
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x + size * 0.55, cy + size * 0.04);
  ctx.restore();
  return pw;
}

/** Triangle arrow (up / down) used in change pills and badges. */
export function triangle(ctx: Ctx2D, cx: number, cy: number, s: number, up: boolean): void {
  ctx.beginPath();
  if (up) {
    ctx.moveTo(cx, cy - s * 0.55);
    ctx.lineTo(cx + s * 0.6, cy + s * 0.45);
    ctx.lineTo(cx - s * 0.6, cy + s * 0.45);
  } else {
    ctx.moveTo(cx, cy + s * 0.55);
    ctx.lineTo(cx + s * 0.6, cy - s * 0.45);
    ctx.lineTo(cx - s * 0.6, cy - s * 0.45);
  }
  ctx.closePath();
  ctx.fill();
}

export function colorOf(name: unknown, b: Brand): string {
  switch (name) {
    case "up":
      return b.up;
    case "down":
      return b.down;
    case "white":
      return "#FFFFFF";
    case "accent":
    case undefined:
    case null:
    case "":
      return b.accent;
    default:
      return typeof name === "string" && name.startsWith("#") ? name : b.accent;
  }
}

const silhouettes = new WeakMap<object, Map<string, CanvasImageSource>>();

/** The picture's shape filled with one colour (cached per picture and colour), for outlines of
 * cut-out photos ("sticker" look). */
export function silhouette(im: ImageLike, color: string): CanvasImageSource {
  const key = im.source as object;
  let byColor = silhouettes.get(key);
  if (!byColor) {
    byColor = new Map();
    silhouettes.set(key, byColor);
  }
  const hit = byColor.get(color);
  if (hit) return hit;
  const w = Math.max(1, Math.round(im.width));
  const h = Math.max(1, Math.round(im.height));
  const c: OffscreenCanvas | HTMLCanvasElement =
    typeof OffscreenCanvas !== "undefined" ? new OffscreenCanvas(w, h) : document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d") as OffscreenCanvasRenderingContext2D | CanvasRenderingContext2D;
  g.drawImage(im.source, 0, 0, w, h);
  g.globalCompositeOperation = "source-in";
  g.fillStyle = color;
  g.fillRect(0, 0, w, h);
  byColor.set(color, c);
  return c;
}
