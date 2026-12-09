/** Card templates: price card, coin badge, live crypto chart, library picture. */

import { clamp, easeInOut, easeInOutCubic, easeOutCubic, easeOutExpo, span, spring } from "../ease";
import { changeSign, countText, parseNumber } from "../format";
import {
  card,
  coinDisk,
  font,
  noShadow,
  pill,
  rgba,
  roundRect,
  shadow,
  silhouette,
  textShadow,
  triangle,
} from "../paint";
import type { Ctx2D, Frame, ImageLike, Size, Template } from "../types";
import { bool, str, textWidth, tracking } from "./util";

const logo = (f: Frame): ImageLike | null => (f.assetId ? f.assets.image(f.assetId, "main") : null);

/** Coin flips in like a coin (scaleX from -1 to 1) during the entrance. */
const spinOf = (t: number) => Math.cos(Math.PI * (1 - easeOutCubic(span(t, 0, 750))));

// -- price card ---------------------------------------------------------------------------

const PC = { pad: 30, r: 58, name: 27, price: 76, pill: 27, gap: 26 };

function changeText(f: Frame): { text: string; sign: -1 | 0 | 1 } {
  const ch = str(f, "change").trim();
  if (!ch) return { text: "", sign: 0 };
  const label = str(f, "change_label").trim();
  const clean = ch.replace(/^[+▲↑▼↓]/u, "").trim();
  const sign = changeSign(ch);
  return { text: `${clean}${label ? ` ${label}` : ""}`, sign };
}

export const priceCard: Template = {
  id: "price_card",
  designW: 620,
  pad: 60,
  params: [
    { key: "symbol", kind: "text", default: "BTC" },
    { key: "name", kind: "text", default: "Bitcoin" },
    { key: "price", kind: "text", default: "82 000 $" },
    { key: "change", kind: "text", default: "+3,4%" },
    { key: "change_label", kind: "text", default: "24h" },
    { key: "count", kind: "bool", default: true },
  ],
  defaults: {
    w: 0.52,
    duration_ms: 3200,
    anim_in: "slide_right",
    anim_out: "slide_left",
    idle: "float",
    rotation: -2,
  },
  size(ctx, f) {
    const nameW = textWidth(ctx, str(f, "name").toUpperCase(), font(f.brand.font_body, 700, PC.name), 3);
    const priceW = textWidth(ctx, str(f, "price"), font(f.brand.font_display, 900, PC.price));
    const ch = changeText(f);
    const pillW = ch.text
      ? textWidth(ctx, ch.text, font(f.brand.font_body, 800, PC.pill)) + PC.pill * 2.3
      : 0;
    const content = Math.max(nameW, priceW, pillW, 180);
    const h = PC.pad * 2 + PC.name * 1.2 + 6 + PC.price + 14 + (ch.text ? PC.pill * 1.55 : 0);
    return { w: PC.pad * 2 + PC.r * 2 + PC.gap + content + 8, h };
  },
  draw(ctx, f, s) {
    const t = f.t;
    card(ctx, f, 0, 0, s.w, s.h, { shine: span(t, 380, 900) });
    const cy = s.h / 2;
    coinDisk(ctx, f, PC.pad + PC.r, cy, PC.r, logo(f), str(f, "symbol"), f.brand.accent, spinOf(t));
    const x0 = PC.pad + PC.r * 2 + PC.gap;
    let y = PC.pad;
    // Name slides in, the price counts up, then the change pill pops.
    const a1 = easeOutCubic(span(t, 80, 380));
    ctx.save();
    ctx.globalAlpha = a1;
    ctx.fillStyle = rgba(f.brand.text, 0.72);
    ctx.font = font(f.brand.font_body, 700, PC.name);
    tracking(ctx, 3);
    ctx.textBaseline = "top";
    ctx.fillText(str(f, "name").toUpperCase(), x0 + (1 - a1) * -24, y);
    ctx.restore();
    y += PC.name * 1.2 + 6;
    const price = str(f, "price");
    const counting = f.p.count !== false && parseNumber(price) !== null;
    const u = counting ? easeOutExpo(span(t, 140, 1000)) : 1;
    ctx.save();
    ctx.globalAlpha = easeOutCubic(span(t, 120, 250));
    textShadow(ctx, f);
    ctx.fillStyle = f.brand.text;
    ctx.font = font(f.brand.font_display, 900, PC.price);
    ctx.textBaseline = "top";
    ctx.fillText(countText(price, u), x0, y);
    ctx.restore();
    y += PC.price + 14;
    const ch = changeText(f);
    if (ch.text) {
      const k = spring(span(t, 520, 500), 0.45, 11);
      if (k > 0.01) {
        const color = ch.sign < 0 ? f.brand.down : f.brand.up;
        const ph = PC.pill * 1.55;
        ctx.save();
        ctx.translate(x0, y + ph / 2);
        ctx.scale(k, k);
        ctx.globalAlpha = clamp(k * 2);
        const w = pill(ctx, f, 0, 0, `   ${ch.text}`, color, PC.pill);
        ctx.fillStyle = color;
        triangle(ctx, PC.pill * 0.95, 0, PC.pill * 0.62, ch.sign >= 0);
        ctx.restore();
        void w;
      }
    }
  },
};

// -- coin badge ---------------------------------------------------------------------------

const CB = { pad: 22, r: 46, sym: 56, name: 22 };

export const coinBadge: Template = {
  id: "coin_badge",
  designW: 420,
  pad: 60,
  params: [
    { key: "symbol", kind: "text", default: "ETH" },
    { key: "name", kind: "text", default: "Ethereum" },
  ],
  defaults: { w: 0.34, duration_ms: 2400, anim_in: "pop", anim_out: "pop", idle: "float" },
  size(ctx, f) {
    const symW = textWidth(ctx, str(f, "symbol").toUpperCase(), font(f.brand.font_display, 900, CB.sym));
    const nameW = str(f, "name")
      ? textWidth(ctx, str(f, "name").toUpperCase(), font(f.brand.font_body, 700, CB.name), 2)
      : 0;
    return { w: CB.pad * 2 + CB.r * 2 + 22 + Math.max(symW, nameW) + 10, h: CB.pad * 2 + CB.r * 2 };
  },
  draw(ctx, f, s) {
    card(ctx, f, 0, 0, s.w, s.h, { shine: span(f.t, 300, 800) });
    coinDisk(ctx, f, CB.pad + CB.r, s.h / 2, CB.r, logo(f), str(f, "symbol"), f.brand.accent, spinOf(f.t));
    const x0 = CB.pad + CB.r * 2 + 22;
    const hasName = !!str(f, "name");
    ctx.save();
    textShadow(ctx, f);
    ctx.fillStyle = f.brand.text;
    ctx.font = font(f.brand.font_display, 900, CB.sym);
    ctx.textBaseline = "middle";
    const a = easeOutCubic(span(f.t, 120, 350));
    ctx.globalAlpha = a;
    ctx.fillText(str(f, "symbol").toUpperCase(), x0 + (1 - a) * -20, s.h / 2 - (hasName ? 12 : -2));
    if (hasName) {
      ctx.fillStyle = rgba(f.brand.text, 0.7);
      ctx.font = font(f.brand.font_body, 700, CB.name);
      tracking(ctx, 2);
      ctx.fillText(str(f, "name").toUpperCase(), x0 + (1 - a) * -20, s.h / 2 + 30);
    }
    ctx.restore();
  },
};

// -- live crypto chart ------------------------------------------------------------------

interface ChartData {
  prices: [number, number][];
  days?: string | number;
  vs?: string;
  coin?: string;
}

const CH = { w: 860, h: 520, pad: 32, head: 120 };

function chartData(f: Frame): ChartData | null {
  if (!f.assetId) return null;
  const d = f.assets.data(f.assetId) as ChartData | null;
  return d && Array.isArray(d.prices) && d.prices.length > 2 ? d : null;
}

function downsample(prices: [number, number][], n: number): number[] {
  if (prices.length <= n) return prices.map((p) => p[1]);
  const out: number[] = [];
  for (let i = 0; i < n; i++) out.push(prices[Math.round((i * (prices.length - 1)) / (n - 1))][1]);
  return out;
}

export function fmtPrice(v: number, vs = "usd"): string {
  const decimals = v >= 1000 ? 0 : v >= 1 ? 2 : 4;
  const s = v.toFixed(decimals).replace(".", ",");
  const [i, d] = s.split(",");
  const grouped = i.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  const cur = vs.toLowerCase() === "usd" ? " $" : vs.toLowerCase() === "pln" ? " zł" : ` ${vs.toUpperCase()}`;
  return `${grouped}${d ? `,${d}` : ""}${cur}`;
}

export const chart: Template = {
  id: "chart",
  designW: CH.w,
  pad: 50,
  params: [
    { key: "title", kind: "text", default: "" },
    { key: "period", kind: "text", default: "" },
  ],
  defaults: { w: 0.84, duration_ms: 5000, anim_in: "slide_up", anim_out: "fade", idle: "none" },
  size(ctx, f) {
    if (!chartData(f)) return image.size(ctx, f);
    return { w: CH.w, h: CH.h };
  },
  draw(ctx, f, s) {
    const data = chartData(f);
    if (!data) {
      image.draw(ctx, f, s);
      return;
    }
    const t = f.t;
    const vals = downsample(data.prices, 160);
    const first = vals[0];
    const last = vals[vals.length - 1];
    const up = last >= first;
    const color = up ? f.brand.up : f.brand.down;
    card(ctx, f, 0, 0, s.w, s.h, { tint: color });
    const P = CH.pad;
    // Header: title + period, live price at the drawing head, change pill at the end.
    const title = str(f, "title") || (f.assetId ? "" : "");
    const period = str(f, "period") || (data.days ? `${data.days} dni` : "");
    ctx.save();
    textShadow(ctx, f);
    ctx.textBaseline = "top";
    ctx.fillStyle = rgba(f.brand.text, 0.75);
    ctx.font = font(f.brand.font_body, 700, 26);
    tracking(ctx, 2);
    ctx.fillText([title, period].filter(Boolean).join(" · ").toUpperCase(), P, P);
    ctx.restore();

    const d = easeInOutCubic(span(t, 150, 1400));
    const x0 = P;
    const x1 = s.w - P;
    const y0 = CH.head + 10;
    const y1 = s.h - P;
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const range = hi - lo || 1;
    const X = (i: number) => x0 + ((x1 - x0) * i) / (vals.length - 1);
    const Y = (v: number) => y1 - ((v - lo) / range) * (y1 - y0) * 0.92 - (y1 - y0) * 0.04;
    const headF = d * (vals.length - 1);
    const hi0 = Math.floor(headF);
    const frac = headF - hi0;
    const headV = hi0 >= vals.length - 1 ? last : vals[hi0] + (vals[hi0 + 1] - vals[hi0]) * frac;
    const hx = x0 + (x1 - x0) * d;
    const hy = Y(headV);

    ctx.save();
    ctx.textBaseline = "top";
    textShadow(ctx, f);
    ctx.fillStyle = f.brand.text;
    ctx.font = font(f.brand.font_display, 900, 50);
    ctx.fillText(fmtPrice(d > 0 ? headV : first, data.vs), P, P + 36);
    ctx.restore();
    const pct = ((last - first) / first) * 100;
    const k = spring(span(t, 1350, 500), 0.45, 11);
    if (k > 0.01) {
      const label = `   ${Math.abs(pct).toFixed(1).replace(".", ",")}%`;
      ctx.save();
      ctx.font = font(f.brand.font_body, 800, 26);
      const pw = ctx.measureText(label).width + 26 * 1.1;
      ctx.translate(s.w - P - pw / 2, P + 60);
      ctx.scale(k, k);
      pill(ctx, f, -pw / 2, 0, label, color, 26);
      ctx.fillStyle = color;
      triangle(ctx, -pw / 2 + 26, 0, 16, up);
      ctx.restore();
    }

    // Grid
    ctx.save();
    ctx.strokeStyle = "rgba(255,255,255,0.07)";
    ctx.lineWidth = 1.5;
    for (let i = 0; i <= 3; i++) {
      const gy = y0 + ((y1 - y0) * i) / 3;
      ctx.beginPath();
      ctx.moveTo(x0, gy);
      ctx.lineTo(x1, gy);
      ctx.stroke();
    }
    ctx.restore();
    if (d <= 0) return;

    const path = (close: boolean) => {
      ctx.beginPath();
      ctx.moveTo(X(0), Y(vals[0]));
      for (let i = 1; i <= hi0 && i < vals.length; i++) ctx.lineTo(X(i), Y(vals[i]));
      ctx.lineTo(hx, hy);
      if (close) {
        ctx.lineTo(hx, y1);
        ctx.lineTo(X(0), y1);
        ctx.closePath();
      }
    };
    ctx.save();
    const g = ctx.createLinearGradient(0, y0, 0, y1);
    g.addColorStop(0, rgba(color, 0.38));
    g.addColorStop(1, rgba(color, 0));
    path(true);
    ctx.fillStyle = g;
    ctx.fill();
    path(false);
    shadow(ctx, f, rgba(color, 0.9 * f.brand.glow), 18);
    ctx.strokeStyle = color;
    ctx.lineWidth = 5;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.stroke();
    noShadow(ctx);
    // Head dot with a pulsing ring.
    const ring = (t % 1200) / 1200;
    ctx.beginPath();
    ctx.arc(hx, hy, 10 + 26 * ring, 0, Math.PI * 2);
    ctx.strokeStyle = rgba(color, 0.7 * (1 - ring));
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(hx, hy, 10, 0, Math.PI * 2);
    ctx.fillStyle = "#FFFFFF";
    shadow(ctx, f, rgba(color, 1), 16);
    ctx.fill();
    ctx.restore();
  },
};

// -- library picture ----------------------------------------------------------------------

const FRAME_PAD = 18;
const OUTLINE_W = 9; // design units of the 400-wide picture

function pictureOf(f: Frame): { base: ImageLike | null; reveal: ImageLike | null } {
  if (!f.assetId) return { base: null, reveal: null };
  const reveal = f.assets.image(f.assetId, "reveal");
  const base = reveal ? f.assets.image(f.assetId, "base") : f.assets.image(f.assetId, "main");
  return { base, reveal };
}

export const image: Template = {
  id: "image",
  designW: 400,
  pad: 50,
  params: [
    { key: "frame", kind: "select", default: "none", options: ["none", "card", "circle"] },
    { key: "shadow", kind: "bool", default: true },
    { key: "outline", kind: "select", default: "none", options: ["none", "white", "accent"] },
  ],
  defaults: { w: 0.26, duration_ms: 2200, anim_in: "pop", anim_out: "fade", idle: "float" },
  size(_ctx, f): Size {
    const { base } = pictureOf(f);
    const fr = str(f, "frame");
    const ar = base ? base.height / base.width : 1;
    if (fr === "circle") return { w: 400, h: 400 };
    const inner = fr === "card" ? 400 - FRAME_PAD * 2 : 400;
    return { w: 400, h: inner * ar + (fr === "card" ? FRAME_PAD * 2 : 0) };
  },
  draw(ctx: Ctx2D, f, s) {
    const { base, reveal } = pictureOf(f);
    const fr = str(f, "frame");
    if (fr === "card") card(ctx, f, 0, 0, s.w, s.h);
    if (!base) {
      ctx.save();
      roundRect(ctx, 0, 0, s.w, s.h, 24);
      ctx.fillStyle = "rgba(255,255,255,0.08)";
      ctx.fill();
      ctx.restore();
      return;
    }
    ctx.save();
    let x = 0;
    let y = 0;
    let w = s.w;
    let h = s.h;
    if (fr === "card") {
      x = y = FRAME_PAD;
      w -= FRAME_PAD * 2;
      h -= FRAME_PAD * 2;
    }
    if (fr === "circle") {
      ctx.beginPath();
      ctx.arc(s.w / 2, s.h / 2, s.w / 2, 0, Math.PI * 2);
      if (bool(f, "shadow")) shadow(ctx, f, `rgba(0,0,0,${0.6 * f.brand.shadow})`, 30, 10);
      ctx.fillStyle = "#FFFFFF";
      ctx.fill();
      noShadow(ctx);
      ctx.clip();
      const k = Math.max(s.w / base.width, s.h / base.height);
      w = base.width * k;
      h = base.height * k;
      x = (s.w - w) / 2;
      y = (s.h - h) / 2;
    } else if (bool(f, "shadow") && fr !== "card") {
      shadow(ctx, f, `rgba(0,0,0,${0.6 * f.brand.shadow})`, 26, 10);
    }
    const ol = fr === "none" ? str(f, "outline") : "none";
    if (ol !== "none") {
      // Sticker look for cut-out photos: the shape in one colour, stamped around the picture.
      const sil = silhouette(base, ol === "accent" ? f.brand.accent : "#FFFFFF");
      const r = OUTLINE_W;
      for (let i = 0; i < 16; i++) {
        const an = (i / 16) * Math.PI * 2;
        ctx.drawImage(sil, x + Math.cos(an) * r, y + Math.sin(an) * r, w, h);
        if (i === 0) noShadow(ctx);
      }
    }
    ctx.drawImage(base.source, x, y, w, h);
    noShadow(ctx);
    if (reveal) {
      // v1 charts: the line layer is revealed left to right.
      const u = f.animIn === "draw" ? easeInOut(span(f.t, 0, Math.min(1400, f.dur * 0.7))) : 1;
      if (u > 0) {
        ctx.drawImage(reveal.source, 0, 0, reveal.width * u, reveal.height, x, y, w * u, h);
      }
    }
    ctx.restore();
  },
};
