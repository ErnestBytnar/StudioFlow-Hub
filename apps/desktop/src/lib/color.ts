/**
 * Sony S-Log3 / S-Gamut3.Cine -> Rec.709 for the editor preview.
 *
 * Mirrors plugins/reel/color.py, which writes the same conversion as the .cube LUT used by the
 * express render and Resolve; color.test.ts checks the shared test vectors.
 */

const MATRIX = [
  [1.6269474, -0.5401385, -0.0868089],
  [-0.1785155, 1.4179409, -0.2394254],
  [-0.0444361, -0.1959199, 1.240356],
] as const;
const GAIN = 1.4;
const WHITE = 8.0;

export function slog3ToLinear(x: number): number {
  const cv = x * 876 + 64;
  if (cv >= 171.2102946929) return 10 ** ((cv - 420) / 261.5) * 0.19 - 0.01;
  return ((cv - 95) * 0.01125) / (171.2102946929 - 95);
}

function tone(lin: number, exposure: number): number {
  const x = Math.max(0, lin * GAIN * 2 ** exposure);
  return (x * (1 + x / (WHITE * WHITE))) / (1 + x);
}

function oetf(v: number): number {
  const c = Math.min(Math.max(v, 0), 1);
  return c < 0.018 ? 4.5 * c : 1.099 * c ** 0.45 - 0.099;
}

/** One S-Log3 RGB triplet (0..1) -> Rec.709 RGB (0..1). */
export function convertSlog3(rgb: [number, number, number], exposure = 0): [number, number, number] {
  const lin = rgb.map(slog3ToLinear);
  return MATRIX.map((row) => oetf(tone(row[0] * lin[0] + row[1] * lin[1] + row[2] * lin[2], exposure))) as [
    number,
    number,
    number,
  ];
}

// Fast path for canvas pixels: 8-bit decode table + tone/OETF table over a square-root domain
// (fine steps near black, where the eye sees banding first).
const DECODE = Float32Array.from({ length: 256 }, (_, i) => slog3ToLinear(i / 255));
const MAX_LIN = 40;
const STEPS = 4096;
let toneTable: { exposure: number; table: Uint8ClampedArray } | null = null;

function encodeTable(exposure: number): Uint8ClampedArray {
  if (toneTable?.exposure === exposure) return toneTable.table;
  const table = new Uint8ClampedArray(STEPS);
  for (let i = 0; i < STEPS; i++) {
    const lin = (i / (STEPS - 1)) ** 2 * MAX_LIN;
    table[i] = Math.round(oetf(tone(lin, exposure)) * 255);
  }
  toneTable = { exposure, table };
  return table;
}

/** Grade RGBA pixels in place (canvas ImageData), S-Log3 -> Rec.709. */
export function gradeSlog3(data: Uint8ClampedArray, exposure = 0): void {
  const out = encodeTable(exposure);
  const [m0, m1, m2] = MATRIX;
  const k = (STEPS - 1) / Math.sqrt(MAX_LIN);
  const index = (v: number) => (v <= 0 ? 0 : v >= MAX_LIN ? STEPS - 1 : (Math.sqrt(v) * k + 0.5) | 0);
  for (let p = 0; p < data.length; p += 4) {
    const r = DECODE[data[p]];
    const g = DECODE[data[p + 1]];
    const b = DECODE[data[p + 2]];
    data[p] = out[index(m0[0] * r + m0[1] * g + m0[2] * b)];
    data[p + 1] = out[index(m1[0] * r + m1[1] * g + m1[2] * b)];
    data[p + 2] = out[index(m2[0] * r + m2[1] * g + m2[2] * b)];
  }
}
