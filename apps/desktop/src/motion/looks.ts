/** One-click looks of the brother's clients: caption style + graphics brand kit together.
 * Taken from their published reels (they are the brother's clients). Saved per client with
 * "Zapisz jako format klienta". Position is left alone: it depends on the reel's layout. */

import type { CapStyle } from "./captions";
import type { Brand } from "./types";

export interface ClientLook {
  id: string;
  style: Partial<CapStyle> & { max_words?: number; max_chars?: number };
  brand: Partial<Brand>;
}

export const CLIENT_LOOKS: readonly ClientLook[] = [
  {
    // Kinetic type: thin lead-in, big orange italic key phrase, cascading lines.
    id: "marek",
    style: {
      preset: "kinetic",
      color: "#FFFFFF",
      highlight: "#FF8A1E",
      size: 78,
      emphasis: "auto",
      punctuation: false,
      max_words: 4,
      max_chars: 22,
      lines: 2,
    },
    brand: {
      accent: "#FF8A1E",
      text: "#FFFFFF",
      card: "minimal",
      font_display: "Montserrat",
      font_body: "Inter",
    },
  },
  {
    // Serif titles in red (tier lists, book titles).
    id: "marek_serif",
    style: {
      preset: "editorial",
      color: "#FFFFFF",
      highlight: "#F0302E",
      size: 74,
      emphasis: "auto",
      punctuation: false,
      max_words: 4,
      max_chars: 22,
      lines: 2,
    },
    brand: { accent: "#F0302E", text: "#FFFFFF", card: "solid", card_color: "#141414" },
  },
  {
    // Clean white type on a desaturated room, bold white key word, glass cards.
    id: "klein",
    style: {
      preset: "clean",
      color: "#F2F2F2",
      highlight: "#FFFFFF",
      size: 80,
      emphasis: "auto",
      punctuation: true,
      max_words: 4,
      max_chars: 20,
      lines: 2,
    },
    brand: {
      accent: "#FFFFFF",
      text: "#FFFFFF",
      card: "glass",
      card_color: "#1A1C20",
      font_display: "Montserrat",
    },
  },
  {
    // News motion design: small white words, teal capitals, neon-framed cards.
    id: "maxdata",
    style: {
      preset: "clean",
      color: "#FFFFFF",
      highlight: "#2CE5D3",
      size: 78,
      emphasis: "auto",
      punctuation: false,
      max_words: 4,
      max_chars: 22,
      lines: 2,
    },
    brand: {
      accent: "#2CE5D3",
      up: "#2CE5A0",
      text: "#FFFFFF",
      card: "neon",
      card_color: "#0B1016",
      font_display: "Montserrat",
      font_body: "Inter",
    },
  },
];
