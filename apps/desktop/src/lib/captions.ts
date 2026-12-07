import type { CaptionChunk } from "../api/client";

type Word = CaptionChunk["words"][number];

const STARRED = /^\*(.+)\*$/u;

/**
 * Replace a chunk's text. Words keep their timing when the word count is unchanged;
 * otherwise the chunk span is redistributed proportionally to word length.
 * ``*word*`` marks a key word (bigger, in the accent colour). Without any stars the key words
 * are chosen automatically.
 */
export function editChunkText(chunk: CaptionChunk, text: string): CaptionChunk {
  const raw = text.split(/\s+/).filter(Boolean);
  if (raw.length === 0) return { ...chunk, words: [] };
  const starred = raw.some((t) => STARRED.test(t));
  const tokens = raw.map((t) => t.replace(STARRED, "$1"));
  const emph = raw.map((t) => (starred ? STARRED.test(t) : null));
  if (tokens.length === chunk.words.length) {
    return { ...chunk, words: chunk.words.map((w, i) => ({ ...w, text: tokens[i], emph: emph[i] })) };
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
    return { text: t, start_ms: s, end_ms: Math.max(e, s + 1), emph: emph[i] };
  });
  return { ...chunk, words };
}

export function chunkText(chunk: CaptionChunk): string {
  return chunk.words.map((w) => (w.emph ? `*${w.text}*` : w.text)).join(" ");
}
