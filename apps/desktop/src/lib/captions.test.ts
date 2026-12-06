import { describe, expect, it } from "vitest";
import type { CaptionChunk } from "../api/client";
import { activeWordIndex, displayWord, editChunkText } from "./captions";
import { fitCrop, slots } from "./geometry";
import { parseClockMs } from "./time";

const chunk: CaptionChunk = {
  id: "c1",
  start_ms: 0,
  end_ms: 900,
  approved: false,
  words: [
    { text: "Bitcoin", start_ms: 0, end_ms: 400 },
    { text: "rośnie.", start_ms: 450, end_ms: 900 },
  ],
};

describe("captions", () => {
  it("keeps timings when the word count is unchanged", () => {
    const out = editChunkText(chunk, "BTC rośnie");
    expect(out.words.map((w) => [w.text, w.start_ms])).toEqual([
      ["BTC", 0],
      ["rośnie", 450],
    ]);
  });
  it("redistributes timings when words are added", () => {
    const out = editChunkText(chunk, "Bitcoin mocno rośnie");
    expect(out.words).toHaveLength(3);
    expect(out.words[0].start_ms).toBe(0);
    expect(out.words[2].end_ms).toBe(900);
    for (const w of out.words) expect(Number.isInteger(w.start_ms)).toBe(true);
  });
  it("uppercases Polish letters and strips punctuation", () => {
    const style = { uppercase: true, punctuation: false } as never;
    expect(displayWord("żółć.", style)).toBe("ŻÓŁĆ");
  });
  it("finds the active word", () => {
    expect(activeWordIndex(chunk, 500)).toBe(1);
  });
});

describe("geometry", () => {
  it("face_chart slots fill 1080x1920", () => {
    const s = slots({ layout: "face_chart", split: 0.42 } as never);
    expect(s.reduce((a, x) => a + x.h, 0)).toBe(1920);
  });
  it("crop keeps aspect and stays inside the frame", () => {
    const c = fitCrop({ x: 0.9, y: 0.9, w: 0.3, h: 0.3 }, 1920, 1080, 1);
    expect(c.x + c.w).toBeLessThanOrEqual(1.0000001);
    expect((c.w * 1920) / (c.h * 1080)).toBeCloseTo(1, 5);
  });
});

describe("time", () => {
  it("parses clock input exactly", () => {
    expect(parseClockMs("1:02:03.5")).toBe(3_723_500);
    expect(parseClockMs("12:30")).toBe(750_000);
    expect(parseClockMs("abc")).toBeNull();
  });
});
