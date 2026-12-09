import { describe, expect, it } from "vitest";
import { buildScene, SCENE_SPECS, SCENES } from "./scenes";
import { ema, macd, rsi } from "./ta";

const VARIANTS = Array.from({ length: 12 }, (_, i) => i + 1);

describe("illustrative TA scenes", () => {
  it("are the same for the same variant and differ between variants", () => {
    expect(buildScene("macd_bull_cross", 3)).toEqual(buildScene("macd_bull_cross", 3));
    expect(buildScene("macd_bull_cross", 3).candles).not.toEqual(buildScene("macd_bull_cross", 4).candles);
  });

  for (const id of SCENES)
    it(`${id}: the event really happens, inside the window, for every variant`, () => {
      for (const v of VARIANTS) {
        const s = buildScene(id, v);
        const closes = s.candles.map((c) => c[4]);
        const e = s.event;
        expect(e, `${id} v${v}`).toBeGreaterThan(s.first + 5);
        expect(e).toBeLessThan(s.candles.length - 3);
        expect(s.bull).toBe(!SCENE_SPECS[id].bear);
        const sign = s.bull ? 1 : -1;
        if (s.panel === "macd") {
          const m = macd(closes);
          const d = (i: number) => sign * ((m.macd[i] as number) - (m.signal[i] as number));
          expect(d(e - 1)).toBeLessThan(0);
          expect(d(e)).toBeGreaterThanOrEqual(0);
          expect(sign * (m.macd[e] as number)).toBeLessThan(0); // the cross happens below zero
        } else if (id === "rsi_oversold" || id === "rsi_overbought") {
          const r = rsi(closes);
          const zone = s.bull ? 30 : 70;
          expect(sign * ((r[e - 1] as number) - zone)).toBeLessThan(0);
          expect(sign * ((r[e] as number) - zone)).toBeGreaterThanOrEqual(0);
        } else if (s.pivots) {
          const [a, b] = s.pivots;
          const r = rsi(closes);
          expect(sign * (closes[b] - closes[a]), `${id} v${v} price`).toBeLessThan(0); // lower low
          expect(sign * ((r[b] as number) - (r[a] as number)), `${id} v${v} rsi`).toBeGreaterThan(0); // higher RSI
          expect(a).toBeGreaterThanOrEqual(s.first);
        } else if (s.emas.length) {
          const [e50, e200] = [ema(closes, 50), ema(closes, 200)];
          expect(sign * ((e50[e - 1] as number) - (e200[e - 1] as number))).toBeLessThan(0);
          expect(sign * ((e50[e] as number) - (e200[e] as number))).toBeGreaterThanOrEqual(0);
        } else if (s.level) {
          const lvl = s.level.price;
          if (id === "support_bounce" || id === "resistance_reject") {
            expect(Math.abs(closes[e] - lvl)).toBeLessThan(1.6); // the second test of the level
            expect(sign * (closes[s.candles.length - 1] - closes[e])).toBeGreaterThan(5); // then the bounce
          } else {
            expect(sign * (closes[e] - lvl)).toBeGreaterThan(0); // closes through the level
            expect(sign * (closes[e - 8] - lvl)).toBeLessThan(0.5); // from below it
          }
        }
      }
    });
});
