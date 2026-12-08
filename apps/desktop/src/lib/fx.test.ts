import { describe, expect, it } from "vitest";
import { type FxLike, fxAt, fxFrames, fxValues, newFx } from "./fx";

// Shared with plugins/reel/tests/test_fx.py: (effect at 25 fps, reel frame, values).
const WHIP: FxLike = { id: "w", kind: "whip", start_ms: 1200, end_ms: 1800, lead_ms: 280, strength: 1 };
const VECTORS: [FxLike, number, Record<string, number> | null][] = [
  [WHIP, 29, null],
  [WHIP, 30, { dx: 0, blur: 0.06 }],
  [WHIP, 33, { dx: -0.183673, blur: 0.06 }],
  [WHIP, 37, { dx: 1, blur: 0.06 }],
  [WHIP, 40, { dx: 0.390625, blur: 0.06 }],
  [WHIP, 45, null],
  [{ ...WHIP, kind: "zoom", strength: 2 }, 35, { zoom: 1.357143 }],
  [{ ...WHIP, kind: "flash", direction: "right" }, 36, { flash: 0.771429 }],
  [{ ...WHIP, kind: "shake", lead_ms: 0 }, 32, { dx: -0.013258, dy: -0.014853 }],
  [{ ...WHIP, kind: "glitch", lead_ms: 0 }, 33, { dx: -0.024, rgb: 14 }],
];

describe("fx curves", () => {
  it.each(VECTORS)("%o at frame %i", (item, frame, want) => {
    const fx = fxFrames([item], 25)[0];
    const got = fxValues(fx, frame);
    if (want === null) {
      expect(got).toBeNull();
      return;
    }
    for (const [key, value] of Object.entries(want)) {
      expect(got?.[key as keyof typeof got]).toBeCloseTo(value, 4);
    }
  });

  it("snaps like the render and finds the active effect", () => {
    const fx = fxFrames([WHIP, { ...WHIP, end_ms: 1200 }], 25);
    expect(fx.map((x) => [x.start, x.frames, x.peak])).toEqual([[30, 15, 37]]);
    expect(fxAt(fx, 1330, 25)?.dx).toBeCloseTo(-0.183673, 4);
    expect(fxAt(fx, 1000, 25)).toBeNull();
  });

  it("puts a new transition on the nearest cut", () => {
    const x = newFx("whip", 2000, [800, 2400], 6000);
    expect([x.start_ms, x.end_ms, x.lead_ms]).toEqual([2200, 2640, 200]);
    const s = newFx("shake", 2000, [2400], 6000);
    expect([s.start_ms, s.end_ms]).toEqual([2000, 2420]);
  });
});
