import { describe, expect, it } from "vitest";
import { type Candle, ema, macd, niceTicks, parseLevels, peak, rsi } from "./ta";

// StockCharts worked examples ("Moving Averages", "RSI"); reference values computed independently.
const EMA_IN = [
  22.27, 22.19, 22.08, 22.17, 22.18, 22.13, 22.23, 22.43, 22.24, 22.29, 22.15, 22.39, 22.38, 22.61, 23.36,
  24.05, 23.75, 23.83, 23.95, 23.63, 23.82, 23.87, 23.65, 23.19, 23.1, 23.33, 22.68, 23.1, 22.4, 22.17,
];
const EMA_OUT = [
  22.22, 22.21, 22.24, 22.27, 22.33, 22.52, 22.8, 22.97, 23.13, 23.28, 23.34, 23.43, 23.51, 23.53, 23.47,
  23.4, 23.39, 23.26, 23.23, 23.08, 22.92,
];
const RSI_IN = [
  44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.1, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28,
  46.0, 46.03, 46.41, 46.22, 45.64, 46.21,
];
const RSI_OUT = [70.46, 66.25, 66.48, 69.35, 66.29, 57.92, 62.88];

describe("technical analysis", () => {
  it("EMA 10 seeds with the average and follows the reference", () => {
    const e = ema(EMA_IN, 10);
    expect(e.slice(0, 9).every((v) => v === null)).toBe(true);
    e.slice(9).forEach((v, i) => {
      expect(v).toBeCloseTo(EMA_OUT[i], 2);
    });
  });

  it("RSI 14 uses Wilder's smoothing", () => {
    const r = rsi(RSI_IN, 14);
    expect(r[13]).toBeNull();
    r.slice(14).forEach((v, i) => {
      expect(v).toBeCloseTo(RSI_OUT[i], 2);
    });
    expect(rsi([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16])[15]).toBe(100);
  });

  it("MACD = EMA12 - EMA26, signal EMA9 of it", () => {
    const closes = Array.from({ length: 60 }, (_, i) => 100 + Math.sin(i / 5) * 10 + i * 0.3);
    const m = macd(closes);
    expect(m.macd[24]).toBeNull();
    expect(m.macd[25]).not.toBeNull();
    expect(m.signal[25 + 7]).toBeNull();
    expect(m.signal[25 + 8]).not.toBeNull();
    const e12 = ema(closes, 12);
    const e26 = ema(closes, 26);
    expect(m.macd[40]).toBeCloseTo((e12[40] as number) - (e26[40] as number), 10);
    expect(m.hist[59]).toBeCloseTo((m.macd[59] as number) - (m.signal[59] as number), 10);
  });

  it("finds the peak, a new ATH and spoken levels", () => {
    const c: Candle[] = [
      [0, 1, 5, 1, 2, 1],
      [1, 2, 9, 2, 3, 1],
      [2, 3, 4, 2, 3, null],
    ];
    expect(peak(c, 9)).toEqual({ index: 1, isAth: true });
    expect(peak(c, 12)).toEqual({ index: 1, isAth: false });
    expect(parseLevels("64k WSPARCIE\n85 000 OPÓR; 0,52 cel")).toEqual([
      { price: 64000, label: "WSPARCIE" },
      { price: 85000, label: "OPÓR" },
      { price: 0.52, label: "cel" },
    ]);
  });

  it("price axis uses round ticks", () => {
    expect(niceTicks(56700, 64081)).toEqual([58000, 60000, 62000, 64000]);
    expect(niceTicks(0.4812, 0.5233)).toEqual([0.5, 0.52]);
  });
});

describe("fear & greed zones", () => {
  it("follow alternative.me's classification", async () => {
    const { zoneOf } = await import("./templates/sentiment");
    expect([0, 24, 25, 46, 47, 54, 55, 75, 76, 100].map((v) => zoneOf(v).label)).toEqual([
      "SKRAJNY STRACH",
      "SKRAJNY STRACH",
      "STRACH",
      "STRACH",
      "NEUTRALNIE",
      "NEUTRALNIE",
      "CHCIWOŚĆ",
      "CHCIWOŚĆ",
      "SKRAJNA CHCIWOŚĆ",
      "SKRAJNA CHCIWOŚĆ",
    ]);
  });
});
