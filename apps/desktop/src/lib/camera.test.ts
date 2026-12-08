import { describe, expect, it } from "vitest";
import { cameraAt, cameraFrames, cameraZoom } from "./camera";

// Shared with plugins/reel/tests/test_camera.py: (reel ms, zoom) at 25 fps.
const MOVE = { id: "c", start_ms: 400, end_ms: 2600, zoom: 1.5, ease_in_ms: 480, ease_out_ms: 400 };
const VECTORS: [number, number][] = [
  [0, 1.0],
  [400, 1.0],
  [520, 1.0781],
  [640, 1.25],
  [880, 1.5],
  [2000, 1.5],
  [2400, 1.25],
  [2600, 1.0],
];

describe("camera", () => {
  it("follows the shared curve", () => {
    const [m] = cameraFrames([MOVE], 25);
    for (const [ms, zoom] of VECTORS) expect(cameraZoom(m, (ms * 25) / 1000)).toBeCloseTo(zoom, 4);
  });

  it("shares a short move between easing in and out", () => {
    const [m] = cameraFrames([{ ...MOVE, end_ms: 800 }], 25);
    expect([m.frames, m.in + m.out]).toEqual([10, 10]);
  });

  it("moves only the target's layers", () => {
    const moves = cameraFrames(
      [MOVE, { id: "w", start_ms: 3000, end_ms: 4000, zoom: 1.3, target: "chart" }],
      25,
    );
    expect(cameraAt(moves, "face", 1000, 25)?.zoom).toBe(1.5);
    expect(cameraAt(moves, "chart", 1000, 25)).toBeNull();
    expect(cameraAt(moves, "chart", 3500, 25)).toMatchObject({ ax: 0.5, ay: 0.5 });
  });
});
