import { describe, expect, it } from "vitest";
import { clipBounds, resolveParams, TEMPLATE_IDS, templateOf } from "./engine";
import { changeSign, countText, parseNumber, richWords } from "./format";
import { ANIM_IN, ANIM_OUT, inLength, stateAt } from "./presets";
import { cardRect, clipMs, splitRect, videoCard } from "./templates/video";
import { DEFAULT_BRAND, NO_ASSETS } from "./types";

describe("numbers", () => {
  it("parses spoken values and counts up keeping their format", () => {
    expect(parseNumber("82k")).toMatchObject({ value: 82, suffix: "k", decimals: 0 });
    expect(parseNumber("+3,4%")).toMatchObject({ prefix: "+", value: 3.4, decimals: 1, sep: "," });
    expect(parseNumber("82 000 $")).toMatchObject({ value: 82000, grouped: true, suffix: " $" });
    expect(parseNumber("UWAGA")).toBeNull();
    expect(countText("82k", 0.5)).toBe("41k");
    expect(countText("82 000 $", 0.25)).toBe("20 500 $");
    expect(countText("+3,4%", 0.5)).toBe("+1,7%");
    expect(countText("82k", 1)).toBe("82k");
    expect(changeSign("-2%")).toBe(-1);
    expect(changeSign("+2%")).toBe(1);
  });

  it("splits *highlighted* words", () => {
    expect(richWords("Nikt wam *tego* nie")).toEqual([
      { text: "Nikt", hi: false },
      { text: "wam", hi: false },
      { text: "tego", hi: true },
      { text: "nie", hi: false },
    ]);
  });
});

describe("presets", () => {
  it("every preset starts hidden or small and settles exactly at rest", () => {
    for (const a of ANIM_IN) {
      const end = stateAt(1500, 3000, a, "none", "none", 400, 200);
      expect(end.alpha).toBe(1);
      expect(end.scale).toBeCloseTo(1, 6);
      expect(Math.abs(end.dx) + Math.abs(end.dy)).toBeLessThan(1e-6);
      if (a !== "none" && a !== "wipe") {
        const start = stateAt(0, 3000, a, "none", "none", 400, 200);
        expect(start.alpha < 0.05 || start.scale !== 1 || start.dy !== 0 || start.dx !== 0).toBe(true);
      }
    }
    for (const a of ANIM_OUT) {
      const last = stateAt(3000, 3000, "none", a, "none", 400, 200);
      if (a !== "none" && a !== "wipe") expect(last.alpha).toBeLessThan(0.05);
    }
    expect(stateAt(3000, 3000, "none", "wipe", "none", 400, 200).wipeFrom).toBeCloseTo(1);
  });

  it("entrance never takes more than ~half of a short graphic", () => {
    expect(inLength("drop", 800)).toBeCloseTo(360);
    expect(inLength("pop", 5000)).toBe(560);
  });

  it("is deterministic (preview and render get the same frames)", () => {
    const a = stateAt(1234.5, 4000, "drop", "pop", "float", 300, 120);
    const b = stateAt(1234.5, 4000, "drop", "pop", "float", 300, 120);
    expect(a).toEqual(b);
  });
});

describe("templates", () => {
  it("fill missing params with defaults and fall back to a picture", () => {
    const tpl = templateOf("price_card");
    expect(resolveParams(tpl, { price: "1 $" })).toMatchObject({ price: "1 $", symbol: "BTC", count: true });
    expect(templateOf("no_such").id).toBe("image");
    expect(TEMPLATE_IDS).toContain("big_number");
  });

  it("render bounds stay inside the frame", () => {
    const opts = { outW: 1080, outH: 1920, brand: DEFAULT_BRAND, assets: NO_ASSETS };
    // Measuring needs a canvas: in Node only the fixed-size templates can be checked.
    const b = clipBounds(
      {
        id: "x",
        template: "level_line",
        params: {},
        start_ms: 0,
        end_ms: 1000,
        x: 0.5,
        y: 0.5,
        w: 0.9,
        anim_in: "none",
        anim_out: "fade",
      },
      opts,
      25,
    );
    expect(b).not.toBeNull();
    expect(b && b.x >= 0 && b.y >= 0 && b.x + b.w <= 1080 && b.y + b.h <= 1920).toBe(true);
  });
});

describe("lists", () => {
  it("parses ranking and tier entries with times", async () => {
    const { parseEntries } = await import("./templates/lists");
    expect(parseEntries("9 Aster @1.2\n8. Toncoin @0:03,5\nS Samochód\n\nzła linia")).toEqual([
      { key: "9", label: "Aster", at: 1200 },
      { key: "8", label: "Toncoin", at: 3500 },
      { key: "S", label: "Samochód", at: 5300 },
      { key: "ZŁA", label: "linia", at: 7100 },
    ]);
  });
});

describe("new templates (E7)", () => {
  it("drum digits spin and land exactly on the value, left to right", async () => {
    const { drumCells } = await import("./templates/stats");
    const shown = (t: number) =>
      drumCells("82 000 $", t)
        .map((c) => (c.pos === null ? c.ch : String(Math.floor(c.pos) % 10)))
        .join("");
    expect(shown(0)).toBe("00 000 $");
    expect(shown(5000)).toBe("82 000 $");
    expect(drumCells("UWAGA", 300).every((c) => c.pos === null)).toBe(true);
    // The first digit lands before the last one; the right columns spin more.
    const at = (t: number) => drumCells("82 000 $", t).map((c) => c.pos);
    expect(at(1000)[0]).toBe(18);
    expect(at(1000)[5] ?? 0).toBeLessThan(at(5000)[5] ?? 0);
    expect(at(5000)[5]).toBe(40);
  });

  it("glitch and pictogram timing are deterministic", async () => {
    const { glitchAt, GLITCH_MS } = await import("./templates/news");
    const { pictoTimes } = await import("./templates/stats");
    expect(glitchAt(123)).toEqual(glitchAt(123));
    expect(glitchAt(GLITCH_MS).on).toBe(false);
    const p = pictoTimes(10, 3);
    expect(p.appear).toHaveLength(10);
    expect(p.fill).toHaveLength(3);
    expect(p.fill[0]).toBeGreaterThan(p.appear[9]);
  });
});

describe("video clips", () => {
  const frame = (p: Record<string, unknown>, t: number, video?: (id: string, ms: number) => null) => ({
    t,
    dur: 3000,
    inMs: 0,
    p: resolveParams(templateOf("video_card"), p),
    brand: DEFAULT_BRAND,
    assets: { ...NO_ASSETS, video },
    assetId: "k",
    px: 1,
    animIn: "pop",
    pulse: 0,
  });

  it("asks the source for clip time = start in the clip + graphic time", () => {
    const asked: number[] = [];
    const ctx = new Proxy({}, { get: () => () => undefined }) as unknown as CanvasRenderingContext2D;
    const f = frame({ from_ms: 1500 }, 400, (_id, ms) => {
      asked.push(ms);
      return null;
    });
    expect(clipMs(f)).toBe(1900);
    videoCard.draw(ctx, f, videoCard.size(ctx, f));
    expect(asked).toEqual([1900]);
  });

  it("card height follows the aspect and the label; b-roll lands in a card inside the frame", () => {
    const ctx = new Proxy({}, { get: () => () => undefined }) as unknown as CanvasRenderingContext2D;
    expect(videoCard.size(ctx, frame({}, 0))).toEqual({ w: 900, h: 506.25 });
    expect(videoCard.size(ctx, frame({ aspect: "1:1", label: "Reuters" }, 0))).toEqual({ w: 900, h: 976 });
    for (const where of ["top", "middle", "bottom"]) {
      const r = cardRect(where, 9 / 16);
      expect(r.x).toBeGreaterThan(0);
      expect(r.y).toBeGreaterThan(0);
      expect(r.y + r.h).toBeLessThan(1920);
    }
  });

  it("split takes the top or bottom part of the frame, within limits", () => {
    expect(splitRect("top", 0.5)).toEqual({ x: 0, y: 0, w: 1080, h: 960 });
    expect(splitRect("bottom", 0.4)).toEqual({ x: 0, y: 1152, w: 1080, h: 768 });
    expect(splitRect("top", 0.95).h).toBe(1440);
  });
});
