/** Technical analysis on candles (ADR 0007 §5): EMA, MACD 12/26/9, RSI 14 (Wilder), ATH.
 * Pure functions on closes; values before an indicator is defined are null. The test vectors
 * (ta.test.ts) follow the StockCharts worked examples. */

export type Candle = [number, number, number, number, number, number | null]; // t, o, h, l, c, v

export interface OhlcData {
  symbol: string;
  name?: string;
  quote?: string;
  interval: string;
  source: string;
  end_ms?: number;
  candles: Candle[];
  ath?: { price: number; t_ms: number } | null;
}

/** EMA seeded with the simple average of the first ``n`` values. */
export function ema(values: readonly (number | null)[], n: number): (number | null)[] {
  const out: (number | null)[] = values.map(() => null);
  const k = 2 / (n + 1);
  const start = values.findIndex((v) => v !== null);
  if (start < 0 || values.length - start < n) return out;
  let e = 0;
  for (let i = start; i < start + n; i++) e += values[i] as number;
  e /= n;
  out[start + n - 1] = e;
  for (let i = start + n; i < values.length; i++) {
    e = (values[i] as number) * k + e * (1 - k);
    out[i] = e;
  }
  return out;
}

export interface Macd {
  macd: (number | null)[];
  signal: (number | null)[];
  hist: (number | null)[];
}

export function macd(closes: readonly number[], fast = 12, slow = 26, sig = 9): Macd {
  const f = ema(closes, fast);
  const s = ema(closes, slow);
  const line = closes.map((_, i) =>
    f[i] !== null && s[i] !== null ? (f[i] as number) - (s[i] as number) : null,
  );
  const signal = ema(line, sig);
  const hist = line.map((m, i) => (m !== null && signal[i] !== null ? m - (signal[i] as number) : null));
  return { macd: line, signal, hist };
}

/** RSI with Wilder's smoothing. */
export function rsi(closes: readonly number[], n = 14): (number | null)[] {
  const out: (number | null)[] = closes.map(() => null);
  if (closes.length <= n) return out;
  let gain = 0;
  let loss = 0;
  for (let i = 1; i <= n; i++) {
    const d = closes[i] - closes[i - 1];
    gain += Math.max(d, 0);
    loss += Math.max(-d, 0);
  }
  gain /= n;
  loss /= n;
  const value = () => (loss === 0 ? 100 : 100 - 100 / (1 + gain / loss));
  out[n] = value();
  for (let i = n + 1; i < closes.length; i++) {
    const d = closes[i] - closes[i - 1];
    gain = (gain * (n - 1) + Math.max(d, 0)) / n;
    loss = (loss * (n - 1) + Math.max(-d, 0)) / n;
    out[i] = value();
  }
  return out;
}

/** Index of the highest high, and whether it is a new all-time high (at or above ``ath``). */
export function peak(candles: readonly Candle[], ath?: number | null): { index: number; isAth: boolean } {
  let index = 0;
  candles.forEach((c, i) => {
    if (c[2] > candles[index][2]) index = i;
  });
  const high = candles[index]?.[2] ?? 0;
  return { index, isAth: ath !== null && ath !== undefined && high >= ath * 0.999 };
}

/** "64k", "85 000", "0,52" -> price levels for lines on the chart. Each line of ``text``:
 * "<price> <label>", e.g. "64000 WSPARCIE" or "85k OPÓR". */
export function parseLevels(text: string): { price: number; label: string }[] {
  const out: { price: number; label: string }[] = [];
  for (const line of text.split(/\n|;/)) {
    const m = /^\s*([\d\s  ]+(?:[.,]\d+)?)\s*(k|tys\.?|mln)?\b\s*(.*)$/iu.exec(line);
    if (!m) continue;
    let price = Number(m[1].replace(/[\s  ]/g, "").replace(",", "."));
    const unit = (m[2] ?? "").toLowerCase();
    if (unit.startsWith("k") || unit.startsWith("tys")) price *= 1000;
    if (unit === "mln") price *= 1e6;
    if (Number.isFinite(price) && price > 0) out.push({ price, label: m[3].trim() });
  }
  return out;
}

/** Round price-axis ticks (steps 1, 2, 2.5 or 5 x 10^k), about ``count`` of them inside [lo, hi]. */
export function niceTicks(lo: number, hi: number, count = 4): number[] {
  const raw = (hi - lo) / count;
  if (!(raw > 0)) return [lo];
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * mag >= raw) ?? 10) * mag;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step)
    out.push(Number(v.toPrecision(12)));
  return out;
}
