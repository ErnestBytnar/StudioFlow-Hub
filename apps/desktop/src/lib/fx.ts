/** Effects on the camera picture (ADR 0007 §3): transitions at cuts (whip, zoom, flash, glitch)
 * and a shake. Mirrors fx_frames / fx_values in sdk/python/studioflow_sdk/reel_otio.py (shared
 * vectors in fx.test.ts and plugins/reel/tests/test_fx.py), so the preview moves like the MP4. */

export type FxKind = "whip" | "zoom" | "flash" | "glitch" | "shake";
/** "slide": the camera picture moved while a split screen covers part of it (derived from the
 * split graphic, never stored or added by hand). */
export type FxAnyKind = FxKind | "slide";

export interface FxLike {
  id: string;
  kind: FxAnyKind;
  offset?: number;
  start_ms: number;
  end_ms: number;
  lead_ms?: number;
  strength?: number;
  direction?: "left" | "right";
}

export interface FxFrames {
  id: string;
  kind: FxAnyKind;
  start: number;
  frames: number;
  peak: number;
  strength: number;
  direction: "left" | "right";
  /** slide: easing frames in and out, and the shift (fraction of the height, + = down). */
  in?: number;
  out?: number;
  offset?: number;
}

export interface FxValues {
  dx: number;
  dy: number;
  zoom: number;
  blur: number;
  flash: number;
  rgb: number;
}

export const FX_KINDS: FxKind[] = ["whip", "zoom", "flash", "glitch", "shake"];
export const FX_WHIP_BLUR = 0.06;
export const FX_ZOOM = 0.35;
export const FX_SHAKE = 0.025;
export const FX_GLITCH = 0.03;
export const FX_RGB = 14;
export const SLIDE_IN_MS = 420;
export const SLIDE_OUT_MS = 294;
const SPEAKER_EYES_Y = 0.4;

export function easeInOutCubic(x: number): number {
  const c = Math.min(1, Math.max(0, x));
  return c < 0.5 ? 4 * c * c * c : 1 - (-2 * c + 2) ** 3 / 2;
}

/** How far a split screen moves the camera picture (fraction of the height, + = down): the
 * speaker's eyes go to the middle of the uncovered half. Mirrors split_slide (core reels.py). */
export function splitSlide(params: Record<string, unknown>): number {
  const ratio = Math.min(0.75, Math.max(0.25, Number(params.ratio) || 0.5));
  const offset =
    params.half === "bottom" ? (1 - ratio) / 2 - SPEAKER_EYES_Y : (1 + ratio) / 2 - SPEAKER_EYES_Y;
  const limit = 0.9 * ratio;
  return Math.round(Math.max(-limit, Math.min(limit, offset)) * 10000) / 10000;
}

/** The slides of the approved split screens with a picture (as the core adds them to the render). */
export function splitSlides(
  graphics: readonly {
    id: string;
    template: string;
    start_ms: number;
    end_ms: number;
    approved?: boolean;
    asset_id?: string | null;
    params?: Record<string, unknown> | null;
  }[],
): FxLike[] {
  const out: FxLike[] = [];
  for (const g of graphics) {
    const params = g.params ?? {};
    if (g.template !== "split" || g.approved === false || !g.asset_id || params.shift === false) continue;
    const offset = splitSlide(params);
    if (offset && g.end_ms > g.start_ms)
      out.push({ id: `slide-${g.id}`, kind: "slide", start_ms: g.start_ms, end_ms: g.end_ms, offset });
  }
  return out;
}
/** Transition timing (lead before the cut, tail after it) for new effects; same as the director. */
export const FX_TIMING: Record<FxKind, [number, number]> = {
  whip: [200, 240],
  zoom: [240, 280],
  flash: [80, 260],
  glitch: [80, 200],
  shake: [0, 420],
};

/** Python's round() (banker's rounding) for frame snapping, so both sides pick the same frame. */
function pyRound(x: number): number {
  const f = Math.floor(x);
  const d = x - f;
  if (Math.abs(d - 0.5) < 1e-9) return f % 2 === 0 ? f : f + 1;
  return Math.round(x);
}

export function fxFrames(items: readonly FxLike[], fps: number): FxFrames[] {
  const fr = (ms: number) => pyRound(((ms || 0) * fps) / 1000);
  const out: FxFrames[] = [];
  for (const x of items) {
    const start = fr(x.start_ms);
    const end = fr(x.end_ms);
    if (x.kind === "slide") {
      if (end <= start) continue;
      out.push({
        id: x.id,
        kind: "slide",
        start,
        frames: end - start,
        peak: start,
        in: Math.max(1, fr(SLIDE_IN_MS)),
        out: Math.max(1, fr(SLIDE_OUT_MS)),
        offset: Math.max(-0.75, Math.min(0.75, x.offset ?? 0)),
        strength: 1,
        direction: "left",
      });
      continue;
    }
    if (!FX_KINDS.includes(x.kind) || end <= start) continue;
    const peak = Math.min(end, Math.max(start, fr(x.start_ms + (x.lead_ms ?? 0))));
    out.push({
      id: x.id,
      kind: x.kind,
      start,
      frames: end - start,
      peak,
      strength: Math.max(0.1, Math.min(2, x.strength ?? 1)),
      direction: x.direction === "right" ? "right" : "left",
    });
  }
  return out.sort((a, b) => a.start - b.start || a.id.localeCompare(b.id));
}

export function fxValues(fx: FxFrames, frame: number): FxValues | null {
  const { start: s, frames: n, peak: c } = fx;
  if (frame < s || frame >= s + n) return null;
  const k = fx.strength;
  const a = fx.direction === "left" ? 1 : -1;
  const before = frame < c;
  const u = (frame - s) / Math.max(1, c - s);
  const v = (frame - c) / Math.max(1, s + n - c);
  const out: FxValues = { dx: 0, dy: 0, zoom: 1, blur: 0, flash: 0, rgb: 0 };
  if (fx.kind === "slide") {
    const e = Math.min(
      easeInOutCubic((frame - s) / (fx.in ?? 1)),
      easeInOutCubic((s + n - frame) / (fx.out ?? 1)),
    );
    out.dy = (fx.offset ?? 0) * e;
  } else if (fx.kind === "whip") {
    out.dx = before ? -a * u * u : a * (1 - v) * (1 - v);
    out.blur = FX_WHIP_BLUR * k;
  } else if (fx.kind === "zoom") {
    out.zoom = 1 + FX_ZOOM * k * (before ? u * u : (1 - v) * (1 - v));
  } else if (fx.kind === "flash") {
    out.flash = Math.min(1, 0.9 * k) * (before ? u : (1 - v) * (1 - v));
  } else if (fx.kind === "shake") {
    const j = frame - s;
    const amp = FX_SHAKE * k * (1 - j / n);
    out.dx = amp * Math.sin(j * 1.9);
    out.dy = 0.8 * amp * Math.cos(j * 1.3);
  } else if (fx.kind === "glitch") {
    const j = frame - s;
    out.dx = FX_GLITCH * k * (((j * 37) % 11) / 5 - 1);
    out.rgb = pyRound(FX_RGB * k);
  }
  return out;
}

/** Shift of the camera picture by a split screen at a reel time (fraction of the height). */
export function slideAt(items: readonly FxFrames[], ms: number, fps: number): number {
  const frame = Math.floor((ms * fps) / 1000 + 1e-6);
  for (const x of items) {
    if (x.kind !== "slide") continue;
    const v = fxValues(x, frame);
    if (v) return v.dy;
  }
  return 0;
}

/** The effect active at a reel time (the first one, effects do not overlap; slides aside). */
export function fxAt(
  items: readonly FxFrames[],
  ms: number,
  fps: number,
): (FxValues & { kind: FxAnyKind }) | null {
  const frame = Math.floor((ms * fps) / 1000 + 1e-6);
  for (const x of items) {
    if (x.kind === "slide") continue;
    const v = fxValues(x, frame);
    if (v) return { ...v, kind: x.kind };
  }
  return null;
}

/** A new effect at ``atMs``: a transition snaps to a cut within 1.5 s (its peak on the cut). */
export function newFx(
  kind: FxKind,
  atMs: number,
  seams: readonly number[],
  lengthMs: number,
): FxLike & {
  approved: boolean;
  note: string;
} {
  const [lead, tail] = FX_TIMING[kind];
  const close = seams
    .filter((s) => Math.abs(s - atMs) <= 1500)
    .sort((x, y) => Math.abs(x - atMs) - Math.abs(y - atMs));
  const near = kind === "shake" ? undefined : close[0];
  const peak = Math.round(near ?? atMs);
  const start = Math.max(0, peak - lead);
  return {
    id: crypto.randomUUID(),
    kind,
    start_ms: start,
    end_ms: Math.min(lengthMs, Math.max(start + 1, peak + tail)),
    lead_ms: peak - start,
    strength: 1,
    direction: "left",
    approved: true,
    note: "",
  };
}
