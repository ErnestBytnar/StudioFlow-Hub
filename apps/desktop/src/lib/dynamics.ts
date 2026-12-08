/** "Puste miejsca" (ADR 0007, F10): stretches of the reel where the picture does not change
 * for longer than the client's threshold. Counted from the reel's layers, approved ones only
 * (proposals do not reach the render): cuts, graphics in and out, camera moves. */

export interface Span {
  start_ms: number;
  end_ms: number;
}

interface Layered extends Span {
  approved?: boolean;
  template?: string;
}

export interface Dynamics {
  gaps: Span[];
  /** Picture changes inside the reel. */
  changes: number;
  /** Average time between changes, ms. */
  everyMs: number;
}

/** Graphics that keep moving while on screen (no still stretch under them). */
const BUSY = new Set(["ranking", "tier_list", "chart"]);

export function stillGaps(
  lengthMs: number,
  seams: number[],
  graphics: Layered[],
  camera: Layered[],
  maxStillMs: number,
): Dynamics {
  if (lengthMs <= 0) return { gaps: [], changes: 0, everyMs: 0 };
  const shown = [...graphics, ...camera].filter((x) => x.approved !== false);
  const events = new Set<number>([0, lengthMs]);
  for (const s of seams) if (s > 0 && s < lengthMs) events.add(s);
  for (const x of shown) {
    if (x.template === "progress_bar") continue; // a constant bar is not a change
    for (const t of [x.start_ms, x.end_ms]) if (t > 0 && t < lengthMs) events.add(t);
  }
  const busy = shown
    .filter((x) => x.template && BUSY.has(x.template))
    .sort((a, b) => a.start_ms - b.start_ms);
  const times = [...events].sort((a, b) => a - b);
  const gaps: Span[] = [];
  for (let i = 1; i < times.length; i++) {
    // The still stretch minus the parts under a moving graphic.
    let parts: Span[] = [{ start_ms: times[i - 1], end_ms: times[i] }];
    for (const b of busy) {
      parts = parts.flatMap((p) => {
        if (b.end_ms <= p.start_ms || b.start_ms >= p.end_ms) return [p];
        const out: Span[] = [];
        if (b.start_ms > p.start_ms) out.push({ start_ms: p.start_ms, end_ms: b.start_ms });
        if (b.end_ms < p.end_ms) out.push({ start_ms: b.end_ms, end_ms: p.end_ms });
        return out;
      });
    }
    gaps.push(...parts.filter((p) => p.end_ms - p.start_ms > maxStillMs));
  }
  const changes = times.length - 2;
  return { gaps, changes, everyMs: Math.round(lengthMs / (changes + 1)) };
}
