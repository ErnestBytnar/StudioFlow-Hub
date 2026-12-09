import { describe, expect, it } from "vitest";
import { type FxLike, fxAt, fxFrames, fxValues, newFx, slideAt, splitSlide, splitSlides } from "./fx";

// Shared with plugins/reel/tests/test_fx.py: (effect at 25 fps, reel frame, values).
const WHIP: FxLike = { id: "w", kind: "whip", start_ms: 1200, end_ms: 1800, lead_ms: 280, strength: 1 };
const SLIDE: FxLike = { id: "s", kind: "slide", start_ms: 1000, end_ms: 4000, offset: 0.35 };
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
  [SLIDE, 24, null],
  [SLIDE, 25, { dy: 0 }],
  [SLIDE, 28, { dy: 0.0378 }],
  [SLIDE, 33, { dy: 0.3388 }],
  [SLIDE, 60, { dy: 0.35 }],
  [SLIDE, 95, { dy: 0.317347 }],
  [SLIDE, 98, { dy: 0.032653 }],
  [SLIDE, 100, null],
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

  it("moves the speaker into the half a split screen leaves (same numbers as the core)", () => {
    expect(splitSlide({ half: "top", ratio: 0.5 })).toBe(0.35);
    expect(splitSlide({ half: "bottom", ratio: 0.5 })).toBe(-0.15);
    expect(splitSlide({ half: "top", ratio: 0.25 })).toBe(0.225);
    expect(splitSlide({ half: "bottom", ratio: 0.75 })).toBe(-0.275);
    const g = { id: "g", template: "split", start_ms: 1000, end_ms: 4000, approved: true, asset_id: "a" };
    const slides = splitSlides([
      g,
      { ...g, id: "h", asset_id: null },
      { ...g, id: "i", params: { shift: false } },
    ]);
    expect(slides.map((x) => [x.id, x.offset])).toEqual([["slide-g", 0.35]]);
    const fx = fxFrames([...slides, WHIP], 25);
    expect(slideAt(fx, 2400, 25)).toBeCloseTo(0.35, 4);
    expect(fxAt(fx, 1330, 25)?.kind).toBe("whip");
  });

  it("puts a new transition on the nearest cut", () => {
    const x = newFx("whip", 2000, [800, 2400], 6000);
    expect([x.start_ms, x.end_ms, x.lead_ms]).toEqual([2200, 2640, 200]);
    const s = newFx("shake", 2000, [2400], 6000);
    expect([s.start_ms, s.end_ms]).toEqual([2000, 2420]);
  });
});
