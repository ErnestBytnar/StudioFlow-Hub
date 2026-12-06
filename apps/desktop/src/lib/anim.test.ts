import { describe, expect, it } from "vitest";
import { animState } from "./anim";

// Same vectors as plugins/graphics/tests/test_graphics.py: the preview must match the render.
const VECTORS: [number, number, string, string, Record<string, number>][] = [
  [0, 2000, "pop", "fade", { scale: 0.0, alpha: 0.0 }],
  [175, 2000, "pop", "fade", { scale: 1.0877, alpha: 1.0 }],
  [1000, 2000, "pop", "fade", { scale: 1.0, alpha: 1.0 }],
  [1875, 2000, "pop", "fade", { scale: 1.0, alpha: 0.5 }],
  [100, 2000, "slide_up", "none", { dy: 0.0437, alpha: 0.1983 }],
  [700, 3000, "draw", "none", { reveal: 0.5, alpha: 1.0 }],
  [100, 400, "fade", "pop", { alpha: 0.5, scale: 1.0 }],
];

describe("animState", () => {
  it.each(VECTORS)("t=%i d=%i %s/%s", (t, d, ain, aout, expected) => {
    const st = animState(t, d, ain, aout) as unknown as Record<string, number>;
    for (const [k, v] of Object.entries(expected)) expect(st[k]).toBeCloseTo(v, 3);
  });
});
