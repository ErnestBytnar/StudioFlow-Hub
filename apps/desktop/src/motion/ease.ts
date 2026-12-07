/** Easing curves and springs. Pure functions of time: frames are deterministic. */

export const clamp = (x: number, a = 0, b = 1) => Math.max(a, Math.min(x, b));
export const lerp = (a: number, b: number, u: number) => a + (b - a) * u;
/** Progress 0..1 of ``t`` inside [start, start + len]. */
export const span = (t: number, start: number, len: number) =>
  len <= 0 ? (t >= start ? 1 : 0) : clamp((t - start) / len);

export const easeInOut = (x: number) => x * x * (3 - 2 * x);
export const easeInCubic = (x: number) => x * x * x;
export const easeOutCubic = (x: number) => 1 - (1 - x) ** 3;
export const easeInOutCubic = (x: number) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);
export const easeOutQuart = (x: number) => 1 - (1 - x) ** 4;
export const easeOutExpo = (x: number) => (x >= 1 ? 1 : 1 - 2 ** (-10 * x));
export const easeInQuad = (x: number) => x * x;
export const easeOutBack = (x: number) => {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2;
};

/** Damped spring from 0 to 1 over normalised time u (settled at u = 1; may overshoot).
 * ``zeta`` < 1 overshoots (0.4 bouncy, 0.8 smooth); ``omega`` sets how many wobbles fit. */
export function spring(u: number, zeta = 0.55, omega = 10): number {
  if (u <= 0) return 0;
  if (u >= 1) return 1;
  const z = Math.min(zeta, 0.999);
  const wd = omega * Math.sqrt(1 - z * z);
  const decay = Math.exp(-z * omega * u);
  return 1 - decay * (Math.cos(wd * u) + ((z * omega) / wd) * Math.sin(wd * u));
}

/** Smooth periodic wave -1..1 with period ``ms``. */
export const wave = (t: number, ms: number, phase = 0) => Math.sin((2 * Math.PI * t) / ms + phase);

/** Deterministic pseudo-random 0..1 from an integer seed (for particles). */
export function rand(seed: number): number {
  let x = (seed | 0) ^ 0x9e3779b9;
  x = Math.imul(x ^ (x >>> 16), 0x85ebca6b);
  x = Math.imul(x ^ (x >>> 13), 0xc2b2ae35);
  x ^= x >>> 16;
  return (x >>> 0) / 4294967296;
}
