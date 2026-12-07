/** Text helpers for templates: animated numbers and *highlighted* words. */

export interface NumberParts {
  prefix: string; // e.g. "+$" or "-"
  value: number;
  decimals: number;
  suffix: string; // e.g. "k", "%", " mln", "x"
  sep: "," | "."; // decimal separator used in the input
  grouped: boolean; // "82 000" style
}

const NUM = /^([^\d]*?)(\d{1,3}(?:[   ]\d{3})+|\d+)(?:([.,])(\d+))?(.*)$/u;

/** "82k" / "+3,4%" / "$82 000" / "3x" -> parts for a count-up; null when not a number. */
export function parseNumber(text: string): NumberParts | null {
  const m = NUM.exec(text.trim());
  if (!m) return null;
  const [, prefix, int, sep, frac, suffix] = m;
  if (suffix.length > 8 || /\d/.test(suffix)) return null;
  const digits = int.replace(/[   ]/g, "");
  const value = Number(`${digits}${frac ? `.${frac}` : ""}`);
  if (!Number.isFinite(value)) return null;
  return {
    prefix,
    value,
    decimals: frac ? frac.length : 0,
    suffix,
    sep: (sep as "," | ".") || ",",
    grouped: int !== digits,
  };
}

/** Format ``value`` like the parsed original (same decimals, separators and affixes). */
export function formatLike(parts: NumberParts, value: number): string {
  const fixed = Math.abs(value).toFixed(parts.decimals);
  let [int, frac] = fixed.split(".");
  if (parts.grouped) int = int.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  const sign = value < 0 && !parts.prefix.includes("-") ? "-" : "";
  return `${parts.prefix}${sign}${int}${frac ? parts.sep + frac : ""}${parts.suffix}`;
}

/** Count-up text: ``u`` 0..1 of the way from ``from`` to the final value. */
export function countText(text: string, u: number, from = 0): string {
  const parts = parseNumber(text);
  if (!parts || u >= 1) return text;
  return formatLike(parts, from + (parts.value - from) * u);
}

/** Sign of a change like "+3,4%" / "-2%" / "▼ 5" (0 when unknown). */
export function changeSign(text: string): -1 | 0 | 1 {
  const s = text.trim();
  if (/^[-−▼↓]/u.test(s)) return -1;
  if (/^[+▲↑]/u.test(s)) return 1;
  return parseNumber(s) ? 1 : 0;
}

export interface Run {
  text: string;
  hi: boolean;
}

/** "Nikt wam *tego* nie powie" -> runs with highlighted words. */
export function richRuns(text: string): Run[] {
  const out: Run[] = [];
  const re = /\*([^*]+)\*/g;
  let last = 0;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index), hi: false });
    out.push({ text: m[1], hi: true });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), hi: false });
  return out;
}

export interface Word {
  text: string;
  hi: boolean;
}

/** Words with their highlight flag (for word-by-word animation). */
export function richWords(text: string): Word[] {
  const words: Word[] = [];
  for (const r of richRuns(text)) {
    for (const w of r.text.split(/\s+/)) if (w) words.push({ text: w, hi: r.hi });
  }
  return words;
}

/** Strip the *highlight* markers. */
export const plain = (text: string) => text.replace(/\*/g, "");
