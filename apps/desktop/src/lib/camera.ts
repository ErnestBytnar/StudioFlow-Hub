/** Camera moves on the reel (ADR 0007), mirroring ``camera_frames``/``camera_zoom`` in
 * studioflow_sdk/reel_otio.py: frame-snapped moves, smoothstep in and out. The preview shows
 * the smooth zoom of the express render (Resolve gets a jump zoom on its own clip). */

import { ZOOM_ANCHOR_Y, ZOOM_ROLES } from "./geometry";

export interface CameraMoveIn {
  id: string;
  start_ms: number;
  end_ms: number;
  zoom?: number;
  ease_in_ms?: number;
  ease_out_ms?: number;
  target?: "speaker" | "chart";
  focus_x?: number | null;
  focus_y?: number | null;
  approved?: boolean;
}

export interface CameraFrames {
  id: string;
  start: number;
  frames: number;
  in: number;
  out: number;
  zoom: number;
  ax: number;
  ay: number;
  roles: string[];
}

const ROLES: Record<string, readonly string[]> = { speaker: ZOOM_ROLES, chart: ["chart"] };
const ANCHOR: Record<string, [number, number]> = { speaker: [0.5, ZOOM_ANCHOR_Y], chart: [0.5, 0.5] };

/** Python's round(): halves go to the even neighbour. */
function roundEven(x: number): number {
  const r = Math.round(x);
  return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
}

export function cameraFrames(moves: CameraMoveIn[], fps: number): CameraFrames[] {
  const fr = (ms: number | undefined) => roundEven(((ms ?? 0) * fps) / 1000);
  const out: CameraFrames[] = [];
  for (const m of moves) {
    const start = fr(m.start_ms);
    const n = fr(m.end_ms) - start;
    const zoom = m.zoom ?? 1;
    if (n <= 0 || zoom <= 1) continue;
    const target = m.target ?? "speaker";
    const [dx, dy] = ANCHOR[target] ?? [0.5, 0.5];
    let ein = Math.min(fr(m.ease_in_ms), n);
    let eout = Math.min(fr(m.ease_out_ms), n);
    if (ein + eout > n) {
      const a = Math.floor((n * ein) / (ein + eout));
      ein = a;
      eout = n - a;
    }
    out.push({
      id: m.id,
      start,
      frames: n,
      in: ein,
      out: eout,
      zoom,
      ax: m.focus_x ?? dx,
      ay: m.focus_y ?? dy,
      roles: [...(ROLES[target] ?? [])],
    });
  }
  return out.sort((a, b) => a.start - b.start);
}

export function cameraZoom(m: CameraFrames, frame: number): number {
  if (frame < m.start || frame >= m.start + m.frames) return 1;
  const a = m.in <= 0 ? 1 : Math.min(1, Math.max(0, (frame - m.start) / m.in));
  const b = m.out <= 0 ? 1 : Math.min(1, Math.max(0, (m.start + m.frames - frame) / m.out));
  const u = Math.min(a, b);
  return 1 + (m.zoom - 1) * u * u * (3 - 2 * u);
}

/** The camera on a layer at a reel time: zoom and the point that stays put, or null. */
export function cameraAt(
  moves: CameraFrames[],
  role: string,
  reelMs: number,
  fps: number,
): { zoom: number; ax: number; ay: number } | null {
  const frame = Math.floor((reelMs * fps) / 1000);
  for (const m of moves) {
    if (!m.roles.includes(role) || frame < m.start || frame >= m.start + m.frames) continue;
    return { zoom: cameraZoom(m, frame), ax: m.ax, ay: m.ay };
  }
  return null;
}
