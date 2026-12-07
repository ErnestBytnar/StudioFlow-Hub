/** Lists that build up over the whole reel: a numbered ranking (logos fly onto their place)
 * and a tier list (S..F rows that fill up). Full-frame templates (design 1080x1920). */

import { clamp, easeInOutCubic, easeOutCubic, spring } from "../ease";
import { coinDisk, font, noShadow, rgba, textShadow } from "../paint";
import type { Ctx2D, Frame, ImageLike, Size, Template } from "../types";
import { num, str, tracking } from "./util";

const W = 1080;
const H = 1920;

export interface ListEntry {
  key: string; // rank ("9") or tier ("S")
  label: string;
  at: number; // ms since the graphic started
}

/** ``9 Aster @1.2`` / ``S Samochód @0:03.5``: one entry per line; without ``@`` the entries
 * appear one after another from the start. */
export function parseEntries(text: string): ListEntry[] {
  const out: ListEntry[] = [];
  let auto = 300;
  for (const line of text.split(/\r?\n/)) {
    const m = /^\s*([^\s.)]+)[.)]?\s+(.+?)(?:\s*@\s*(\d+(?::\d+)?(?:[.,]\d+)?))?\s*$/u.exec(line);
    if (!m) continue;
    let at = auto;
    if (m[3]) {
      const [a, b] = m[3].replace(",", ".").split(":");
      at = Math.round((b !== undefined ? Number(a) * 60 + Number(b) : Number(a)) * 1000);
    }
    auto = at + 1800;
    out.push({ key: m[1].toUpperCase(), label: m[2].trim(), at });
  }
  return out;
}

function logos(f: Frame): Record<string, string> {
  try {
    const v = JSON.parse(str(f, "logos") || "{}");
    return v && typeof v === "object" ? (v as Record<string, string>) : {};
  } catch {
    return {};
  }
}

function logoOf(f: Frame, label: string): ImageLike | null {
  const id = logos(f)[label.toUpperCase()];
  return id ? f.assets.image(id, "main") : null;
}

const POP_MS = 900; // logo stays big next to the speaker
const FLY_MS = 650;

/** Where a logo is at time t: big at the pop point, then flying (arc) to its slot. */
function flight(
  t: number,
  e: ListEntry,
  pop: { x: number; y: number },
  slot: { x: number; y: number; r: number },
) {
  const local = t - e.at;
  if (local < 0) return null;
  const popR = 92;
  if (local < POP_MS) {
    return { x: pop.x, y: pop.y, r: popR * (0.15 + 0.85 * spring(clamp(local / 420), 0.45, 11)), spin: 1 };
  }
  const u = easeInOutCubic(clamp((local - POP_MS) / FLY_MS));
  const cx = (pop.x + slot.x) / 2;
  const cy = Math.min(pop.y, slot.y) - 160; // arc over the top
  const x = (1 - u) * (1 - u) * pop.x + 2 * (1 - u) * u * cx + u * u * slot.x;
  const y = (1 - u) * (1 - u) * pop.y + 2 * (1 - u) * u * cy + u * u * slot.y;
  return { x, y, r: popR + (slot.r - popR) * u, spin: 1 };
}

/** The entry being talked about right now (shown as a big headline). */
function current(entries: ListEntry[], t: number): ListEntry | null {
  let cur: ListEntry | null = null;
  for (const e of entries) if (t >= e.at && (!cur || e.at >= cur.at)) cur = e;
  return cur;
}

function headline(ctx: Ctx2D, f: Frame, e: ListEntry | null, x: number, y: number, suffix: string): void {
  if (!e) return;
  const local = f.t - e.at;
  const u = clamp(local / 380);
  ctx.save();
  ctx.globalAlpha = clamp(u * 2.5);
  ctx.translate(x, y + (1 - spring(u, 0.7, 9)) * 40);
  ctx.font = `italic ${font(f.brand.font_display, 900, 96)}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  textShadow(ctx, f, true);
  ctx.fillStyle = f.brand.text;
  ctx.fillText(`${e.label}${suffix}`, 0, 0);
  ctx.restore();
}

// -- ranking -------------------------------------------------------------------------------

export const ranking: Template = {
  id: "ranking",
  designW: W,
  pad: 0,
  params: [
    { key: "title", kind: "text", default: "RANKING KRYPTOWALUT" },
    { key: "entries", kind: "textarea", default: "10 Bitcoin @0.5\n9 Ethereum @3\n8 Solana @5.5" },
    { key: "places", kind: "number", default: 10, min: 3, max: 10, step: 1 },
    { key: "side", kind: "select", default: "left", options: ["left", "right"] },
    { key: "suffix", kind: "text", default: "?" },
    { key: "pop_y", kind: "number", default: 0.6, min: 0.2, max: 0.85, step: 0.01 },
    { key: "logos", kind: "text", default: "", hidden: true },
  ],
  defaults: { w: 1, duration_ms: 15000, anim_in: "fade", anim_out: "fade", idle: "none" },
  size(): Size {
    return { w: W, h: H };
  },
  draw(ctx, f) {
    const entries = parseEntries(str(f, "entries"));
    const count = Math.round(clamp(num(f, "places", 10), 3, 10));
    const right = str(f, "side") === "right";
    const colX = right ? W - 92 : 92;
    const top = 230;
    const step = Math.min(122, 1220 / count);
    const slotOf = (key: string) => {
      const rank = Number.parseInt(key, 10);
      if (!Number.isFinite(rank) || rank < 1 || rank > count) return null;
      return { x: colX + (right ? -100 : 100), y: top + (rank - 1) * step, r: Math.min(46, step * 0.38) };
    };

    // Title
    ctx.save();
    textShadow(ctx, f);
    ctx.fillStyle = f.brand.text;
    ctx.font = font(f.brand.font_body, 700, 34);
    tracking(ctx, 3);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.globalAlpha = easeOutCubic(clamp(f.t / 400));
    ctx.fillText(str(f, "title").toUpperCase(), W / 2, 150);
    ctx.restore();

    // Numbered column
    ctx.save();
    ctx.globalAlpha = easeOutCubic(clamp(f.t / 500));
    for (let r = 1; r <= count; r++) {
      const y = top + (r - 1) * step;
      ctx.beginPath();
      ctx.arc(colX, y, Math.min(40, step * 0.33), 0, Math.PI * 2);
      ctx.strokeStyle = rgba(f.brand.text, 0.85);
      ctx.lineWidth = 2.5;
      textShadow(ctx, f);
      ctx.stroke();
      ctx.fillStyle = f.brand.text;
      ctx.font = font(f.brand.font_body, 600, Math.min(44, step * 0.36));
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(r), colX, y + 1);
    }
    ctx.restore();

    headline(ctx, f, current(entries, f.t), right ? W * 0.4 : W * 0.6, 330, str(f, "suffix"));

    const pop = { x: W * 0.56, y: H * num(f, "pop_y", 0.6) };
    for (const e of entries) {
      const slot = slotOf(e.key);
      if (!slot) continue;
      const p = flight(f.t, e, pop, slot);
      if (!p) continue;
      coinDisk(ctx, f, p.x, p.y, p.r, logoOf(f, e.label), e.label, f.brand.accent, p.spin);
    }
    noShadow(ctx);
  },
};

function chip(ctx: Ctx2D, f: Frame, cx: number, cy: number, w: number, label: string, k: number): void {
  const h = 70 * k;
  ctx.save();
  textShadow(ctx, f, true);
  ctx.beginPath();
  ctx.roundRect(cx - w / 2, cy - h / 2, w, h, h / 2);
  ctx.fillStyle = f.brand.accent;
  ctx.fill();
  noShadow(ctx);
  ctx.fillStyle = "#111";
  ctx.font = font(f.brand.font_body, 800, 36 * k);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(label, cx, cy + 1);
  ctx.restore();
}

// -- tier list -------------------------------------------------------------------------------

const TIER_COLORS = ["#FF7F7F", "#FFBF7F", "#FFDF7F", "#BFFF7F", "#7FBFFF", "#BF7FBF", "#9E9E9E"];

export const tierList: Template = {
  id: "tier_list",
  designW: W,
  pad: 0,
  params: [
    { key: "title", kind: "text", default: "" },
    { key: "tiers", kind: "text", default: "S A B C D F" },
    { key: "entries", kind: "textarea", default: "S Bitcoin @0.5\nA Ethereum @3\nF Memecoiny @5.5" },
    { key: "board_y", kind: "number", default: 0.58, min: 0.3, max: 0.8, step: 0.01 },
    { key: "suffix", kind: "text", default: "" },
    { key: "pop_y", kind: "number", default: 0.3, min: 0.2, max: 0.85, step: 0.01 },
    { key: "logos", kind: "text", default: "", hidden: true },
  ],
  defaults: { w: 1, duration_ms: 15000, anim_in: "fade", anim_out: "fade", idle: "none" },
  size(): Size {
    return { w: W, h: H };
  },
  draw(ctx, f) {
    const tiers = str(f, "tiers")
      .split(/[\s,]+/)
      .filter(Boolean)
      .slice(0, 7);
    const entries = parseEntries(str(f, "entries"));
    const rowH = 112;
    const x0 = 60;
    const x1 = W - 60;
    const labelW = 104;
    const y0 = H * num(f, "board_y", 0.58) - (tiers.length * rowH) / 2;
    const reveal = easeOutCubic(clamp(f.t / 450));

    if (str(f, "title")) headline(ctx, f, { key: "", label: str(f, "title"), at: 0 }, W / 2, y0 - 150, "");

    // Board: coloured tier labels and dark rows, sliding in row by row.
    tiers.forEach((tier, i) => {
      const y = y0 + i * rowH;
      const u = easeOutCubic(clamp((f.t - i * 60) / 420));
      ctx.save();
      ctx.globalAlpha = u * reveal;
      ctx.translate((1 - u) * -60, 0);
      ctx.fillStyle = "rgba(20,20,22,0.92)";
      ctx.fillRect(x0, y, x1 - x0, rowH - 4);
      ctx.fillStyle = TIER_COLORS[i % TIER_COLORS.length];
      ctx.fillRect(x0, y, labelW, rowH - 4);
      ctx.fillStyle = "#151515";
      ctx.font = font(f.brand.font_display, 900, 56);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(tier.toUpperCase(), x0 + labelW / 2, y + rowH / 2);
      ctx.restore();
    });

    headline(ctx, f, current(entries, f.t), W / 2, y0 - 36, str(f, "suffix"));

    // Items: each takes the next free place in its row. A logo when the library has one,
    // otherwise a text chip ("Samochód").
    const nextX = new Map<string, number>();
    const pop = { x: W * 0.5, y: H * num(f, "pop_y", 0.42) };
    ctx.font = font(f.brand.font_body, 800, 36);
    for (const e of [...entries].sort((a, b) => a.at - b.at)) {
      const row = tiers.findIndex((tr) => tr.toUpperCase() === e.key);
      if (row < 0) continue;
      const img = logoOf(f, e.label);
      ctx.font = font(f.brand.font_body, 800, 36);
      const w = img ? 92 : ctx.measureText(e.label).width + 40;
      const left = nextX.get(e.key) ?? x0 + labelW + 14;
      nextX.set(e.key, left + w + 12);
      if (left + w > x1 - 8) continue;
      const slot = { x: left + w / 2, y: y0 + row * rowH + rowH / 2 - 2, r: 44 };
      const p = flight(f.t, e, pop, slot);
      if (!p) continue;
      if (img) coinDisk(ctx, f, p.x, p.y, p.r, img, e.label, f.brand.accent, p.spin);
      else chip(ctx, f, p.x, p.y, w * (p.r / 44), e.label, p.r / 44);
    }
    noShadow(ctx);
  },
};
