/** Marks over the chart panel: callout with arrow and ring, price level line; progress bar. */

import { easeInOutCubic, easeOutCubic, span, spring } from "../ease";
import { colorOf, font, noShadow, onColor, rgba, roundRect, shade, shadow } from "../paint";
import type { Ctx2D, Frame, Size, Template } from "../types";
import { bool, num, str, textWidth } from "./util";

// -- callout --------------------------------------------------------------------------------

const CO = { size: 44, padX: 26, padY: 16, arrow: 110, ring: 95 };

interface CalloutGeom {
  label: { x: number; y: number; w: number; h: number };
  from: [number, number];
  to: [number, number];
  ring: [number, number] | null;
  size: Size;
}

function calloutGeom(ctx: Ctx2D, f: Frame): CalloutGeom {
  const tw = textWidth(ctx, str(f, "text").toUpperCase(), font(f.brand.font_display, 900, CO.size));
  const lw = tw + CO.padX * 2;
  const lh = CO.size * 1.1 + CO.padY * 2;
  const dir = str(f, "direction") || "down";
  const ring = bool(f, "ring");
  const R = num(f, "ring_size", CO.ring);
  const v: [number, number] =
    dir === "up" ? [0, -1] : dir === "left" ? [-1, 0] : dir === "right" ? [1, 0] : [0, 1];
  // Label centred at 0,0; arrow from its edge; ring centred beyond the tip.
  const edge = v[0] !== 0 ? lw / 2 : lh / 2;
  const from: [number, number] = [v[0] * (edge + 8), v[1] * (edge + 8)];
  const to: [number, number] = [from[0] + v[0] * CO.arrow, from[1] + v[1] * CO.arrow];
  const rc: [number, number] | null = ring ? [to[0] + v[0] * (R + 10), to[1] + v[1] * (R + 10)] : null;
  let minX = -lw / 2;
  let maxX = lw / 2;
  let minY = -lh / 2;
  let maxY = lh / 2;
  const pts: [number, number][] = [to];
  if (rc) pts.push([rc[0] - R, rc[1] - R], [rc[0] + R, rc[1] + R]);
  for (const [x, y] of pts) {
    minX = Math.min(minX, x - 20);
    maxX = Math.max(maxX, x + 20);
    minY = Math.min(minY, y - 20);
    maxY = Math.max(maxY, y + 20);
  }
  const ox = -minX;
  const oy = -minY;
  const sh = (p: [number, number]): [number, number] => [p[0] + ox, p[1] + oy];
  return {
    label: { x: ox - lw / 2, y: oy - lh / 2, w: lw, h: lh },
    from: sh(from),
    to: sh(to),
    ring: rc ? sh(rc) : null,
    size: { w: maxX - minX, h: maxY - minY },
  };
}

export const callout: Template = {
  id: "callout",
  designW: 560,
  pad: 50,
  params: [
    { key: "text", kind: "text", default: "TU ODBICIE" },
    { key: "direction", kind: "select", default: "down", options: ["down", "up", "left", "right"] },
    { key: "ring", kind: "bool", default: true },
    { key: "ring_size", kind: "number", default: 95, min: 30, max: 300, step: 5 },
    { key: "color", kind: "select", default: "accent", options: ["accent", "up", "down", "white"] },
  ],
  defaults: { w: 0.42, duration_ms: 3000, anim_in: "pop", anim_out: "fade", idle: "none", rotation: 0 },
  size(ctx, f) {
    return calloutGeom(ctx, f).size;
  },
  draw(ctx, f) {
    const t = f.t;
    const g = calloutGeom(ctx, f);
    const color = colorOf(f.p.color, f.brand);
    // Arrow draws out of the label, then the ring circles the target and keeps pulsing.
    const a = easeOutCubic(span(t, 160, 300));
    if (a > 0) {
      const [x0, y0] = g.from;
      const x1 = x0 + (g.to[0] - x0) * a;
      const y1 = y0 + (g.to[1] - y0) * a;
      ctx.save();
      shadow(ctx, f, rgba(color, 0.8 * f.brand.glow), 14);
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 9;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x1, y1);
      ctx.stroke();
      const ang = Math.atan2(g.to[1] - y0, g.to[0] - x0);
      ctx.translate(x1, y1);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.moveTo(14, 0);
      ctx.lineTo(-16, -19);
      ctx.lineTo(-16, 19);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }
    if (g.ring) {
      const R = num(f, "ring_size", CO.ring);
      const u = easeInOutCubic(span(t, 380, 460));
      if (u > 0) {
        ctx.save();
        shadow(ctx, f, rgba(color, 0.95 * f.brand.glow), 24 * (0.7 + 0.3 * f.pulse));
        ctx.strokeStyle = color;
        ctx.lineWidth = 8;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.arc(g.ring[0], g.ring[1], R, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * u);
        ctx.stroke();
        noShadow(ctx);
        if (u >= 1) {
          const k = ((t - 840) % 1400) / 1400;
          if (k >= 0) {
            ctx.globalAlpha = 0.6 * (1 - k);
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.arc(g.ring[0], g.ring[1], R + 34 * k, 0, Math.PI * 2);
            ctx.stroke();
          }
        }
        ctx.restore();
      }
    }
    const L = g.label;
    ctx.save();
    shadow(ctx, f, `rgba(0,0,0,${0.5 * f.brand.shadow})`, 24, 8);
    roundRect(ctx, L.x, L.y, L.w, L.h, 8 + 12 * f.brand.radius);
    ctx.fillStyle = color;
    ctx.fill();
    noShadow(ctx);
    ctx.fillStyle = onColor(color);
    ctx.font = font(f.brand.font_display, 900, CO.size);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(str(f, "text").toUpperCase(), L.x + L.w / 2, L.y + L.h / 2 + 3);
    ctx.restore();
  },
};

// -- level line -----------------------------------------------------------------------------

const LV = { w: 1000, label: 34, line: 6 };

export const levelLine: Template = {
  id: "level_line",
  designW: LV.w,
  pad: 40,
  params: [
    { key: "text", kind: "text", default: "OPÓR 85K" },
    { key: "kind", kind: "select", default: "resistance", options: ["resistance", "support", "target"] },
    { key: "side", kind: "select", default: "left", options: ["left", "right"] },
    { key: "dashed", kind: "bool", default: true },
  ],
  defaults: { w: 0.86, duration_ms: 3500, anim_in: "none", anim_out: "fade", idle: "none" },
  size() {
    return { w: LV.w, h: LV.label * 1.6 + 16 + LV.line + 8 };
  },
  draw(ctx, f, s) {
    const t = f.t;
    const kind = str(f, "kind");
    const color = kind === "support" ? f.brand.up : kind === "target" ? f.brand.accent : f.brand.down;
    const ly = s.h - LV.line / 2 - 4;
    const u = easeInOutCubic(span(t, 0, 650));
    const right = str(f, "side") === "right";
    ctx.save();
    shadow(ctx, f, rgba(color, 0.9 * f.brand.glow), 14);
    ctx.strokeStyle = color;
    ctx.lineWidth = LV.line;
    ctx.lineCap = "round";
    if (f.p.dashed !== false) {
      ctx.setLineDash([26, 16]);
      ctx.lineDashOffset = -t * 0.03;
    }
    ctx.beginPath();
    const xa = right ? s.w : 0;
    const xb = right ? s.w - s.w * u : s.w * u;
    ctx.moveTo(xa, ly);
    ctx.lineTo(xb, ly);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.beginPath();
    ctx.arc(xa, ly, 9 * Math.min(1, u * 4), 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    ctx.restore();
    const k = spring(span(t, 220, 480), 0.5, 10);
    if (k > 0.01) {
      ctx.save();
      ctx.font = font(f.brand.font_display, 900, LV.label);
      const tw = ctx.measureText(str(f, "text").toUpperCase()).width;
      const pw = tw + LV.label * 1.1;
      const ph = LV.label * 1.6;
      const px = right ? s.w - pw - 10 : 10;
      ctx.translate(px + pw / 2, ly - 12 - ph / 2);
      ctx.scale(k, k);
      shadow(ctx, f, `rgba(0,0,0,${0.5 * f.brand.shadow})`, 18, 6);
      roundRect(ctx, -pw / 2, -ph / 2, pw, ph, 6 + 10 * f.brand.radius);
      ctx.fillStyle = color;
      ctx.fill();
      noShadow(ctx);
      ctx.fillStyle = onColor(color);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(str(f, "text").toUpperCase(), 0, 3);
      ctx.restore();
    }
  },
};

// -- progress bar ---------------------------------------------------------------------------

export const progressBar: Template = {
  id: "progress_bar",
  designW: 1080,
  pad: 24,
  params: [
    { key: "thickness", kind: "number", default: 10, min: 4, max: 30, step: 1 },
    { key: "color", kind: "select", default: "accent", options: ["accent", "up", "down", "white"] },
  ],
  defaults: { w: 1, duration_ms: 60000, anim_in: "fade", anim_out: "none", idle: "none" },
  size(_ctx, f) {
    return { w: 1080, h: num(f, "thickness", 10) };
  },
  draw(ctx, f, s) {
    const color = colorOf(f.p.color, f.brand);
    const u = f.dur > 0 ? Math.min(1, f.t / f.dur) : 0;
    ctx.save();
    ctx.fillStyle = "rgba(255,255,255,0.18)";
    ctx.fillRect(0, 0, s.w, s.h);
    const g = ctx.createLinearGradient(0, 0, s.w * u, 0);
    g.addColorStop(0, shade(color, -0.15));
    g.addColorStop(1, shade(color, 0.25));
    shadow(ctx, f, rgba(color, 0.9 * f.brand.glow), 14);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, s.w * u, s.h);
    ctx.restore();
  },
};

/** Full-frame flash on a cut or an accent (ADR 0007): a quick peak, then a fast fade. */
export const flash: Template = {
  id: "flash",
  designW: 1080,
  pad: 0,
  params: [
    { key: "color", kind: "select", default: "white", options: ["white", "accent", "up", "down"] },
    { key: "strength", kind: "number", default: 0.85, min: 0.1, max: 1, step: 0.05 },
  ],
  defaults: { w: 1, duration_ms: 320, anim_in: "none", anim_out: "none", idle: "none" },
  size() {
    return { w: 1080, h: 1920 };
  },
  draw(ctx, f, s) {
    const attack = Math.min(60, f.dur * 0.2);
    const u = f.t < attack ? f.t / attack : 1 - (f.t - attack) / Math.max(1, f.dur - attack);
    const a = num(f, "strength", 0.85) * Math.max(0, Math.min(1, u)) ** 2;
    if (a <= 0) return;
    ctx.save();
    ctx.fillStyle = rgba(colorOf(f.p.color, f.brand), a);
    ctx.fillRect(0, 0, s.w, s.h);
    ctx.restore();
  },
};

// -- hand-drawn mark ------------------------------------------------------------------------

type Pt = [number, number];
const DM = { w: 600, drawMs: 560 };

/** Strokes of a hand-drawn shape inside w×h (design units), each a polyline in drawing order. */
export function markStrokes(shape: string, w: number, h: number, lw: number): Pt[][] {
  const m = lw / 2 + 4;
  const [W, H] = [w - 2 * m, h - 2 * m];
  const [cx, cy] = [w / 2, h / 2];
  const line = (a: Pt, b: Pt, bend = 0, n = 24): Pt[] => {
    // A slightly bowed line: the hand never draws straight.
    const [nx, ny] = [-(b[1] - a[1]), b[0] - a[0]];
    const len = Math.hypot(nx, ny) || 1;
    return Array.from({ length: n + 1 }, (_, i) => {
      const u = i / n;
      const off = Math.sin(u * Math.PI) * bend;
      return [a[0] + (b[0] - a[0]) * u + (nx / len) * off, a[1] + (b[1] - a[1]) * u + (ny / len) * off];
    });
  };
  switch (shape) {
    case "rect":
      return [
        [
          ...line([m + W * 0.03, m + H * 0.06], [w - m, m], -H * 0.03),
          ...line([w - m, m], [w - m - W * 0.02, h - m], W * 0.01).slice(1),
          ...line([w - m - W * 0.02, h - m], [m, h - m - H * 0.03], -H * 0.02).slice(1),
          ...line([m, h - m - H * 0.03], [m + W * 0.05, m - H * 0.02], W * 0.015).slice(1),
        ],
      ];
    case "underline":
      return [line([m, cy + H * 0.05], [w - m, cy - H * 0.2], -H * 0.3, 40)];
    case "arrow": {
      const tip: Pt = [w - m, m + H * 0.08];
      const shaft = line([m, h - m], tip, -Math.min(W, H) * 0.18, 40);
      const [px, py] = shaft[shaft.length - 4];
      const ang = Math.atan2(tip[1] - py, tip[0] - px);
      const head = Math.min(W, H) * 0.3;
      const wing = (s: number): Pt => [tip[0] - head * Math.cos(ang + s), tip[1] - head * Math.sin(ang + s)];
      return [shaft, [wing(0.5), tip, wing(-0.5)]];
    }
    case "cross":
      return [
        line([m, m + H * 0.04], [w - m, h - m], W * 0.03),
        line([w - m - W * 0.03, m], [m + W * 0.02, h - m - H * 0.02], -W * 0.03),
      ];
    case "check":
      return [
        [
          ...line([m, cy], [m + W * 0.36, h - m], 0, 12),
          ...line([m + W * 0.36, h - m], [w - m, m], -W * 0.04, 28).slice(1),
        ],
      ];
    default: {
      // circle: a bit more than one turn, starting upper left and overshooting the start,
      // a little uneven and spiralling inwards like a quick marker circle
      const n = 110;
      const a0 = -2.5;
      const turn = Math.PI * 2 + 0.75;
      const tilt = -0.1; // a quick circle leans
      const [ct, st] = [Math.cos(tilt), Math.sin(tilt)];
      return [
        Array.from({ length: n + 1 }, (_, i) => {
          const u = i / n;
          const a = a0 + turn * u;
          const r = 0.93 + 0.05 * Math.sin(a * 2 + 0.7) + 0.025 * Math.sin(a * 5 + 2) - 0.1 * u;
          const [x, y] = [Math.cos(a) * (W / 2) * r, Math.sin(a) * (H / 2) * r];
          return [cx + x * ct - y * st, cy + x * st + y * ct] as Pt;
        }),
      ];
    }
  }
}

function markHeight(f: Frame): number {
  const shape = str(f, "shape") || "circle";
  const lw = num(f, "thickness", 16);
  if (shape === "underline") return Math.max(70, lw * 6);
  return Math.round(DM.w * Math.min(1.5, Math.max(0.15, num(f, "height", 0.55))));
}

/** A circle, box, underline, arrow, cross or tick drawn by hand over anything in the frame (a price
 * on a chart, a logo): it draws itself in, then stays. Placed and sized on the preview. */
export const drawMark: Template = {
  id: "draw_mark",
  designW: DM.w,
  pad: 30,
  params: [
    {
      key: "shape",
      kind: "select",
      default: "circle",
      options: ["circle", "rect", "underline", "arrow", "cross", "check"],
    },
    { key: "color", kind: "select", default: "down", options: ["down", "up", "accent", "white"] },
    { key: "thickness", kind: "number", default: 16, min: 4, max: 40, step: 1 },
    { key: "height", kind: "number", default: 0.55, min: 0.15, max: 1.5, step: 0.05 },
  ],
  defaults: { w: 0.42, duration_ms: 2500, anim_in: "none", anim_out: "fade", idle: "none", rotation: 0 },
  size(_ctx, f) {
    return { w: DM.w, h: markHeight(f) };
  },
  draw(ctx, f, s) {
    const lw = num(f, "thickness", 16);
    const strokes = markStrokes(str(f, "shape") || "circle", s.w, s.h, lw);
    const lens = strokes.map((pts) =>
      pts.slice(1).reduce((a, p, i) => a + Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]), 0),
    );
    const total = lens.reduce((a, b) => a + b, 0) || 1;
    let left = total * easeInOutCubic(span(f.t, 0, Math.min(DM.drawMs, f.dur * 0.6)));
    if (left <= 0) return;
    const color = colorOf(f.p.color, f.brand);
    ctx.save();
    shadow(ctx, f, rgba(color, 0.7 * f.brand.glow), 12);
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    strokes.forEach((pts, k) => {
      if (left <= 0) return;
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      let run = left;
      for (let i = 1; i < pts.length && run > 0; i++) {
        const [x0, y0] = pts[i - 1];
        const [x1, y1] = pts[i];
        const d = Math.hypot(x1 - x0, y1 - y0);
        const u = d > run ? run / d : 1;
        ctx.lineTo(x0 + (x1 - x0) * u, y0 + (y1 - y0) * u);
        run -= d;
      }
      ctx.stroke();
      left -= lens[k];
    });
    ctx.restore();
  },
};
