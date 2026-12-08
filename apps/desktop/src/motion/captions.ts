/** Reel captions drawn by the motion engine: the same code gives the preview and the render.
 *
 * Presets:
 * - classic: one style for all words, the spoken word highlighted (v1 look);
 * - kinetic: small lead-in words plus a big italic key phrase in the accent colour, cascading lines;
 * - editorial: serif, the key phrase in big italic;
 * - clean: small sans words that settle in, the key word in bold capitals.
 *
 * The key words come from the word's ``emph`` flag (set by the editor with *stars*) or, when the
 * chunk has none, from a deterministic guess (numbers, long content words, the end of a phrase).
 * A word may carry a decoration (``Word.decor``, ADR 0007 §8): a drawn underline, a highlighter
 * marker, a hand-drawn circle or an emoji that pops in after it.
 */

import { clamp, easeOutCubic, rand, spring } from "./ease";
import { measureCtx } from "./engine";
import type { Ctx2D } from "./types";

export const CAPTION_PRESETS = ["classic", "kinetic", "editorial", "clean"] as const;
export type CaptionPreset = (typeof CAPTION_PRESETS)[number];
export const EMPHASIS_MODES = ["auto", "manual", "off"] as const;

export interface CapWord {
  text: string;
  start_ms: number;
  end_ms: number;
  emph?: boolean | null;
  decor?: string | null;
}

export const DECORS = ["underline", "marker", "circle"] as const;

export interface CapChunk {
  id: string;
  start_ms: number;
  end_ms: number;
  words: CapWord[];
}

export interface CapStyle {
  font: string;
  size: number;
  color: string;
  highlight: string;
  outline: number;
  outline_color: string;
  shadow: number;
  position: number;
  uppercase: boolean;
  punctuation: boolean;
  animation: string;
  lines: number;
  preset?: string | null;
  emphasis?: string | null;
}

const OUT_W = 1080;
const OUT_H = 1920;
const SINGLE = new Set(["a", "i", "o", "u", "w", "z"]);
const TRAILING = /[.,;:…]+$/;

// -- key words -----------------------------------------------------------------------------

const STOP = new Set(
  (
    "a i o u w z we ze na do od po za to ta te ten tym tej tę tą że się sie jest są był była było były " +
    "nie ale jak co czy tak już juz tylko bo dla przez przy pod nad bez też tez mi mnie mu go jej ich ja ty " +
    "on ona ono my wy oni one jego was nas wam nam tu tam teraz no więc wiec by być byc może moze jeśli " +
    "jesli który która które których którzy gdzie kiedy czyli albo lub ani jeszcze bardzo sobie siebie " +
    "the an of and or is are was were be to in on at it this that you we they he she for with as so but " +
    "not do does did have has had"
  ).split(" "),
);

const bare = (t: string) => t.toLocaleLowerCase("pl").replace(/[^\p{L}\p{N}%$€]/gu, "");

/** Guess the key word(s) of a phrase: numbers first, then long content words, later ones preferred. */
export function autoEmphasis(words: readonly CapWord[]): boolean[] {
  const out = words.map(() => false);
  const scores = words.map((w) => {
    const c = bare(w.text);
    if (!c) return -1;
    if (/\d/.test(c)) return 9;
    if (STOP.has(c) || c.length <= 2) return -1;
    return Math.min(c.length, 11) / 2 + (/[!?]$/.test(w.text) ? 1.5 : 0);
  });
  let last = -1;
  scores.forEach((s, i) => {
    if (s > 0) last = i;
  });
  if (last >= 0) scores[last] += 1; // Polish puts the news at the end of a phrase
  let best = -1;
  scores.forEach((s, i) => {
    if (best < 0 || s > scores[best]) best = i;
  });
  if (best < 0 || scores[best] < (words.length <= 1 ? 3.5 : 3)) return out;
  out[best] = true;
  // Keep a two-word phrase together ("aplikację giełdową"), unless punctuation splits it.
  if (words.length >= 3) {
    for (const j of [best + 1, best - 1]) {
      if (j < 0 || j >= words.length || scores[j] < 3) continue;
      if (/[.,;:!?]$/.test(words[Math.min(j, best)].text)) continue;
      out[j] = true;
      break;
    }
  }
  return out;
}

/** Key-word flags of a chunk: the editor's choice when there is one, else the guess. */
export function emphasisOf(chunk: CapChunk, mode: string | null | undefined): boolean[] {
  if (mode === "off") return chunk.words.map(() => false);
  const chosen = chunk.words.some((w) => w.emph === true || w.emph === false);
  if (chosen || mode === "manual") return chunk.words.map((w) => w.emph === true);
  return autoEmphasis(chunk.words);
}

// -- looks -----------------------------------------------------------------------------------

interface Face {
  family: string;
  weight: number;
  italic: boolean;
  scale: number; // of style.size
  upper: boolean;
  accent: boolean; // highlight colour instead of the text colour
}

interface Look {
  lead: Face;
  emph: Face;
  /** Words of a phrase without a key word. */
  plain: Face;
  gap: number; // extra line gap, fraction of the line's size
  cascade: number; // sideways step between key-word lines, fraction of the frame width
  shadow: number; // shadow opacity
  enter: "rise" | "blur" | "scatter";
}

const LOOKS: Record<Exclude<CaptionPreset, "classic">, Look> = {
  kinetic: {
    lead: { family: "Montserrat", weight: 500, italic: false, scale: 0.7, upper: false, accent: false },
    emph: { family: "Montserrat", weight: 900, italic: true, scale: 1.4, upper: false, accent: true },
    plain: { family: "Montserrat", weight: 800, italic: true, scale: 1.0, upper: false, accent: false },
    gap: 0.02,
    cascade: 0.085,
    shadow: 0.6,
    enter: "rise",
  },
  editorial: {
    lead: { family: "Playfair Display", weight: 700, italic: false, scale: 0.8, upper: false, accent: false },
    emph: { family: "Playfair Display", weight: 900, italic: true, scale: 1.5, upper: false, accent: true },
    plain: {
      family: "Playfair Display",
      weight: 700,
      italic: true,
      scale: 1.05,
      upper: false,
      accent: false,
    },
    gap: -0.06,
    cascade: 0.05,
    shadow: 0.55,
    enter: "blur",
  },
  clean: {
    lead: { family: "Inter", weight: 600, italic: false, scale: 0.68, upper: false, accent: false },
    emph: { family: "Montserrat", weight: 900, italic: false, scale: 1.2, upper: true, accent: true },
    plain: { family: "Inter", weight: 700, italic: false, scale: 0.9, upper: false, accent: false },
    gap: 0.08,
    cascade: 0,
    shadow: 0.5,
    enter: "scatter",
  },
};

export const presetOf = (st: CapStyle): CaptionPreset =>
  (CAPTION_PRESETS as readonly string[]).includes(st.preset ?? "") ? (st.preset as CaptionPreset) : "classic";

const fontOf = (f: Face, size: number) =>
  `${f.italic ? "italic " : ""}${f.weight} ${size.toFixed(1)}px "${f.family}", sans-serif`;

function shown(text: string, st: CapStyle, upper: boolean): string {
  const t = st.punctuation ? text : text.replace(TRAILING, "");
  return upper ? t.toLocaleUpperCase("pl") : t;
}

// -- layout (presets other than classic) --------------------------------------------------------

export interface Placed {
  i: number; // word index in the chunk
  text: string;
  face: Face;
  size: number;
  x: number; // left edge, output pixels
  y: number; // baseline
  w: number;
  emph: boolean;
}

export interface CaptionLayout {
  words: Placed[];
  box: { x0: number; y0: number; x1: number; y1: number };
}

const MAX_W = OUT_W * 0.86;

export function layoutChunk(chunk: CapChunk, st: CapStyle, ctx: Ctx2D = measureCtx()): CaptionLayout {
  const look = LOOKS[presetOf(st) as Exclude<CaptionPreset, "classic">] ?? LOOKS.kinetic;
  const emph = emphasisOf(chunk, st.emphasis);
  const anyEmph = emph.some(Boolean);
  const faces = chunk.words.map((_, i) => (emph[i] ? look.emph : anyEmph ? look.lead : look.plain));

  // Rows: runs of lead words, each key word on its own line (cascade). A one-letter word never
  // ends a line, so it moves to the key word's line.
  const rows: number[][] = [];
  let run: number[] = [];
  const flush = () => {
    if (run.length) rows.push(run);
    run = [];
  };
  chunk.words.forEach((_, i) => {
    if (!emph[i]) {
      run.push(i);
      return;
    }
    const carry: number[] = [];
    while (run.length && SINGLE.has(bare(chunk.words[run[run.length - 1]].text)))
      carry.unshift(run.pop() as number);
    flush();
    rows.push([...carry, i]);
  });
  flush();

  const space = (f: Face, size: number) => {
    ctx.font = fontOf(f, size);
    return ctx.measureText(" ").width;
  };
  const sizes = faces.map((f) => f.scale * st.size);
  const texts = chunk.words.map((w, i) => shown(w.text, st, faces[i].upper));
  const width = (i: number) => {
    ctx.font = fontOf(faces[i], sizes[i]);
    return ctx.measureText(texts[i]).width;
  };

  // Wrap long rows; shrink a single word that is wider than the frame.
  const lines: number[][] = [];
  for (const row of rows) {
    let line: number[] = [];
    let w = 0;
    for (const i of row) {
      const add = width(i) + (line.length ? space(faces[i], sizes[i]) : 0);
      if (line.length && w + add > MAX_W) {
        const carry: number[] = [];
        while (line.length > 1 && SINGLE.has(bare(chunk.words[line[line.length - 1]].text)))
          carry.unshift(line.pop() as number);
        lines.push(line);
        line = [...carry, i];
        w = line.reduce((a, j, k) => a + width(j) + (k ? space(faces[j], sizes[j]) : 0), 0);
      } else {
        line.push(i);
        w += add;
      }
    }
    if (line.length) lines.push(line);
  }
  for (const line of lines) {
    if (line.length !== 1) continue;
    const w = width(line[0]);
    if (w > MAX_W) sizes[line[0]] *= MAX_W / w;
  }

  const bigLines = lines.map((l) => l.some((i) => emph[i]));
  const nBig = bigLines.filter(Boolean).length;
  const heights = lines.map((l) => Math.max(...l.map((i) => sizes[i])));
  const total = heights.reduce((a, h) => a + h * (1 + look.gap), 0);
  let top = st.position * OUT_H - total / 2;
  let bigIndex = 0;
  const placed: Placed[] = [];
  let x0 = Number.POSITIVE_INFINITY;
  let x1 = Number.NEGATIVE_INFINITY;
  lines.forEach((line, li) => {
    const h = heights[li];
    const widths = line.map(width);
    const spaces = line.map((i, k) => (k ? space(faces[i], sizes[i]) : 0));
    const lineW = widths.reduce((a, b) => a + b, 0) + spaces.reduce((a, b) => a + b, 0);
    let cx = OUT_W / 2;
    if (bigLines[li] && nBig > 1) cx += (bigIndex - (nBig - 1) / 2) * look.cascade * OUT_W;
    if (bigLines[li]) bigIndex++;
    cx = clamp(cx, lineW / 2 + OUT_W * 0.04, OUT_W - lineW / 2 - OUT_W * 0.04);
    let x = cx - lineW / 2;
    const baseline = top + h * 0.82;
    line.forEach((i, k) => {
      x += spaces[k];
      placed.push({
        i,
        text: texts[i],
        face: faces[i],
        size: sizes[i],
        x,
        y: baseline,
        w: widths[k],
        emph: emph[i],
      });
      x += widths[k];
    });
    x0 = Math.min(x0, cx - lineW / 2);
    x1 = Math.max(x1, cx + lineW / 2);
    top += h * (1 + look.gap);
  });
  const y0 = st.position * OUT_H - total / 2;
  return { words: placed, box: { x0, y0, x1, y1: y0 + total } };
}

// -- drawing ----------------------------------------------------------------------------------

export interface CaptionOpts {
  /** Canvas pixels per output pixel (preview canvases are smaller than the output). */
  scale?: number;
}

/** Index of the chunk on screen at ``ms`` (reel time), or -1. */
export function chunkAt(chunks: readonly CapChunk[], ms: number): number {
  return chunks.findIndex((c) => ms >= c.start_ms && ms < c.end_ms);
}

export function drawCaptions(
  ctx: Ctx2D,
  chunks: readonly CapChunk[],
  ms: number,
  st: CapStyle,
  opts: CaptionOpts = {},
): void {
  const ci = chunkAt(chunks, ms);
  if (ci < 0) return;
  const chunk = chunks[ci];
  if (!chunk.words.length) return;
  const k = opts.scale ?? 1;
  ctx.save();
  ctx.scale(k, k);
  if (presetOf(st) === "classic") drawClassic(ctx, chunk, ms, st, k);
  else {
    // Fade out only when nothing follows right away (a new phrase simply replaces the old one).
    const next = chunks[ci + 1];
    const tail = next && next.start_ms - chunk.end_ms < 60 ? 1 : clamp((chunk.end_ms - ms) / 160);
    drawKinetic(ctx, chunk, ms, st, k, tail);
  }
  ctx.restore();
}

const ENTER_MS = 320;

function drawKinetic(ctx: Ctx2D, chunk: CapChunk, ms: number, st: CapStyle, k: number, tail: number): void {
  const look = LOOKS[presetOf(st) as Exclude<CaptionPreset, "classic">] ?? LOOKS.kinetic;
  const L = layoutChunk(chunk, st);
  ctx.textBaseline = "alphabetic";
  for (const p of L.words) {
    const w = chunk.words[p.i];
    // The first word is there when the phrase starts; the others appear as they are spoken.
    const appear = p.i === 0 ? chunk.start_ms : w.start_ms - 40;
    const t = ms - appear;
    if (t < 0) continue;
    const u = clamp(t / ENTER_MS);
    let alpha = 1;
    let dx = 0;
    let dy = 0;
    let scale = 1;
    let blur = 0;
    if (look.enter === "rise") {
      dy = (1 - spring(u, 0.72, 9)) * p.size * 0.45;
      alpha = clamp(u * 3);
      if (p.emph) scale = 0.8 + 0.2 * spring(u, 0.45, 10);
    } else if (look.enter === "blur") {
      // Soft slide-in; a short blur only on key words (a canvas blur filter is costly per word).
      alpha = easeOutCubic(clamp(u * 1.4));
      if (p.emph) blur = (1 - easeOutCubic(clamp(u * 1.6))) * 8;
      dx = -(1 - easeOutCubic(u)) * 26;
    } else {
      const r1 = rand(p.i * 7919 + chunk.start_ms) - 0.5;
      const r2 = rand(p.i * 104729 + chunk.start_ms) - 0.5;
      const settle = 1 - spring(u, 0.62, 8);
      dy = settle * r1 * p.size * 0.9;
      dx = settle * r2 * p.size * 0.35;
      alpha = clamp(u * 2.5);
      if (p.emph) scale = 0.88 + 0.12 * spring(u, 0.5, 10);
    }
    alpha *= tail;
    if (alpha <= 0.003) continue;
    ctx.save();
    ctx.globalAlpha = alpha;
    if (blur > 0.3) ctx.filter = `blur(${(blur * k).toFixed(2)}px)`;
    const cx = p.x + p.w / 2 + dx;
    ctx.translate(cx, p.y + dy);
    if (scale !== 1) ctx.scale(scale, scale);
    ctx.font = fontOf(p.face, p.size);
    ctx.shadowColor = `rgba(0,0,0,${look.shadow})`;
    ctx.shadowBlur = p.size * 0.28 * k;
    ctx.shadowOffsetX = 0;
    ctx.shadowOffsetY = p.size * 0.05 * k;
    const decor = w.decor ?? "";
    if (decor === "marker") drawDecor(ctx, decor, -p.w / 2, 0, p.w, p.size, t, st.highlight, k);
    ctx.fillStyle = p.face.accent ? st.highlight : st.color;
    ctx.fillText(p.text, -p.w / 2, 0);
    if (decor && decor !== "marker") drawDecor(ctx, decor, -p.w / 2, 0, p.w, p.size, t, st.highlight, k);
    ctx.restore();
  }
}

/** A word's decoration, drawn in over ~0.4 s after the word appears (``t`` ms). ``x``/``y`` =
 * left end of the word's baseline, ``w`` its width. Deterministic: preview = render. */
export function drawDecor(
  ctx: Ctx2D,
  decor: string,
  x: number,
  y: number,
  w: number,
  size: number,
  t: number,
  color: string,
  k: number,
): void {
  const u = easeOutCubic(clamp((t - 120) / 380));
  if (u <= 0) return;
  ctx.save();
  ctx.shadowColor = "rgba(0,0,0,0.45)";
  ctx.shadowBlur = size * 0.12 * k;
  ctx.shadowOffsetY = 0;
  if (decor === "marker") {
    ctx.shadowColor = "transparent";
    ctx.fillStyle = color;
    ctx.globalAlpha *= 0.42;
    const pad = size * 0.12;
    ctx.beginPath();
    ctx.moveTo(x - pad, y - size * 0.68);
    ctx.lineTo(x - pad + (w + pad * 2) * u, y - size * 0.74);
    ctx.lineTo(x - pad + (w + pad * 2) * u, y + size * 0.12);
    ctx.lineTo(x - pad, y + size * 0.16);
    ctx.closePath();
    ctx.fill();
  } else if (decor === "underline") {
    ctx.strokeStyle = color;
    ctx.lineWidth = size * 0.085;
    ctx.lineCap = "round";
    ctx.beginPath();
    const n = 24;
    for (let i = 0; i <= n * u; i++) {
      const v = i / n;
      const px = x - size * 0.05 + (w + size * 0.1) * v;
      const py = y + size * 0.16 + Math.sin(v * Math.PI * 2.2) * size * 0.035 + v * size * 0.03;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  } else if (decor === "circle") {
    ctx.strokeStyle = color;
    ctx.lineWidth = size * 0.07;
    ctx.lineCap = "round";
    const cx = x + w / 2;
    const cy = y - size * 0.3;
    const rx = w / 2 + size * 0.32;
    const ry = size * 0.66;
    const a0 = -2.5;
    const sweep = Math.PI * 2 * 1.1 * u;
    ctx.beginPath();
    const n = 48;
    for (let i = 0; i <= n; i++) {
      const a = a0 + (sweep * i) / n;
      const wob = 1 + 0.05 * Math.sin(a * 3 + 1) + 0.04 * (i / n); // a hand never closes exactly
      const px = cx + Math.cos(a) * rx * wob;
      const py = cy + Math.sin(a) * ry * wob;
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
  } else {
    // An emoji after the word: pops in with a spring and a small tilt.
    const s = spring(clamp((t - 120) / 420), 0.45, 11);
    ctx.shadowColor = "transparent";
    ctx.translate(x + w + size * 0.42, y - size * 0.62);
    ctx.rotate(0.18 * (1 - s) + 0.12);
    ctx.scale(s, s);
    ctx.font = `${Math.round(size * 0.78)}px "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#FFFFFF";
    ctx.fillText(decor, 0, 0);
  }
  ctx.restore();
}

// Classic (v1): every word of the chunk at once, the spoken word highlighted.

function splitLines(words: string[], lines: number): number[][] {
  const n = words.length;
  if (lines < 2 || n < 2) return [words.map((_, i) => i)];
  let best = -1;
  let bestCost = Number.POSITIVE_INFINITY;
  for (let i = 1; i < n; i++) {
    if (SINGLE.has(words[i - 1].toLowerCase())) continue;
    const a = words.slice(0, i).join(" ").length;
    const b = words.slice(i).join(" ").length;
    if (Math.abs(a - b) < bestCost) {
      bestCost = Math.abs(a - b);
      best = i;
    }
  }
  if (best < 0) return [words.map((_, i) => i)];
  return [Array.from({ length: best }, (_, i) => i), Array.from({ length: n - best }, (_, i) => best + i)];
}

function popScale(elapsed: number): number {
  if (elapsed < 80) return 0.7 + 0.38 * (elapsed / 80);
  if (elapsed < 150) return 1.08 - 0.08 * ((elapsed - 80) / 70);
  return 1;
}

function activeWord(chunk: CapChunk, ms: number): number {
  let idx = 0;
  chunk.words.forEach((w, i) => {
    if (ms >= w.start_ms) idx = i;
  });
  return idx;
}

function drawClassic(ctx: Ctx2D, chunk: CapChunk, ms: number, st: CapStyle, k: number): void {
  const words = chunk.words.map((w) => shown(w.text, st, st.uppercase));
  const anim = st.animation;
  const perWord = anim === "highlight" || anim === "pop_highlight" || anim === "reveal";
  const active = perWord ? activeWord(chunk, ms) : -1;
  const emph = perWord ? chunk.words.map(() => false) : emphasisOf(chunk, st.emphasis);
  const pop = anim === "pop" || anim === "pop_highlight" ? popScale(ms - chunk.start_ms) : 1;
  const font = (s: number) => `bold ${s}px "${st.font}", "Arial Black", sans-serif`;
  const lines = splitLines(words, st.lines);
  const lineH = st.size * 1.15;
  const cy0 = OUT_H * st.position - ((lines.length - 1) * lineH) / 2;
  ctx.lineJoin = "round";
  ctx.textBaseline = "middle";
  if (st.shadow > 0) {
    ctx.shadowColor = "rgba(0,0,0,0.75)";
    ctx.shadowBlur = st.shadow * 1.5 * k;
    ctx.shadowOffsetY = st.shadow * k;
  }
  lines.forEach((idxs, li) => {
    const scales = idxs.map((i) => (i === active && anim !== "reveal" ? 1.12 : 1) * pop);
    ctx.font = font(st.size);
    const space = ctx.measureText(" ").width;
    const widths = idxs.map((i, j) => {
      ctx.font = font(st.size * scales[j]);
      return ctx.measureText(words[i]).width;
    });
    const total = widths.reduce((a, b) => a + b, 0) + space * (idxs.length - 1);
    let x = OUT_W / 2 - total / 2;
    const y = cy0 + li * lineH;
    idxs.forEach((i, j) => {
      const hidden = anim === "reveal" && i > active;
      ctx.font = font(st.size * scales[j]);
      if (!hidden) {
        if (st.outline > 0) {
          ctx.lineWidth = st.outline * 2;
          ctx.strokeStyle = st.outline_color;
          ctx.strokeText(words[i], x, y);
        }
        const decor = chunk.words[i].decor ?? "";
        const base = y + st.size * 0.34; // textBaseline is "middle" here
        const t = ms - chunk.words[i].start_ms;
        if (decor === "marker") drawDecor(ctx, decor, x, base, widths[j], st.size, t, st.highlight, k);
        ctx.fillStyle = (i === active && anim !== "reveal") || emph[i] ? st.highlight : st.color;
        ctx.fillText(words[i], x, y);
        if (decor && decor !== "marker") {
          drawDecor(ctx, decor, x, base, widths[j], st.size, t, st.highlight, k);
          ctx.textBaseline = "middle";
        }
      }
      x += widths[j] + space;
    });
  });
}

// -- render support ------------------------------------------------------------------------------

/** Output-pixel rectangle that holds every caption frame (the render transfers only this part). */
export function captionBounds(
  chunks: readonly CapChunk[],
  st: CapStyle,
): { x: number; y: number; w: number; h: number } | null {
  if (!chunks.some((c) => c.words.length)) return null;
  const decorated = chunks.some((c) => c.words.some((w) => w.decor));
  let y0: number;
  let y1: number;
  let x0 = 0;
  let x1 = OUT_W;
  if (presetOf(st) === "classic") {
    const half =
      (Math.max(1, st.lines) * st.size * 1.15 * 1.15) / 2 +
      st.outline * 2 +
      st.shadow * 2 +
      24 +
      (decorated ? st.size * 0.9 : 0);
    y0 = st.position * OUT_H - half;
    y1 = st.position * OUT_H + half;
  } else {
    y0 = Number.POSITIVE_INFINITY;
    y1 = Number.NEGATIVE_INFINITY;
    x0 = Number.POSITIVE_INFINITY;
    x1 = Number.NEGATIVE_INFINITY;
    for (const c of chunks) {
      if (!c.words.length) continue;
      const L = layoutChunk(c, st);
      const m = Math.max(...L.words.map((p) => p.size)) * (decorated ? 1.6 : 1); // motion, shadow, decor
      x0 = Math.min(x0, L.box.x0 - m * 0.6);
      x1 = Math.max(x1, L.box.x1 + m * 0.6);
      y0 = Math.min(y0, L.box.y0 - m * 0.7);
      y1 = Math.max(y1, L.box.y1 + m * 0.7);
    }
  }
  const X0 = Math.max(0, Math.floor(x0));
  const Y0 = Math.max(0, Math.floor(y0));
  const X1 = Math.min(OUT_W, Math.ceil(x1));
  const Y1 = Math.min(OUT_H, Math.ceil(y1));
  if (X1 - X0 < 2 || Y1 - Y0 < 2) return null;
  return { x: X0, y: Y0, w: X1 - X0, h: Y1 - Y0 };
}

/** Font faces a caption style uses, to load before the first frame. */
export function captionFontSpecs(st: CapStyle): string[] {
  if (presetOf(st) === "classic") return [`bold 40px "${st.font}"`];
  const look = LOOKS[presetOf(st) as Exclude<CaptionPreset, "classic">];
  return [look.lead, look.emph, look.plain].map((f) => fontOf(f, 40));
}
