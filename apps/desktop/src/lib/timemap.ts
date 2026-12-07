/** Source time <-> reel time for a rough cut, mirroring core/studioflow_core/services/timemap.py.
 * The reel plays the kept source pieces back to back; piece starts come from whole frames,
 * so the preview shows the same frame as the render. */

export interface Piece {
  srcIn: number; // ms
  srcOut: number;
  reelIn: number;
}

export interface CutMedia {
  in_ms: number;
  out_ms: number;
  cuts?: number[][] | null;
  probe: { fps?: { num: number; den: number } };
}

export function piecesOf(m: CutMedia): Piece[] {
  const fps = m.probe.fps ? m.probe.fps.num / m.probe.fps.den : 25;
  const ranges = m.cuts?.length ? m.cuts : [[m.in_ms, m.out_ms]];
  const out: Piece[] = [];
  let frames = 0;
  for (const [a, b] of ranges) {
    const fa = Math.round((a * fps) / 1000);
    const fb = Math.round((b * fps) / 1000);
    if (fb <= fa) continue;
    out.push({ srcIn: a, srcOut: b, reelIn: Math.round((frames / fps) * 1000) });
    frames += fb - fa;
  }
  return out;
}

export function reelLength(ps: Piece[]): number {
  const last = ps[ps.length - 1];
  return last ? last.reelIn + last.srcOut - last.srcIn : 0;
}

/** Reel time of a source moment, or null when it was cut out. */
export function toReel(srcMs: number, ps: Piece[]): number | null {
  for (const p of ps) if (srcMs >= p.srcIn && srcMs < p.srcOut) return p.reelIn + srcMs - p.srcIn;
  return null;
}

/** Source time of a reel moment (clamped to the reel). */
export function toSource(reelMs: number, ps: Piece[]): number {
  for (let i = ps.length - 1; i >= 0; i--) {
    const p = ps[i];
    if (reelMs >= p.reelIn) return Math.min(p.srcOut, p.srcIn + reelMs - p.reelIn);
  }
  return ps[0]?.srcIn ?? reelMs;
}

/** Where playback must jump: the start of the next kept piece when ``srcMs`` is in a cut
 * (or ``leadMs`` before a piece ends), the first piece after the end, else null. */
export function skipTo(srcMs: number, ps: Piece[], leadMs = 0): number | null {
  if (!ps.length) return null;
  for (let i = 0; i < ps.length; i++) {
    const p = ps[i];
    if (srcMs < p.srcIn) return p.srcIn;
    if (srcMs < p.srcOut - leadMs) return null;
    if (srcMs < p.srcOut) return ps[i + 1]?.srcIn ?? ps[0].srcIn;
  }
  return ps[0].srcIn;
}

/** Zoom of the piece playing at ``reelMs``: every other piece after a cut is punched in.
 * Mirrors ``piece_zoom`` in studioflow_sdk/reel_otio.py. */
export function pieceZoom(reelMs: number, ps: Piece[], cutZoom: number): number {
  if (ps.length < 2 || cutZoom <= 1) return 1;
  let index = 0;
  for (let i = 0; i < ps.length; i++) if (reelMs >= ps[i].reelIn) index = i;
  return index % 2 === 1 ? cutZoom : 1;
}
