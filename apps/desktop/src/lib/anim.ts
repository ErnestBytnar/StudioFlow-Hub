/** Animation presets for graphics: mirror of plugins/graphics/anim.py (keep in sync). */

export const IN_MS = 350;
export const OUT_MS = 250;
export const DRAW_MS = 1400;
export const SLIDE_UP = 0.12;
export const SLIDE_LEFT = 0.25;

export const ANIM_IN = ["none", "fade", "pop", "slide_up", "slide_left", "draw"] as const;
export const ANIM_OUT = ["none", "fade", "pop"] as const;
export type AnimIn = (typeof ANIM_IN)[number];
export type AnimOut = (typeof ANIM_OUT)[number];

export interface AnimState {
  scale: number;
  dx: number;
  dy: number;
  alpha: number;
  reveal: number;
}

const clamp = (x: number) => (x < 0 ? 0 : Math.min(x, 1));
const easeInOut = (x: number) => x * x * (3 - 2 * x);
const easeOutCubic = (x: number) => 1 - (1 - x) ** 3;
const easeOutBack = (x: number) => {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2;
};

export function animState(tMs: number, durMs: number, animIn: string, animOut: string): AnimState {
  const inLen = Math.min(IN_MS, durMs / 2);
  const outLen = Math.min(OUT_MS, durMs / 2);
  const p = inLen > 0 ? clamp(tMs / inLen) : 1;
  const q = outLen > 0 ? clamp((durMs - tMs) / outLen) : 1;
  let scale = 1;
  let dx = 0;
  let dy = 0;
  let alpha = 1;
  let reveal = 1;
  if (animIn === "fade") alpha *= easeInOut(p);
  else if (animIn === "pop") {
    scale *= easeOutBack(p);
    alpha *= Math.min(1, p * 4);
  } else if (animIn === "slide_up") {
    dy += (1 - easeOutCubic(p)) * SLIDE_UP;
    alpha *= easeInOut(p);
  } else if (animIn === "slide_left") {
    dx += (1 - easeOutCubic(p)) * SLIDE_LEFT;
    alpha *= easeInOut(p);
  } else if (animIn === "draw") {
    const drawLen = Math.min(DRAW_MS, durMs * 0.7);
    reveal = drawLen > 0 ? easeInOut(clamp(tMs / drawLen)) : 1;
    alpha *= clamp(tMs / 200);
  }
  if (animOut === "fade") alpha *= easeInOut(q);
  else if (animOut === "pop") {
    scale *= easeOutCubic(q);
    alpha *= q;
  }
  return { scale: Math.max(scale, 0), dx, dy, alpha: clamp(alpha), reveal: clamp(reveal) };
}
