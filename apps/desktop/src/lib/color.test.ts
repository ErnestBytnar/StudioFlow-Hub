import { describe, expect, it } from "vitest";
import { convertSlog3, gradeSlog3 } from "./color";

// Same vectors as plugins/reel/tests/test_grade_audio.py: the preview matches the LUT.
const VECTORS: [[number, number, number], number, [number, number, number]][] = [
  [[0, 0, 0], 0, [0, 0, 0]],
  [[0.406393, 0.406393, 0.406393], 0, [0.4361, 0.4361, 0.4361]],
  [[0.155251, 0.155251, 0.155251], 0, [0.1053, 0.1053, 0.1053]],
  [[1, 1, 1], 0, [1, 1, 1]],
  [[0.55, 0.4, 0.35], 0, [0.7361, 0.3522, 0.2956]],
  [[0.4064, 0.4064, 0.4064], 1, [0.5753, 0.5753, 0.5753]],
];

describe("S-Log3 -> Rec.709", () => {
  it.each(VECTORS)("%j at %d EV", (rgb, ev, expected) => {
    const out = convertSlog3(rgb, ev);
    for (const [i, v] of out.entries()) expect(v).toBeCloseTo(expected[i], 3);
  });

  it("grades canvas pixels like the exact conversion", () => {
    const px = new Uint8ClampedArray([104, 104, 104, 255, 140, 102, 89, 255]);
    gradeSlog3(px);
    const grey = convertSlog3([104 / 255, 104 / 255, 104 / 255]).map((v) => v * 255);
    const skin = convertSlog3([140 / 255, 102 / 255, 89 / 255]).map((v) => v * 255);
    for (const [i, v] of [...grey, 255, ...skin, 255].entries())
      expect(Math.abs(px[i] - v)).toBeLessThanOrEqual(2);
  });
});
