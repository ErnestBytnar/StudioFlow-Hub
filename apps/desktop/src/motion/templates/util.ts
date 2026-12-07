import type { Ctx2D, Frame } from "../types";

export const str = (f: Frame, key: string): string => {
  const v = f.p[key];
  return v === null || v === undefined ? "" : String(v);
};
export const num = (f: Frame, key: string, dflt = 0): number => {
  const v = Number(f.p[key]);
  return Number.isFinite(v) ? v : dflt;
};
export const bool = (f: Frame, key: string): boolean => f.p[key] === true || f.p[key] === "true";

/** letterSpacing is not in every canvas implementation: set it when available. */
export function tracking(ctx: Ctx2D, px: number): void {
  const c = ctx as Ctx2D & { letterSpacing?: string };
  if ("letterSpacing" in c) c.letterSpacing = `${px}px`;
}

export function textWidth(ctx: Ctx2D, text: string, font: string, spacing = 0): number {
  ctx.save();
  ctx.font = font;
  tracking(ctx, spacing);
  const w = ctx.measureText(text).width;
  ctx.restore();
  return w;
}
