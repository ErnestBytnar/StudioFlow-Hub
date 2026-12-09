/** Illustrative technical-analysis scenes: made-up candles shaped so that a textbook event happens
 * (MACD crossing its signal from below, RSI leaving the oversold zone, a golden cross, a breakout,
 * a double bottom...). Not market data: the graphic says so. Deterministic for a scene and a
 * variant, so the preview and the render draw the same candles. Bearish scenes are the bullish
 * shapes mirrored. */

import { type Candle, ema, macd, rsi } from "./ta";

export const SCENES = [
  "macd_bull_cross",
  "macd_bear_cross",
  "rsi_oversold",
  "rsi_overbought",
  "rsi_bull_div",
  "rsi_bear_div",
  "golden_cross",
  "death_cross",
  "breakout",
  "breakdown",
  "support_bounce",
  "resistance_reject",
  "double_bottom",
  "double_top",
  "inv_head_shoulders",
  "head_shoulders",
] as const;
export type SceneId = (typeof SCENES)[number];

export type Panel = "macd" | "rsi" | "none";

interface Spec {
  shape: string; // the bullish path
  bear: boolean;
  panel: Panel;
  name: string; // header
  tag: string; // pill at the event
  level?: string; // label of the level line
}

export const SCENE_SPECS: Record<SceneId, Spec> = {
  macd_bull_cross: {
    shape: "macd",
    bear: false,
    panel: "macd",
    name: "MACD przecina od dołu",
    tag: "PRZECIĘCIE ↑",
  },
  macd_bear_cross: {
    shape: "macd",
    bear: true,
    panel: "macd",
    name: "MACD przecina od góry",
    tag: "PRZECIĘCIE ↓",
  },
  rsi_oversold: {
    shape: "rsi",
    bear: false,
    panel: "rsi",
    name: "RSI: wyprzedanie",
    tag: "WYJŚCIE Z WYPRZEDANIA",
  },
  rsi_overbought: {
    shape: "rsi",
    bear: true,
    panel: "rsi",
    name: "RSI: wykupienie",
    tag: "WYJŚCIE Z WYKUPIENIA",
  },
  rsi_bull_div: {
    shape: "div",
    bear: false,
    panel: "rsi",
    name: "Bycza dywergencja RSI",
    tag: "DYWERGENCJA",
  },
  rsi_bear_div: {
    shape: "div",
    bear: true,
    panel: "rsi",
    name: "Niedźwiedzia dywergencja RSI",
    tag: "DYWERGENCJA",
  },
  golden_cross: { shape: "cross", bear: false, panel: "none", name: "Golden cross", tag: "GOLDEN CROSS" },
  death_cross: { shape: "cross", bear: true, panel: "none", name: "Death cross", tag: "DEATH CROSS" },
  breakout: {
    shape: "breakout",
    bear: false,
    panel: "none",
    name: "Wybicie oporu",
    tag: "WYBICIE",
    level: "OPÓR",
  },
  breakdown: {
    shape: "breakout",
    bear: true,
    panel: "none",
    name: "Przebicie wsparcia",
    tag: "PRZEBICIE",
    level: "WSPARCIE",
  },
  support_bounce: {
    shape: "bounce",
    bear: false,
    panel: "none",
    name: "Odbicie od wsparcia",
    tag: "ODBICIE",
    level: "WSPARCIE",
  },
  resistance_reject: {
    shape: "bounce",
    bear: true,
    panel: "none",
    name: "Odrzucenie od oporu",
    tag: "ODRZUCENIE",
    level: "OPÓR",
  },
  double_bottom: {
    shape: "double",
    bear: false,
    panel: "none",
    name: "Podwójne dno",
    tag: "WYBICIE",
    level: "LINIA SZYI",
  },
  double_top: {
    shape: "double",
    bear: true,
    panel: "none",
    name: "Podwójny szczyt",
    tag: "PRZEBICIE",
    level: "LINIA SZYI",
  },
  inv_head_shoulders: {
    shape: "hs",
    bear: false,
    panel: "none",
    name: "Odwrócona głowa z ramionami",
    tag: "WYBICIE",
    level: "LINIA SZYI",
  },
  head_shoulders: {
    shape: "hs",
    bear: true,
    panel: "none",
    name: "Głowa z ramionami",
    tag: "PRZEBICIE",
    level: "LINIA SZYI",
  },
};

/** Bullish paths: [candle index, price] key points, joined smoothly; prices around 100. */
const SHAPES: Record<string, { len: number; keys: [number, number][]; level?: number; visible: number }> = {
  // a long slide that slows into a base: MACD turns and crosses its signal below zero
  macd: {
    len: 170,
    visible: 64,
    keys: [
      [0, 122],
      [60, 113],
      [104, 86],
      [126, 84.5],
      [170, 99],
    ],
  },
  // a calm stretch, a sharp sell-off (RSI under 30), the rebound
  rsi: {
    len: 150,
    visible: 60,
    keys: [
      [0, 108],
      [92, 104],
      [110, 82],
      [150, 95],
    ],
  },
  // a sharp drop (low 1), a bounce, a slow grind to a slightly lower low 2, the rally
  div: {
    len: 160,
    visible: 82,
    keys: [
      [0, 106],
      [70, 104],
      [84, 88],
      [98, 97],
      [128, 87],
      [160, 102],
    ],
  },
  // a long fall and a long rise: EMA 50 crosses EMA 200 from below
  cross: {
    len: 340,
    visible: 110,
    keys: [
      [0, 128],
      [170, 86],
      [200, 87],
      [340, 126],
    ],
  },
  // a range under resistance, then a break above it
  breakout: {
    len: 150,
    visible: 66,
    level: 100,
    keys: [
      [0, 90],
      [40, 99],
    ],
  },
  // a fall to support, a bounce, the second test, a stronger bounce
  bounce: {
    len: 150,
    visible: 92,
    level: 95,
    keys: [
      [0, 114],
      [50, 95.4],
      [68, 103],
      [100, 95.6],
      [150, 108],
    ],
  },
  // W: two bottoms, a break above the neckline
  double: {
    len: 150,
    visible: 112,
    level: 101,
    keys: [
      [0, 114],
      [45, 92],
      [70, 101],
      [95, 92.4],
      [150, 110],
    ],
  },
  // inverse head and shoulders, a break above the neckline
  hs: {
    len: 175,
    visible: 156,
    level: 102,
    keys: [
      [0, 112],
      [30, 95],
      [46, 102],
      [72, 88],
      [97, 102],
      [120, 95.5],
      [175, 111],
    ],
  },
};

/** mulberry32: a small seeded generator. */
function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function path(shape: string, rand: () => number): number[] {
  const s = SHAPES[shape];
  if (shape === "breakout") {
    // up to the level, a range that keeps touching it, then the break
    return Array.from({ length: s.len }, (_, i) => {
      if (i < 40) return 90 + (i / 40) * 8.6;
      if (i < 112)
        return 96.2 + 3.2 * Math.abs(Math.sin(((i - 40) / 72) * Math.PI * 3.5)) + (rand() - 0.5) * 0.6;
      return 99.5 + ((i - 112) / (s.len - 112)) * 13;
    });
  }
  // Key points move a little with the variant, never across each other.
  const keys = s.keys.map(([i, p], k) =>
    k === 0 || k === s.keys.length - 1 ? [i, p] : [i, p + (rand() - 0.5) * 0.8],
  );
  const out: number[] = [];
  for (let i = 0; i < s.len; i++) {
    let k = 0;
    while (k < keys.length - 2 && i > keys[k + 1][0]) k++;
    const [i0, p0] = keys[k];
    const [i1, p1] = keys[k + 1];
    const u = Math.min(1, Math.max(0, (i - i0) / Math.max(1, i1 - i0)));
    const e = u * u * (3 - 2 * u); // smooth turns
    out.push(p0 + (p1 - p0) * (shape === "cross" || shape === "macd" ? u : e)); // straight: a steady trend
  }
  return out;
}

export interface Scene {
  id: SceneId;
  candles: Candle[];
  /** First and last index of the visible window (inclusive) in ``candles``. */
  first: number;
  event: number; // index in candles
  panel: Panel;
  bull: boolean;
  name: string;
  tag: string;
  level: { price: number; label: string } | null;
  emas: { n: number; values: (number | null)[] }[];
  /** Divergence: the two lows (highs, bearish) in candles. */
  pivots: [number, number] | null;
}

const crossUp = (a: (number | null)[], b: (number | null)[], i: number) => {
  const [a0, b0, a1, b1] = [a[i - 1], b[i - 1], a[i], b[i]];
  return a0 !== null && b0 !== null && a1 !== null && b1 !== null && a0 < b0 && a1 >= b1;
};

/** The scene's candles and the index where its event happens. */
export function buildScene(id: SceneId, variant = 1): Scene {
  const spec = SCENE_SPECS[id] ?? SCENE_SPECS.macd_bull_cross;
  const s = SHAPES[spec.shape];
  const rand = rng(Math.round(variant) * 7919 + spec.shape.length * 131);
  const base = path(spec.shape, rand);
  const noise = spec.shape === "rsi" || spec.shape === "div" ? 0.22 : 0.35;
  const price = (p: number) => (spec.bear ? 200 - p : p);
  // Candles: open at the previous close, close at the path plus a little noise, wicks around.
  const candles: Candle[] = [];
  let prev = price(base[0]);
  for (let i = 0; i < base.length; i++) {
    const c = price(base[i] + (rand() - 0.5) * 2 * noise);
    const o = i === 0 ? c : prev;
    const h = Math.max(o, c) + rand() * 0.45;
    const l = Math.min(o, c) - rand() * 0.45;
    candles.push([i * 3_600_000, o, h, l, c, 40 + rand() * 60]);
    prev = c;
  }
  const closes = candles.map((c) => c[4]);
  // The event, read from the indicators (a bearish scene is the bullish one upside down).
  const sign = spec.bear ? -1 : 1;
  const up = closes.map((c) => sign * c);
  let event = -1;
  let pivots: [number, number] | null = null;
  const emas: Scene["emas"] = [];
  const levelPrice = s.level !== undefined ? price(s.level) : null;
  const after = (from: number, ok: (i: number) => boolean) => {
    for (let i = Math.max(1, from); i < closes.length; i++) if (ok(i)) return i;
    return -1;
  };
  if (spec.shape === "macd") {
    const m = macd(up);
    event = after(100, (i) => crossUp(m.macd, m.signal, i) && (m.macd[i] ?? 0) < 0); // below zero
  } else if (spec.shape === "rsi") {
    const r = rsi(up);
    event = after(105, (i) => (r[i - 1] ?? 50) < 30 && (r[i] ?? 0) >= 30);
  } else if (spec.shape === "div") {
    const low = (a: number, b: number) => {
      let k = a;
      for (let i = a; i <= b; i++) if (up[i] < up[k]) k = i;
      return k;
    };
    pivots = [low(76, 92), low(118, 138)];
    event = pivots[1];
  } else if (spec.shape === "cross") {
    const e50 = ema(up, 50);
    const e200 = ema(up, 200);
    event = after(205, (i) => crossUp(e50, e200, i));
    emas.push({ n: 50, values: ema(closes, 50) }, { n: 200, values: ema(closes, 200) });
  } else if (spec.shape === "bounce") {
    let k = 92;
    for (let i = 92; i <= 108; i++) if (up[i] < up[k]) k = i;
    event = k;
  } else if (levelPrice !== null) {
    const from = { breakout: 110, double: 96, hs: 121 }[spec.shape] ?? 0;
    event = after(from, (i) => up[i] > sign * levelPrice + 0.5);
  }
  if (event < 0) event = Math.round(s.len * 0.75);
  // The event at about 70 % of the window, so the move after it is visible too.
  const end = Math.min(candles.length - 1, event + Math.round(s.visible * 0.3));
  const first = Math.max(0, end - s.visible + 1);
  return {
    id,
    candles,
    first,
    event,
    panel: spec.panel,
    bull: !spec.bear,
    name: spec.name,
    tag: spec.tag,
    level: levelPrice !== null && spec.level ? { price: levelPrice, label: spec.level } : null,
    emas,
    pivots,
  };
}
