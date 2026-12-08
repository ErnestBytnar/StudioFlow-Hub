import type { CaptionChunk } from "../api/client";

type Word = CaptionChunk["words"][number];

const STARRED = /^\*(.+)\*$/u;
const DECORATED = /^(.+?)\[([^\]\s]{1,8})\]$/u;
const DECOR_CODES: Record<string, string> = {
  _: "underline",
  "=": "marker",
  o: "circle",
  O: "circle",
  "0": "circle",
};

/** ``word[_]`` underline, ``word[=]`` marker, ``word[o]`` circle, ``word[🔥]`` an emoji after it. */
export function splitDecor(token: string): { text: string; decor: string | null } {
  const m = DECORATED.exec(token);
  if (!m) return { text: token, decor: null };
  const code = m[2];
  if (DECOR_CODES[code]) return { text: m[1], decor: DECOR_CODES[code] };
  if (/[^ -~]/u.test(code)) return { text: m[1], decor: code }; // an emoji, not ASCII
  return { text: token, decor: null };
}

export function decorCode(decor: string | null | undefined): string {
  if (!decor) return "";
  const code = { underline: "_", marker: "=", circle: "o" }[decor];
  return `[${code ?? decor}]`;
}

/**
 * Replace a chunk's text. Words keep their timing when the word count is unchanged;
 * otherwise the chunk span is redistributed proportionally to word length.
 * ``*word*`` marks a key word (bigger, in the accent colour). Without any stars the key words
 * are chosen automatically.
 */
export function editChunkText(chunk: CaptionChunk, text: string): CaptionChunk {
  const split = text.split(/\s+/).filter(Boolean).map(splitDecor);
  const raw = split.map((x) => x.text);
  const decor = split.map((x) => x.decor);
  if (raw.length === 0) return { ...chunk, words: [] };
  const starred = raw.some((t) => STARRED.test(t));
  const tokens = raw.map((t) => t.replace(STARRED, "$1"));
  const emph = raw.map((t) => (starred ? STARRED.test(t) : null));
  if (tokens.length === chunk.words.length) {
    return {
      ...chunk,
      words: chunk.words.map((w, i) => ({ ...w, text: tokens[i], emph: emph[i], decor: decor[i] })),
    };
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
    return { text: t, start_ms: s, end_ms: Math.max(e, s + 1), emph: emph[i], decor: decor[i] };
  });
  return { ...chunk, words };
}

export function chunkText(chunk: CaptionChunk): string {
  return chunk.words.map((w) => `${w.emph ? `*${w.text}*` : w.text}${decorCode(w.decor)}`).join(" ");
}
