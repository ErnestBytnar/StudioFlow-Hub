import type { ReelSpec, Region } from "../api/client";

// Mirrors plugins/reel/geometry.py (the plugin is the source of truth for rendering).
export interface Slot {
  role: "face" | "chart" | "main";
  x: number;
  y: number;
  w: number;
  h: number;
}

const even = (v: number) => Math.max(2, Math.round(v / 2) * 2);

export function slots(spec: ReelSpec): Slot[] {
  const W = spec.output?.width ?? 1080;
  const H = spec.output?.height ?? 1920;
  if (spec.layout === "face_chart") {
    const split = Math.min(0.8, Math.max(0.2, spec.split ?? 0.42));
    const topH = even(H * split);
    const [top, bottom]: ["face" | "chart", "face" | "chart"] =
      spec.order === "chart_top" ? ["chart", "face"] : ["face", "chart"];
    return [
      { role: bottom, x: 0, y: topH, w: W, h: H - topH },
      { role: top, x: 0, y: 0, w: W, h: topH },
    ];
  }
  return [{ role: "main", x: 0, y: 0, w: W, h: H }];
}

/** Crop rectangle (normalized) with the slot's aspect, around the drawn region. */
export function fitCrop(region: Region | undefined, srcW: number, srcH: number, aspect: number): Region {
  let cx: number;
  let cy: number;
  let w: number;
  let h: number;
  if (region) {
    cx = (region.x + region.w / 2) * srcW;
    cy = (region.y + region.h / 2) * srcH;
    w = region.w * srcW;
    h = w / aspect;
    if (h < region.h * srcH) {
      h = region.h * srcH;
      w = h * aspect;
    }
  } else {
    cx = srcW / 2;
    cy = srcH / 2;
    [w, h] = srcW / srcH <= aspect ? [srcW, srcW / aspect] : [srcH * aspect, srcH];
  }
  const k = Math.min(1, srcW / w, srcH / h);
  w *= k;
  h *= k;
  const x = Math.min(Math.max(0, cx - w / 2), srcW - w);
  const y = Math.min(Math.max(0, cy - h / 2), srcH - h);
  return { x: x / srcW, y: y / srcH, w: w / srcW, h: h / srcH };
}

/** Layers that get the punch-in on cuts (the speaker); the chart never zooms. */
export const ZOOM_ROLES: readonly string[] = ["face", "main"];
export const ZOOM_ANCHOR_Y = 0.4;

/** Punch-in: a smaller crop inside ``c`` (1.15 = 115 %), centred horizontally, anchored at
 * 40 % of the height. Mirrors ``zoom_crop`` in studioflow_sdk/reel_otio.py. */
export function zoomCrop(c: Region, factor: number, ax = 0.5, ay = ZOOM_ANCHOR_Y): Region {
  if (factor <= 1) return c;
  const w = c.w / factor;
  const h = c.h / factor;
  return { x: c.x + (c.w - w) * ax, y: c.y + (c.h - h) * ay, w, h };
}

/** Normalized region with the right aspect for a role, for a new format. */
export function defaultRegion(role: Slot["role"], aspect: number, srcW: number, srcH: number): Region {
  const guess: Record<Slot["role"], Region> = {
    face: { x: 0.72, y: 0.62, w: 0.25, h: 0.34 },
    chart: { x: 0.02, y: 0.05, w: 0.68, h: 0.9 },
    main: { x: 0.25, y: 0, w: 0.5, h: 1 },
  };
  return fitCrop(guess[role], srcW, srcH, aspect);
}
