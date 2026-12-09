/** Illustrative technical analysis ("ta_scene"): textbook pictures of MACD crossing its signal,
 * RSI leaving a zone, divergences, golden/death cross, breakouts and patterns, on made-up candles
 * (motion/scenes.ts). It says "SCHEMAT POGLĄDOWY" and shows no prices: it explains, it does not
 * quote the market. The real-data chart is chart_ta. */

import { easeInOutCubic, easeOutCubic, span, spring } from "../ease";
import { card, font, noShadow, pill, rgba, roundRect, shadow, textShadow } from "../paint";
import { buildScene, SCENES, type Scene, type SceneId } from "../scenes";
import { ema, macd, rsi } from "../ta";
import type { Ctx2D, Frame, Template } from "../types";
import { drawMacd, drawRsi } from "./ta";
import { bool, num, str, tracking } from "./util";

const SC = { w: 860, main: 560, panel: 190, pad: 30, head: 118, foot: 24 };
const DRAW_START = 200;
const DRAW_MS = 2400;
const EMA_COLORS = ["#4DA3FF", "#FF9F43"];

const cache = new Map<string, { scene: Scene; macd: ReturnType<typeof macd>; rsi: (number | null)[] }>();
function sceneOf(f: Frame) {
  const id = (SCENES as readonly string[]).includes(str(f, "scene"))
    ? (str(f, "scene") as SceneId)
    : SCENES[0];
  const variant = Math.max(1, Math.min(99, Math.round(num(f, "variant", 1))));
  const key = `${id}:${variant}`;
  let hit = cache.get(key);
  if (!hit) {
    const scene = buildScene(id, variant);
    const closes = scene.candles.map((c) => c[4]);
    hit = { scene, macd: macd(closes), rsi: rsi(closes) };
    cache.set(key, hit);
    if (cache.size > 32) cache.delete(cache.keys().next().value as string);
  }
  return hit;
}

function ring(ctx: Ctx2D, f: Frame, x: number, y: number, color: string, k: number): void {
  ctx.save();
  shadow(ctx, f, rgba(color, 0.9 * f.brand.glow), 18);
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  ctx.lineCap = "round";
  ctx.beginPath();
  ctx.arc(x, y, 24, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, k));
  ctx.stroke();
  noShadow(ctx);
  if (k >= 1) {
    const p = (f.t % 1400) / 1400;
    ctx.globalAlpha = 0.55 * (1 - p);
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.arc(x, y, 24 + 26 * p, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();
}

export const taScene: Template = {
  id: "ta_scene",
  designW: SC.w,
  pad: 50,
  params: [
    { key: "scene", kind: "select", default: "macd_bull_cross", options: SCENES },
    { key: "title", kind: "text", default: "" },
    { key: "variant", kind: "number", default: 1, min: 1, max: 30, step: 1 },
    { key: "volume", kind: "bool", default: true },
  ],
  defaults: { w: 0.86, duration_ms: 6500, anim_in: "slide_up", anim_out: "fade", idle: "none" },
  size(_ctx, f) {
    return { w: SC.w, h: SC.main + (sceneOf(f).scene.panel !== "none" ? SC.panel : 0) };
  },
  draw(ctx, f, s) {
    const { scene: sc, macd: m, rsi: r } = sceneOf(f);
    const tone = sc.bull ? f.brand.up : f.brand.down;
    card(ctx, f, 0, 0, s.w, s.h, { tint: tone });
    const P = SC.pad;
    const x0 = P;
    const x1 = s.w - P;
    const vis = sc.candles.slice(sc.first);
    const n = vis.length;
    const local = (i: number) => i - sc.first;

    // -- header: what it is, and that it is a picture, not the market -------------------------
    ctx.save();
    textShadow(ctx, f);
    ctx.textBaseline = "top";
    ctx.fillStyle = rgba(f.brand.text, 0.6);
    ctx.font = font(f.brand.font_body, 700, 22);
    tracking(ctx, 2);
    ctx.fillText("ANALIZA TECHNICZNA · SCHEMAT POGLĄDOWY", P, P - 4);
    tracking(ctx, 0);
    const title = str(f, "title") || sc.name;
    ctx.font = font(f.brand.font_display, 900, 48);
    const tw = ctx.measureText(title).width;
    const fit = Math.min(1, (x1 - x0) / Math.max(1, tw));
    ctx.font = font(f.brand.font_display, 900, Math.floor(48 * fit));
    ctx.fillStyle = f.brand.text;
    ctx.fillText(title, P, P + 28);
    ctx.restore();

    // -- price scale (no numbers: the shape is the point) -------------------------------------
    const emas = sc.emas.map((e) => e.values.slice(sc.first));
    let lo = Math.min(...vis.map((c) => c[3]));
    let hi = Math.max(...vis.map((c) => c[2]));
    for (const e of emas)
      for (const v of e)
        if (v !== null) {
          lo = Math.min(lo, v);
          hi = Math.max(hi, v);
        }
    if (sc.level) {
      lo = Math.min(lo, sc.level.price);
      hi = Math.max(hi, sc.level.price);
    }
    const pad = (hi - lo) * 0.08;
    lo -= pad;
    hi += pad;
    const top = SC.head + 10;
    // Volume has its own strip under the candles.
    const volH = bool(f, "volume") ? 56 : 0;
    const volBottom = SC.main - SC.foot;
    const bottom = volBottom - volH;
    const Y = (p: number) => bottom - ((p - lo) / (hi - lo || 1)) * (bottom - top);
    const cw = (x1 - x0) / n;
    const X = (i: number) => x0 + cw * (i + 0.5);
    ctx.save();
    ctx.strokeStyle = "rgba(255,255,255,0.06)";
    ctx.lineWidth = 1.5;
    for (let g = 1; g < 4; g++) {
      const gy = top + ((bottom - top) * g) / 4;
      ctx.beginPath();
      ctx.moveTo(x0, gy);
      ctx.lineTo(x1, gy);
      ctx.stroke();
    }
    ctx.restore();

    const d = easeInOutCubic(span(f.t, DRAW_START, DRAW_MS));
    const head = d * n;
    const shown = Math.min(n, Math.ceil(head));

    // -- level -------------------------------------------------------------------------------
    if (sc.level) {
      const u = easeOutCubic(span(f.t, DRAW_START, 600));
      const y = Y(sc.level.price);
      const col = /WSPARC/.test(sc.level.label)
        ? f.brand.up
        : /OPÓR/.test(sc.level.label)
          ? f.brand.down
          : f.brand.accent;
      ctx.save();
      ctx.globalAlpha = u;
      ctx.setLineDash([16, 11]);
      ctx.strokeStyle = col;
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.moveTo(x0, y);
      ctx.lineTo(x0 + (x1 - x0) * u, y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.font = font(f.brand.font_display, 900, 22);
      const lw = ctx.measureText(sc.level.label).width + 20;
      // Support: label under the line (the candles are above it); otherwise over it.
      const ly = /WSPARC/.test(sc.level.label) ? y + 6 : y - 34;
      roundRect(ctx, x0, ly, lw, 28, 6 + 6 * f.brand.radius);
      ctx.fillStyle = col;
      ctx.fill();
      ctx.fillStyle = "#0B0D12";
      ctx.textBaseline = "middle";
      ctx.fillText(sc.level.label, x0 + 10, ly + 15);
      ctx.restore();
    }
    if (d <= 0) return;

    // -- volume and candles ------------------------------------------------------------------
    if (bool(f, "volume")) {
      const vh = volH - 8;
      ctx.save();
      for (let i = 0; i < shown; i++) {
        const c = vis[i];
        const grow = i === shown - 1 ? Math.min(1, head - i) : 1;
        const h = (vh * (c[5] ?? 0) * grow) / 100;
        ctx.fillStyle = rgba(c[4] >= c[1] ? f.brand.up : f.brand.down, 0.25);
        ctx.fillRect(X(i) - cw * 0.34, volBottom - h, cw * 0.68, h);
      }
      ctx.restore();
    }
    ctx.save();
    for (let i = 0; i < shown; i++) {
      const c = vis[i];
      const grow = i === shown - 1 ? Math.min(1, head - i) : 1;
      const close = c[1] + (c[4] - c[1]) * grow;
      const col = c[4] >= c[1] ? f.brand.up : f.brand.down;
      ctx.strokeStyle = col;
      ctx.fillStyle = col;
      ctx.lineWidth = Math.max(1.5, cw * 0.14);
      ctx.beginPath();
      ctx.moveTo(X(i), Y(Math.max(c[1] + (c[2] - c[1]) * grow, close, c[1])));
      ctx.lineTo(X(i), Y(Math.min(c[1] + (c[3] - c[1]) * grow, close, c[1])));
      ctx.stroke();
      const yt = Y(Math.max(c[1], close));
      const yb = Y(Math.min(c[1], close));
      ctx.fillRect(X(i) - cw * 0.34, yt, cw * 0.68, Math.max(2, yb - yt));
    }
    ctx.restore();

    // -- moving averages ---------------------------------------------------------------------
    emas.forEach((e, k) => {
      ctx.save();
      ctx.strokeStyle = EMA_COLORS[k % 2];
      ctx.lineWidth = 4;
      ctx.lineJoin = "round";
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < shown; i++) {
        const v = e[i];
        if (v === null) continue;
        if (started) ctx.lineTo(X(i), Y(v));
        else ctx.moveTo(X(i), Y(v));
        started = true;
      }
      ctx.stroke();
      ctx.fillStyle = EMA_COLORS[k % 2];
      ctx.font = font(f.brand.font_body, 800, 20);
      ctx.textBaseline = "top";
      ctx.fillText(`EMA ${sc.emas[k].n}`, x0 + k * 120, top);
      ctx.restore();
    });

    // -- indicator panel ---------------------------------------------------------------------
    const closes = sc.candles.map((c) => c[4]);
    let PY: ((v: number) => number) | null = null;
    if (sc.panel !== "none") {
      const py0 = SC.main + 6;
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
      ctx.fillText(sc.panel === "macd" ? "MACD 12 26 9" : "RSI 14", x0, py0 + 6);
      ctx.restore();
      PY =
        sc.panel === "macd"
          ? drawMacd(ctx, f, closes, sc.first, shown, X, cw, py0 + 30, s.h - P)
          : drawRsi(ctx, f, closes, sc.first, shown, X, x0, x1, py0 + 30, s.h - P);
    }

    // -- the event: grows in as the candles pass it -----------------------------------------
    const e = local(sc.event);
    const k = spring(Math.min(1, Math.max(0, (head - (e + 1)) / 4)), 0.5, 10);
    if (k <= 0.01) return;
    const ex = X(e);
    let ey = Y(closes[sc.event]);
    if (sc.panel === "macd" && PY) ey = PY(m.macd[sc.event] ?? 0);
    else if (sc.panel === "rsi" && PY && !sc.pivots) ey = PY(r[sc.event] ?? 50);
    else if (sc.emas.length) ey = Y(ema(closes, 50)[sc.event] ?? closes[sc.event]);
    ctx.save();
    ctx.globalAlpha = 0.4 * Math.min(1, k);
    ctx.setLineDash([4, 7]);
    ctx.strokeStyle = tone;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(ex, top);
    ctx.lineTo(ex, s.h - P);
    ctx.stroke();
    ctx.restore();
    if (sc.pivots) {
      // Divergence: the lows (highs) on the price go one way, on RSI the other.
      const [a, b] = sc.pivots.map(local);
      const at = (i: number) => (sc.bull ? vis[i][3] : vis[i][2]);
      const u = Math.min(1, k);
      const seg = (xa: number, ya: number, xb: number, yb: number) => {
        ctx.beginPath();
        ctx.moveTo(xa, ya);
        ctx.lineTo(xa + (xb - xa) * u, ya + (yb - ya) * u);
        ctx.stroke();
      };
      ctx.save();
      shadow(ctx, f, rgba(tone, 0.8 * f.brand.glow), 12);
      ctx.strokeStyle = tone;
      ctx.lineWidth = 4;
      ctx.lineCap = "round";
      seg(X(a), Y(at(a)) + (sc.bull ? 10 : -10), X(b), Y(at(b)) + (sc.bull ? 10 : -10));
      if (PY) seg(X(a), PY(r[sc.pivots[0]] ?? 50), X(b), PY(r[sc.pivots[1]] ?? 50));
      ctx.restore();
      if (PY) ey = PY(r[sc.pivots[1]] ?? 50);
    }
    ring(ctx, f, ex, ey, tone, k);
    // The tag above the ring (below it near the top), kept inside the card.
    ctx.save();
    ctx.font = font(f.brand.font_body, 800, 24);
    const pw = ctx.measureText(sc.tag).width + 24 * 1.1;
    const px = Math.max(x0, Math.min(x1 - pw, ex - pw / 2));
    const py = ey - 62 > top + 10 ? ey - 58 : ey + 58;
    ctx.translate(px + pw / 2, py);
    ctx.scale(Math.min(1, k), Math.min(1, k));
    pill(ctx, f, -pw / 2, 0, sc.tag, tone, 24, true);
    ctx.restore();
  },
};
