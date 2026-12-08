import { describe, expect, it } from "vitest";
import type { CaptionChunk } from "../api/client";
import { autoEmphasis, layoutChunk } from "../motion/captions";
import { chunkText, editChunkText, splitDecor } from "./captions";
import { fitCrop, slots } from "./geometry";
import { parseClockMs } from "./time";

const chunk: CaptionChunk = {
  id: "c1",
  start_ms: 0,
  end_ms: 900,
  approved: false,
  words: [
    { text: "Bitcoin", start_ms: 0, end_ms: 400, emph: null, decor: null },
    { text: "rośnie.", start_ms: 450, end_ms: 900, emph: null, decor: null },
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
  it("marks key words with *stars* and keeps them when shown again", () => {
    const out = editChunkText(chunk, "Bitcoin *rośnie.*");
    expect(out.words.map((w) => w.emph)).toEqual([false, true]);
    expect(chunkText(out)).toBe("Bitcoin *rośnie.*");
    expect(editChunkText(chunk, "Bitcoin rośnie").words[0].emph).toBeNull();
  });
  it("guesses the key phrase: numbers, then long words at the end", () => {
    const w = (t: string) => ({ text: t, start_ms: 0, end_ms: 1 });
    const flags = (s: string) => autoEmphasis(s.split(" ").map(w));
    expect(flags("nie patrzeć na aplikację giełdową")).toEqual([false, false, false, true, true]);
    expect(flags("cena to 82 tysiące")).toEqual([false, false, true, true]);
    expect(flags("i to jest")).toEqual([false, false, false]);
  });
  it("puts a key word on its own line and never ends a line with a one-letter word", () => {
    const words = "idę w górę"
      .split(" ")
      .map((t, i) => ({ text: t, start_ms: i * 100, end_ms: i * 100 + 90 }));
    const style = { size: 78, position: 0.4, color: "#fff", highlight: "#f80", punctuation: false } as never;
    const L = layoutChunk(
      { id: "c", start_ms: 0, end_ms: 300, words: words.map((x, i) => ({ ...x, emph: i === 2 })) },
      { ...(style as object), preset: "kinetic" } as never,
    );
    const lineOf = (i: number) => L.words.find((p) => p.i === i)?.y;
    expect(lineOf(1)).toBe(lineOf(2)); // "w" moves to the key word's line
    expect(lineOf(0)).not.toBe(lineOf(2));
  });
});

describe("caption decorations", () => {
  it("reads word[_] word[=] word[o] word[🔥] and writes them back", () => {
    expect(splitDecor("ATH[o]")).toEqual({ text: "ATH", decor: "circle" });
    expect(splitDecor("spadki[_]")).toEqual({ text: "spadki", decor: "underline" });
    expect(splitDecor("*bitcoin*[=]")).toEqual({ text: "*bitcoin*", decor: "marker" });
    expect(splitDecor("rakieta[🚀]")).toEqual({ text: "rakieta", decor: "🚀" });
    expect(splitDecor("tablica[x]")).toEqual({ text: "tablica[x]", decor: null });
    const chunk: CaptionChunk = {
      id: "c",
      start_ms: 0,
      end_ms: 900,
      approved: true,
      words: [
        { text: "Nowe", start_ms: 0, end_ms: 300, emph: null, decor: null },
        { text: "ATH", start_ms: 300, end_ms: 600, emph: null, decor: null },
        { text: "dziś", start_ms: 600, end_ms: 900, emph: null, decor: null },
      ],
    };
    const edited = editChunkText(chunk, "Nowe *ATH*[o] dziś[🔥]");
    expect(edited.words.map((w) => [w.text, w.emph, w.decor, w.start_ms])).toEqual([
      ["Nowe", false, null, 0],
      ["ATH", true, "circle", 300],
      ["dziś", false, "🔥", 600],
    ]);
    expect(chunkText(edited)).toBe("Nowe *ATH*[o] dziś[🔥]");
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
