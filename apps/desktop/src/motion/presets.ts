/** Entrance / exit / idle presets: the transform of a whole graphic at time t. */

import {
  clamp,
  easeInCubic,
  easeInOut,
  easeInOutCubic,
  easeInQuad,
  easeOutCubic,
  easeOutExpo,
  spring,
  wave,
} from "./ease";

export const ANIM_IN = [
  "pop",
  "slide_up",
  "slide_down",
  "slide_left",
  "slide_right",
  "zoom_blur",
  "wipe",
  "drop",
  "stamp",
  "fade",
  "none",
] as const;
export const ANIM_OUT = [
  "fade",
  "pop",
  "slide_up",
  "slide_down",
  "slide_left",
  "slide_right",
  "zoom_blur",
  "wipe",
  "none",
] as const;
export const IDLE = ["auto", "float", "pulse", "sway", "none"] as const;

const IN_MS: Record<string, number> = {
  pop: 560,
  slide_up: 520,
  slide_down: 520,
  slide_left: 520,
  slide_right: 520,
  zoom_blur: 460,
  wipe: 560,
  drop: 720,
  stamp: 420,
  fade: 320,
  draw: 320, // v1 charts: the reveal is drawn by the template itself
  none: 0,
};
const OUT_MS: Record<string, number> = { wipe: 340, none: 0 };
const OUT_DEFAULT = 280;

export interface State {
  alpha: number;
  scale: number;
  dx: number; // output pixels
  dy: number;
  rot: number; // degrees
  blur: number; // output pixels
  wipeFrom: number; // visible part of the graphic's width, 0..1
  wipeTo: number;
  pulse: number; // 0..1 for glows
}

/** Entrance length for a graphic of ``dur`` ms (never more than ~45% of it). */
export function inLength(animIn: string, dur: number): number {
  return Math.min(IN_MS[animIn] ?? 400, dur * 0.45);
}

export function outLength(animOut: string, dur: number): number {
  return Math.min(OUT_MS[animOut] ?? OUT_DEFAULT, dur * 0.3);
}

/** Transform at ``t`` ms. ``w``/``h`` = graphic size in output pixels (slide distances). */
export function stateAt(
  t: number,
  dur: number,
  animIn: string,
  animOut: string,
  idle: string,
  w: number,
  h: number,
): State {
  const s: State = { alpha: 1, scale: 1, dx: 0, dy: 0, rot: 0, blur: 0, wipeFrom: 0, wipeTo: 1, pulse: 0 };
  if (t < 0 || t > dur) return { ...s, alpha: 0 };
  const L = inLength(animIn, dur);
  const u = L > 0 ? clamp(t / L) : 1;
  const travelX = w * 0.6 + 40;
  const travelY = h * 0.6 + 40;

  switch (animIn) {
    case "pop": {
      s.scale = 0.3 + 0.7 * spring(u, 0.42, 11);
      s.alpha = clamp(u * 5);
      break;
    }
    case "slide_up":
    case "slide_down":
    case "slide_left":
    case "slide_right": {
      const k = 1 - spring(u, 0.78, 10);
      if (animIn === "slide_up") s.dy = k * travelY;
      if (animIn === "slide_down") s.dy = -k * travelY;
      if (animIn === "slide_left") s.dx = k * travelX;
      if (animIn === "slide_right") s.dx = -k * travelX;
      s.alpha = clamp(u * 3);
      break;
    }
    case "zoom_blur": {
      s.scale = 1.45 - 0.45 * easeOutExpo(u);
      s.blur = 22 * (1 - easeOutCubic(u));
      s.alpha = easeOutCubic(clamp(u * 1.6));
      break;
    }
    case "wipe": {
      s.wipeTo = easeInOutCubic(u);
      break;
    }
    case "drop": {
      const k = 1 - spring(u, 0.32, 13);
      s.dy = -k * (h * 0.5 + 90);
      s.rot = -7 * k;
      s.alpha = clamp(u * 4);
      break;
    }
    case "stamp": {
      // Slams onto the screen, then a short decaying shake.
      const hit = Math.min(170, L * 0.45);
      const a = clamp(t / hit);
      s.scale = 2.3 - 1.3 * easeInQuad(a);
      s.alpha = clamp(a * 3);
      if (t > hit && t - hit < 700) {
        const after = t - hit;
        const decay = Math.exp(-after / 90);
        s.dx = Math.sin(after * 0.11) * 12 * decay;
        s.dy = Math.cos(after * 0.13) * 6 * decay;
        s.scale *= 1 - 0.05 * Math.sin(Math.min(Math.PI, (after / 200) * Math.PI)) * decay;
      }
      break;
    }
    case "fade":
    case "draw": {
      s.alpha = easeInOut(u);
      break;
    }
    default:
      break;
  }

  const Lo = outLength(animOut, dur);
  if (Lo > 0 && t > dur - Lo) {
    const q = clamp((dur - t) / Lo); // 1 -> 0 towards the end
    const g = 1 - q;
    switch (animOut) {
      case "fade":
        s.alpha *= easeInOut(q);
        break;
      case "pop":
        s.scale *= 0.25 + 0.75 * easeOutCubic(q) + 0.08 * Math.sin(Math.PI * Math.min(1, g * 2)) * q;
        s.alpha *= easeOutCubic(q);
        break;
      case "slide_up":
        s.dy -= easeInCubic(g) * travelY;
        s.alpha *= q;
        break;
      case "slide_down":
        s.dy += easeInCubic(g) * travelY;
        s.alpha *= q;
        break;
      case "slide_left":
        s.dx -= easeInCubic(g) * travelX;
        s.alpha *= q;
        break;
      case "slide_right":
        s.dx += easeInCubic(g) * travelX;
        s.alpha *= q;
        break;
      case "zoom_blur":
        s.scale *= 1 + 0.35 * g * g;
        s.blur += 18 * g;
        s.alpha *= q;
        break;
      case "wipe":
        s.wipeFrom = easeInOutCubic(g);
        break;
      default:
        break;
    }
  }

  // Idle motion while on screen keeps the graphic alive; it fades in after the entrance.
  const settle = clamp((t - L) / 350);
  if (idle === "float") {
    s.dy += wave(t, 2600) * 5 * settle;
    s.rot += wave(t, 3400, 1) * 0.6 * settle;
  } else if (idle === "sway") {
    s.rot += wave(t, 2200) * 1.6 * settle;
  } else if (idle === "pulse") {
    s.scale *= 1 + 0.022 * (0.5 + 0.5 * wave(t, 1100)) * settle;
  }
  s.pulse = 0.5 + 0.5 * wave(t, 1400);
  s.alpha = clamp(s.alpha);
  s.scale = Math.max(0, s.scale);
  return s;
}
