/** Fear & Greed gauge (ADR 0007 §5): the index of the recording day, a needle swinging into place. */

import { easeOutCubic, span, spring } from "../ease";
import { card, font, noShadow, rgba, shadow, textShadow } from "../paint";
import type { Template } from "../types";
import { bool, num, str, tracking } from "./util";

const FG = { w: 760, h: 540, r: 270, cy: 400 };
// Zones of alternative.me: extreme fear, fear, neutral, greed, extreme greed.
export const ZONES: { to: number; color: string; key: string }[] = [
  { to: 25, color: "#E5484D", key: "extremeFear" },
  { to: 47, color: "#F2994A", key: "fear" },
  { to: 55, color: "#F2C94C", key: "neutral" },
  { to: 76, color: "#8BD45A", key: "greed" },
  { to: 101, color: "#22D67A", key: "extremeGreed" },
];
const ZONE_PL: Record<string, string> = {
  extremeFear: "SKRAJNY STRACH",
  fear: "STRACH",
  neutral: "NEUTRALNIE",
  greed: "CHCIWOŚĆ",
  extremeGreed: "SKRAJNA CHCIWOŚĆ",
};

export function zoneOf(v: number): { color: string; label: string } {
  const z = ZONES.find((z) => v < z.to) ?? ZONES[ZONES.length - 1];
  return { color: z.color, label: ZONE_PL[z.key] };
}

const SWEEP_MS = 650;
const NEEDLE_AT = 350;
const NEEDLE_MS = 1300;

export const fearGreed: Template = {
  id: "fear_greed",
  designW: FG.w,
  pad: 50,
  params: [
    { key: "value", kind: "number", default: 25, min: 0, max: 100, step: 1 },
    { key: "label", kind: "text", default: "FEAR & GREED" },
    { key: "date", kind: "text", default: "" },
    { key: "source", kind: "bool", default: true },
  ],
  defaults: { w: 0.62, duration_ms: 3800, anim_in: "pop", anim_out: "fade", idle: "none" },
  size() {
    return { w: FG.w, h: FG.h };
  },
  draw(ctx, f, s) {
    const value = Math.max(0, Math.min(100, num(f, "value", 25)));
    const zone = zoneOf(value);
    card(ctx, f, 0, 0, s.w, s.h, { tint: zone.color });
    const cx = s.w / 2;
    const cy = FG.cy;
    // Header
    ctx.save();
    textShadow(ctx, f);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillStyle = rgba(f.brand.text, 0.8);
    ctx.font = font(f.brand.font_body, 800, 28);
    tracking(ctx, 3);
    ctx.fillText(str(f, "label").toUpperCase(), cx, 30);
    ctx.restore();

    // Arc of the five zones, swept in from the left.
    const sweep = easeOutCubic(span(f.t, 0, SWEEP_MS));
    ctx.save();
    ctx.lineWidth = 46;
    ctx.lineCap = "butt";
    let from = 0;
    for (const z of ZONES) {
      const to = Math.min(100, z.to);
      const a0 = Math.PI + (Math.PI * from) / 100 + 0.012;
      const a1 = Math.PI + (Math.PI * Math.min(to, sweep * 100)) / 100 - 0.012;
      if (a1 > a0) {
        ctx.strokeStyle = z.color;
        ctx.globalAlpha = value >= from && value < z.to ? 1 : 0.45;
        ctx.beginPath();
        ctx.arc(cx, cy, FG.r, a0, a1);
        ctx.stroke();
      }
      from = to;
    }
    ctx.restore();

    // Needle: swings from 0 with a little overshoot.
    const k = spring(span(f.t, NEEDLE_AT, NEEDLE_MS), 0.55, 9);
    const shown = value * k;
    const ang = Math.PI + (Math.PI * Math.max(-3, Math.min(103, shown))) / 100;
    ctx.save();
    shadow(ctx, f, rgba("#000000", 0.5 * f.brand.shadow), 14, 4);
    ctx.fillStyle = f.brand.text;
    ctx.translate(cx, cy);
    ctx.rotate(ang);
    ctx.beginPath();
    ctx.moveTo(0, -11);
    ctx.lineTo(FG.r - 36, 0);
    ctx.lineTo(0, 11);
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.arc(0, 0, 22, 0, Math.PI * 2);
    ctx.fill();
    noShadow(ctx);
    ctx.restore();

    // Value and zone name.
    const settled = span(f.t, NEEDLE_AT, NEEDLE_MS * 0.6);
    ctx.save();
    textShadow(ctx, f, true);
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = f.brand.text;
    ctx.font = font(f.brand.font_display, 900, 96);
    ctx.fillText(String(Math.round(value * Math.min(1, settled))), cx, cy - 70);
    const z = spring(span(f.t, NEEDLE_AT + NEEDLE_MS * 0.6, 450), 0.5, 10);
    if (z > 0.01) {
      ctx.translate(cx, cy + 70);
      ctx.scale(z, z);
      ctx.fillStyle = zone.color;
      ctx.font = font(f.brand.font_display, 900, 40);
      ctx.fillText(zone.label, 0, 0);
    }
    ctx.restore();

    const date = str(f, "date");
    if (date || bool(f, "source")) {
      ctx.save();
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillStyle = rgba(f.brand.text, 0.5);
      ctx.font = font(f.brand.font_body, 600, 20);
      ctx.fillText(
        [date, bool(f, "source") ? "alternative.me" : ""].filter(Boolean).join(" · "),
        cx,
        s.h - 16,
      );
      ctx.restore();
    }
  },
};
