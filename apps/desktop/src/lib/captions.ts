import type { CaptionChunk, CaptionStyle } from "../api/client";

type Word = CaptionChunk["words"][number];

/**
 * Replace a chunk's text. Words keep their timing when the word count is unchanged;
 * otherwise the chunk span is redistributed proportionally to word length.
 */
export function editChunkText(chunk: CaptionChunk, text: string): CaptionChunk {
  const tokens = text.split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return { ...chunk, words: [] };
  if (tokens.length === chunk.words.length) {
    return { ...chunk, words: chunk.words.map((w, i) => ({ ...w, text: tokens[i] })) };
  }
  const start = chunk.words[0]?.start_ms ?? chunk.start_ms;
  const end = chunk.words[chunk.words.length - 1]?.end_ms ?? chunk.end_ms;
  const span = Math.max(tokens.length, end - start);
  const weights = tokens.map((t) => t.length + 1);
  const total = weights.reduce((a, b) => a + b, 0);
  let acc = 0;
  const words: Word[] = tokens.map((t, i) => {
    const s = start + Math.round((acc / total) * span);
    acc += weights[i];
    const e = start + Math.round((acc / total) * span);
    return { text: t, start_ms: s, end_ms: Math.max(e, s + 1) };
  });
  return { ...chunk, words };
}

export function chunkText(chunk: CaptionChunk): string {
  return chunk.words.map((w) => w.text).join(" ");
}

const TRAILING = /[.,;:…]+$/;

export function displayWord(text: string, style: CaptionStyle): string {
  let t = style.punctuation ? text : text.replace(TRAILING, "");
  if (style.uppercase) t = t.toLocaleUpperCase("pl");
  return t;
}

export function activeChunk(chunks: CaptionChunk[], ms: number): CaptionChunk | undefined {
  return chunks.find((c) => ms >= c.start_ms && ms < c.end_ms);
}

export function activeWordIndex(chunk: CaptionChunk, ms: number): number {
  let idx = 0;
  chunk.words.forEach((w, i) => {
    if (ms >= w.start_ms) idx = i;
  });
  return idx;
}
