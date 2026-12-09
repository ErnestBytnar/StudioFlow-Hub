/** Technical-analysis chart (ADR 0007 §5): real candles of the minute the speaker talks about,
 * levels drawn at their price, MACD or RSI under the chart, an ATH crown and volume. */

import { easeInOutCubic, easeOutCubic, span, spring } from "../ease";
import { card, font, noShadow, pill, rgba, roundRect, shadow, textShadow, triangle } from "../paint";
import { macd, niceTicks, type OhlcData, parseLevels, peak, rsi } from "../ta";
import type { Ctx2D, Frame, Template } from "../types";
import { fmtPrice, image } from "./cards";
import { bool, num, str, tracking } from "./util";

const TA = { w: 860, main: 560, panel: 190, pad: 30, head: 118, axis: 104, foot: 34 };
const DRAW_START = 200;
const DRAW_MS = 1500;

function ohlcOf(f: Frame): OhlcData | null {
  if (!f.assetId) return null;
  const d = f.assets.data(f.assetId) as OhlcData | null;
  return d && Array.isArray(d.candles) && d.candles.length >= 5 ? d : null;
}

const INTERVAL_PL: Record<string, string> = {
  "5m": "5 min",
  "15m": "15 min",
  "1h": "1 h",
  "4h": "4 h",
  "1d": "1 D",
};

function when(ms: number): string {
  const d = new Date(ms);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

function levelColor(label: string, f: Frame): string {
  const l = label.toLowerCase();
  if (/wsparc|support/.test(l)) return f.brand.up;
  if (/opór|opor|resist/.test(l)) return f.brand.down;
  return f.brand.accent;
}

export const chartTa: Template = {
  id: "chart_ta",
  designW: TA.w,
  pad: 50,
  params: [
    { key: "title", kind: "text", default: "" },
    { key: "levels", kind: "textarea", default: "" },
    { key: "indicator", kind: "select", default: "none", options: ["none", "macd", "rsi"] },
    { key: "visible", kind: "number", default: 40, min: 15, max: 300, step: 1 },
    { key: "volume", kind: "bool", default: true },
    { key: "ath", kind: "bool", default: true },
    { key: "source", kind: "bool", default: true },
  ],
  defaults: { w: 0.86, duration_ms: 6000, anim_in: "slide_up", anim_out: "fade", idle: "none" },
  size(ctx, f) {
    if (!ohlcOf(f)) return image.size(ctx, f);
    return { w: TA.w, h: TA.main + (str(f, "indicator") !== "none" ? TA.panel : 0) };
  },
  draw(ctx, f, s) {
    const data = ohlcOf(f);
    if (!data) {
      image.draw(ctx, f, s);
      return;
    }
    const all = data.candles;
    const n = Math.max(5, Math.min(all.length, Math.round(num(f, "visible", 40))));
    const first = all.length - n;
    const vis = all.slice(first);
    const closes = all.map((c) => c[4]);
    const last = vis[vis.length - 1];
    const upAll = last[4] >= vis[0][1];
    const color = upAll ? f.brand.up : f.brand.down;
    card(ctx, f, 0, 0, s.w, s.h, { tint: color });

    // -- layout and scales --------------------------------------------------------------------
    const P = TA.pad;
    const x0 = P;
    const x1 = s.w - TA.axis;
    const y0 = TA.head;
    const yv = TA.main - TA.foot; // bottom of the price area (volume sits inside its lower part)
    const levels = parseLevels(str(f, "levels"));
    let lo = Math.min(...vis.map((c) => c[3]));
    let hi = Math.max(...vis.map((c) => c[2]));
    const span0 = hi - lo || hi * 0.01 || 1;
    // Levels close to the chart widen the scale; far ones get an arrow at the edge.
    for (const l of levels) {
      if (l.price >= lo - span0 * 0.6 && l.price <= hi + span0 * 0.6) {
        lo = Math.min(lo, l.price);
        hi = Math.max(hi, l.price);
      }
    }
    const athPrice = data.ath?.price ?? null;
    const pk = peak(vis, athPrice);
    const showAth = bool(f, "ath") && athPrice !== null;
    if (showAth && !pk.isAth && athPrice !== null && athPrice <= hi + span0 * 0.35)
      hi = Math.max(hi, athPrice);
    const range = hi - lo || 1;
    const top = y0 + 16;
    const bottom = yv - 10;
    const Y = (p: number) => bottom - ((p - lo) / range) * (bottom - top);
    const cw = (x1 - x0) / n;
    const X = (i: number) => x0 + cw * (i + 0.5);

    // Candles appear left to right; the head candle grows from its open.
    const d = easeInOutCubic(span(f.t, DRAW_START, DRAW_MS));
    const head = d * n;
    const shown = Math.min(n, Math.ceil(head));
    const headC = vis[Math.max(0, shown - 1)];

    // -- header ------------------------------------------------------------------------------
    const title =
      str(f, "title") || `${data.name ?? data.symbol} · ${INTERVAL_PL[data.interval] ?? data.interval}`;
    ctx.save();
    textShadow(ctx, f);
    ctx.textBaseline = "top";
    ctx.fillStyle = rgba(f.brand.text, 0.75);
    ctx.font = font(f.brand.font_body, 700, 26);
    tracking(ctx, 2);
    ctx.fillText(title.toUpperCase(), P, P - 4);
    tracking(ctx, 0);
    ctx.fillStyle = f.brand.text;
    ctx.font = font(f.brand.font_display, 900, 50);
    ctx.fillText(fmtPrice(d > 0 ? headC[4] : vis[0][1]), P, P + 30);
    ctx.restore();
    const pct = ((last[4] - vis[0][1]) / vis[0][1]) * 100;
    const k = spring(span(f.t, DRAW_START + DRAW_MS - 100, 500), 0.45, 11);
    if (k > 0.01) {
      const label = `   ${Math.abs(pct).toFixed(1).replace(".", ",")}%`;
      ctx.save();
      ctx.font = font(f.brand.font_body, 800, 26);
      const pw = ctx.measureText(label).width + 26 * 1.1;
      ctx.translate(s.w - P - pw / 2, P + 52);
      ctx.scale(k, k);
      pill(ctx, f, -pw / 2, 0, label, color, 26);
      ctx.fillStyle = color;
      triangle(ctx, -pw / 2 + 26, 0, 16, upAll);
      ctx.restore();
    }

    // -- grid and price axis ------------------------------------------------------------------
    ctx.save();
    ctx.strokeStyle = "rgba(255,255,255,0.07)";
    ctx.lineWidth = 1.5;
    ctx.fillStyle = rgba(f.brand.text, 0.55);
    ctx.font = font(f.brand.font_body, 600, 20);
    ctx.textBaseline = "middle";
    for (const p of niceTicks(lo, hi)) {
      const gy = Y(p);
      ctx.beginPath();
      ctx.moveTo(x0, gy);
      ctx.lineTo(x1, gy);
      ctx.stroke();
      ctx.fillText(fmtPrice(p).replace(" $", ""), x1 + 10, gy);
    }
    ctx.restore();
    if (d <= 0) return;

    // -- volume ------------------------------------------------------------------------------
    const vols = vis.map((c) => c[5] ?? 0);
    const vmax = Math.max(...vols);
    if (bool(f, "volume") && vmax > 0) {
      const vh = (bottom - top) * 0.2;
      ctx.save();
      for (let i = 0; i < shown; i++) {
        const c = vis[i];
        const grow = i === shown - 1 ? head - i : 1;
        const h = (vh * (c[5] ?? 0) * Math.min(1, grow)) / vmax;
        ctx.fillStyle = rgba(c[4] >= c[1] ? f.brand.up : f.brand.down, 0.28);
        ctx.fillRect(X(i) - cw * 0.34, bottom - h, cw * 0.68, h);
      }
      ctx.restore();
    }

    // -- candles -----------------------------------------------------------------------------
    ctx.save();
    for (let i = 0; i < shown; i++) {
      const c = vis[i];
      const grow = i === shown - 1 ? Math.min(1, head - i) : 1;
      const close = c[1] + (c[4] - c[1]) * grow;
      const up = c[4] >= c[1];
      const col = up ? f.brand.up : f.brand.down;
      ctx.strokeStyle = col;
      ctx.fillStyle = col;
      ctx.lineWidth = Math.max(1.5, cw * 0.12);
      const hiP = c[1] + (c[2] - c[1]) * grow;
      const loP = c[1] + (c[3] - c[1]) * grow;
      ctx.beginPath();
      ctx.moveTo(X(i), Y(Math.max(hiP, close, c[1])));
      ctx.lineTo(X(i), Y(Math.min(loP, close, c[1])));
      ctx.stroke();
      const yTop = Y(Math.max(c[1], close));
      const yBot = Y(Math.min(c[1], close));
      ctx.fillRect(X(i) - cw * 0.34, yTop, cw * 0.68, Math.max(2, yBot - yTop));
    }
    // Live price line at the head.
    const hy = Y(headC[1] + (headC[4] - headC[1]) * Math.min(1, head - (shown - 1)));
    ctx.setLineDash([6, 8]);
    ctx.strokeStyle = rgba(f.brand.text, 0.35);
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(x0, hy);
    ctx.lineTo(x1, hy);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    // -- ATH ---------------------------------------------------------------------------------
    if (showAth && athPrice !== null) {
      const a = spring(span(f.t, DRAW_START + DRAW_MS + 100, 500), 0.45, 11);
      if (pk.isAth && pk.index < shown && a > 0.01)
        drawCrown(ctx, f, X(pk.index), Y(vis[pk.index][2]) - 16, a);
      else if (!pk.isAth && athPrice <= hi && a > 0.01) {
        const y = Y(athPrice);
        ctx.save();
        ctx.globalAlpha = Math.min(1, a);
        ctx.setLineDash([3, 7]);
        ctx.strokeStyle = f.brand.accent;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(x0, y);
        ctx.lineTo(x1, y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = f.brand.accent;
        ctx.font = font(f.brand.font_body, 800, 20);
        ctx.textBaseline = "bottom";
        ctx.fillText(`ATH ${fmtPrice(athPrice)}`, x0 + 6, y - 4);
        ctx.restore();
      }
    }

    // -- levels at their price ---------------------------------------------------------------
    levels.forEach((l, i) => {
      const u = easeOutCubic(span(f.t, DRAW_START + DRAW_MS * 0.6 + i * 260, 520));
      if (u <= 0) return;
      const col = levelColor(l.label, f);
      const inside = l.price >= lo && l.price <= hi;
      const y = inside ? Y(l.price) : l.price > hi ? top + 6 : bottom - 6;
      ctx.save();
      shadow(ctx, f, rgba(col, 0.8 * f.brand.glow), 12);
      ctx.strokeStyle = col;
      ctx.lineWidth = 4;
      if (inside) {
        ctx.setLineDash([18, 12]);
        ctx.beginPath();
        ctx.moveTo(x1, y);
        ctx.lineTo(x1 - (x1 - x0) * u, y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      noShadow(ctx);
      const text = `${l.label ? `${l.label.toUpperCase()} ` : ""}${fmtPrice(l.price).replace(" $", "")}${inside ? "" : l.price > hi ? " ↑" : " ↓"}`;
      ctx.font = font(f.brand.font_display, 900, 24);
      const tw = ctx.measureText(text).width + 22;
      const k2 = spring(span(f.t, DRAW_START + DRAW_MS * 0.6 + i * 260 + 120, 420), 0.5, 10);
      ctx.translate(x0 + tw / 2 + 4, y - 20);
      ctx.scale(k2, k2);
      roundRect(ctx, -tw / 2, -17, tw, 34, 6 + 8 * f.brand.radius);
      ctx.fillStyle = col;
      ctx.fill();
      ctx.fillStyle = "#0B0D12";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(text, 0, 2);
      ctx.restore();
    });

    // -- indicator panel ---------------------------------------------------------------------
    const ind = str(f, "indicator");
    if (ind === "macd" || ind === "rsi") {
      const py0 = TA.main + 6;
      const py1 = s.h - P;
      ctx.save();
      ctx.strokeStyle = "rgba(255,255,255,0.10)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(x0, py0);
      ctx.lineTo(x1, py0);
      ctx.stroke();
      ctx.fillStyle = rgba(f.brand.text, 0.7);
      ctx.font = font(f.brand.font_body, 800, 20);
      ctx.textBaseline = "top";
      ctx.fillText(ind === "macd" ? "MACD 12 26 9" : "RSI 14", x0, py0 + 6);
      ctx.restore();
      if (ind === "macd") drawMacd(ctx, f, closes, first, shown, X, cw, py0 + 30, py1);
      else drawRsi(ctx, f, closes, first, shown, X, x0, x1, py0 + 30, py1);
    }

    // -- source ------------------------------------------------------------------------------
    if (bool(f, "source")) {
      const src = { binance: "Binance", coingecko: "CoinGecko" }[data.source] ?? data.source;
      ctx.save();
      ctx.fillStyle = rgba(f.brand.text, 0.45);
      ctx.font = font(f.brand.font_body, 600, 18);
      ctx.textBaseline = "bottom";
      ctx.fillText(`dane: ${src} · do ${when(last[0])}`, x0, TA.main - 6);
      ctx.restore();
    }
  },
};

function drawCrown(ctx: Ctx2D, f: Frame, x: number, y: number, k: number): void {
  ctx.save();
  ctx.translate(x, y - 20);
  ctx.scale(k, k);
  shadow(ctx, f, rgba(f.brand.accent, 0.9 * f.brand.glow), 18);
  ctx.fillStyle = f.brand.accent;
  ctx.beginPath();
  ctx.moveTo(-26, 10);
  ctx.lineTo(-30, -16);
  ctx.lineTo(-14, -2);
  ctx.lineTo(0, -22);
  ctx.lineTo(14, -2);
  ctx.lineTo(30, -16);
  ctx.lineTo(26, 10);
  ctx.closePath();
  ctx.fill();
  noShadow(ctx);
  ctx.fillStyle = "#0B0D12";
  ctx.font = font(f.brand.font_display, 900, 16);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("ATH", 0, 2);
  ctx.restore();
}

export function drawMacd(
  ctx: Ctx2D,
  f: Frame,
  closes: number[],
  first: number,
  shown: number,
  X: (i: number) => number,
  cw: number,
  y0: number,
  y1: number,
): ((v: number) => number) | null {
  const m = macd(closes);
  const idx = Array.from({ length: shown }, (_, i) => first + i);
  const vals = idx.flatMap((j) => [m.macd[j], m.signal[j], m.hist[j]]).filter((v): v is number => v !== null);
  if (!vals.length) return null;
  const amp = Math.max(...vals.map(Math.abs)) || 1;
  const mid = (y0 + y1) / 2;
  const Y = (v: number) => mid - (v / amp) * ((y1 - y0) / 2);
  ctx.save();
  idx.forEach((j, i) => {
    const h = m.hist[j];
    if (h === null) return;
    ctx.fillStyle = rgba(h >= 0 ? f.brand.up : f.brand.down, 0.55);
    const y = Y(h);
    ctx.fillRect(X(i) - cw * 0.3, Math.min(y, mid), cw * 0.6, Math.abs(y - mid));
  });
  const line = (series: (number | null)[], color: string) => {
    ctx.beginPath();
    let started = false;
    idx.forEach((j, i) => {
      const v = series[j];
      if (v === null) return;
      if (started) ctx.lineTo(X(i), Y(v));
      else ctx.moveTo(X(i), Y(v));
      started = true;
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.stroke();
  };
  line(m.macd, "#4DA3FF");
  line(m.signal, "#FF9F43");
  ctx.restore();
  return Y;
}

export function drawRsi(
  ctx: Ctx2D,
  f: Frame,
  closes: number[],
  first: number,
  shown: number,
  X: (i: number) => number,
  x0: number,
  x1: number,
  y0: number,
  y1: number,
): (v: number) => number {
  const r = rsi(closes);
  const Y = (v: number) => y1 - (v / 100) * (y1 - y0);
  ctx.save();
  ctx.fillStyle = "rgba(255,255,255,0.05)";
  ctx.fillRect(x0, Y(70), x1 - x0, Y(30) - Y(70));
  ctx.setLineDash([4, 6]);
  ctx.strokeStyle = "rgba(255,255,255,0.22)";
  ctx.lineWidth = 1.5;
  for (const v of [30, 70]) {
    ctx.beginPath();
    ctx.moveTo(x0, Y(v));
    ctx.lineTo(x1, Y(v));
    ctx.stroke();
  }
  ctx.setLineDash([]);
  ctx.beginPath();
  let started = false;
  let lastV: number | null = null;
  for (let i = 0; i < shown; i++) {
    const v = r[first + i];
    if (v === null) continue;
    if (started) ctx.lineTo(X(i), Y(v));
    else ctx.moveTo(X(i), Y(v));
    started = true;
    lastV = v;
  }
  ctx.strokeStyle = "#B18CFF";
  ctx.lineWidth = 3;
  ctx.stroke();
  if (lastV !== null) {
    const col = lastV >= 70 ? f.brand.down : lastV <= 30 ? f.brand.up : f.brand.text;
    ctx.fillStyle = col;
    ctx.font = font(f.brand.font_body, 800, 20);
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    ctx.fillText(String(Math.round(lastV)), x1, y0 - 24);
  }
  ctx.restore();
  return Y;
}
