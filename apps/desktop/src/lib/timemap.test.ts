import { describe, expect, it } from "vitest";
import { piecesOf, reelLength, skipTo, toReel, toSource } from "./timemap";

const media = {
  in_ms: 0,
  out_ms: 4000,
  cuts: [
    [1000, 2000],
    [3000, 4000],
  ],
  probe: { fps: { num: 25, den: 1 } },
};

describe("timemap", () => {
  it("maps between source and reel time", () => {
    const ps = piecesOf(media);
    expect(reelLength(ps)).toBe(2000);
    expect(toReel(1500, ps)).toBe(500);
    expect(toReel(2500, ps)).toBeNull();
    expect(toSource(1200, ps)).toBe(3200);
  });

  it("matches the core at 29.97 fps (whole frames)", () => {
    const ps = piecesOf({
      ...media,
      cuts: [
        [0, 1001],
        [5005, 6006],
      ],
      probe: { fps: { num: 30000, den: 1001 } },
    });
    expect(ps.map((p) => p.reelIn)).toEqual([0, 1001]);
  });

  it("skips what was cut during playback", () => {
    const ps = piecesOf(media);
    expect(skipTo(500, ps)).toBe(1000);
    expect(skipTo(1500, ps)).toBeNull();
    expect(skipTo(1990, ps, 20)).toBe(3000);
    expect(skipTo(3995, ps, 20)).toBe(1000); // loop
    expect(skipTo(4200, ps)).toBe(1000);
  });

  it("without a rough cut is the plain in..out range", () => {
    const ps = piecesOf({ in_ms: 500, out_ms: 3500, probe: {} });
    expect(reelLength(ps)).toBe(3000);
    expect(toSource(100, ps)).toBe(600);
  });
});

describe("punch-in", () => {
  it("zooms every other piece after a cut", async () => {
    const { pieceZoom } = await import("./timemap");
    const ps = piecesOf(media);
    expect(pieceZoom(500, ps, 1.15)).toBe(1);
    expect(pieceZoom(1500, ps, 1.15)).toBe(1.15);
    expect(pieceZoom(500, piecesOf({ ...media, cuts: null }), 1.15)).toBe(1);
  });

  it("matches the SDK crop", async () => {
    const { zoomCrop } = await import("./geometry");
    // SDK: 1080x1920 at 1.5 -> x 180, y 256, w 720, h 1280 (pixels)
    const c = zoomCrop({ x: 0, y: 0, w: 1, h: 1 }, 1.5);
    expect([c.x * 1080, c.y * 1920, c.w * 1080, c.h * 1920].map(Math.round)).toEqual([180, 256, 720, 1280]);
  });
});
