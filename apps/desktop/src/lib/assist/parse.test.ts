import { describe, expect, it } from "vitest";
import { type AssistOp, numberIn, type ParseCtx, parseCommand } from "./parse";

const TEXT = "Bitcoin ma wsparcie na 64 tysiącach a ATH było w marcu no więc uwaga na spadki";
const ctx: ParseCtx = {
  words: TEXT.split(" ").map((text, i) => ({ text, start_ms: 1000 + i * 500, end_ms: 1400 + i * 500 })),
  graphics: [
    { id: "a", template: "coin_badge", start_ms: 900, end_ms: 3000, x: 0.26, y: 0.14 },
    { id: "b", template: "coin_badge", start_ms: 6000, end_ms: 8000, x: 0.26, y: 0.14 },
    { id: "c", template: "hook_title", start_ms: 0, end_ms: 2400, x: 0.5, y: 0.12 },
  ],
  clockMs: 4200,
  lengthMs: 20000,
  recipes: [
    { id: "hype", name: "Hype" },
    { id: "ekspert", name: "Ekspert" },
  ],
  names: { level_line: "Linia poziomu", coin_badge: "Plakietka coina", big_number: "Duża liczba" },
};

function op(text: string): AssistOp {
  const r = parseCommand(text, ctx);
  if (!r.ok) throw new Error(`not parsed: ${text}: ${r.reason}`);
  expect(r.ops).toHaveLength(1);
  return r.ops[0];
}

describe("assistant without AI", () => {
  it("adds graphics with times and parameters", () => {
    expect(op("dodaj linię wsparcia na 64k od 0:12")).toMatchObject({
      op: "add_graphic",
      template: "level_line",
      params: { kind: "support", text: "WSPARCIE 64K" },
      at: { ms: 12000 },
    });
    expect(op("dodaj linię oporu 85 tysięcy 0:05–0:09")).toMatchObject({
      params: { kind: "resistance", text: "OPÓR 85K" },
      at: { ms: 5000 },
      duration_ms: 4000,
    });
    expect(op("pokaż cenę BTC 82 tysiące gdy mówi o ATH")).toMatchObject({
      template: "price_card",
      params: { symbol: "BTC", price: "82 000 $" },
      at: { phrase: "ATH" },
    });
    expect(op("dodaj liczbę +40% na zielono tutaj")).toMatchObject({
      template: "big_number",
      params: { value: "+40%", color: "up" },
      at: { ms: 4200 },
    });
    expect(op("dodaj plakietkę solany na początku")).toMatchObject({
      template: "coin_badge",
      params: { symbol: "SOL", name: "Solana" },
      at: { edge: "start" },
    });
    expect(op("pieczątka „uwaga” przy słowie spadki")).toMatchObject({
      template: "word_stamp",
      params: { text: "UWAGA", color: "down", icon: "warn" },
      at: { phrase: "spadki" },
    });
    expect(op("dodaj tytuł „Nikt wam *tego* nie powie” na początku przez 3 s")).toMatchObject({
      template: "hook_title",
      params: { text: "Nikt wam *tego* nie powie" },
      duration_ms: 3000,
    });
    expect(op("dodaj pasek postępu")).toMatchObject({ template: "progress_bar", at: { edge: "start" } });
    expect(op("wezwanie „Obserwuj po więcej” na końcu")).toMatchObject({
      template: "lower_third",
      params: { title: "Obserwuj po więcej" },
      at: { edge: "end" },
    });
    expect(op("strzałka w dół „TU ODBICIE” 0:07")).toMatchObject({
      template: "callout",
      params: { text: "TU ODBICIE", direction: "down" },
    });
  });

  it("moves the camera", () => {
    expect(op("zoom na wykres przez 3 s")).toMatchObject({
      op: "camera",
      kind: "punch",
      target: "chart",
      duration_ms: 3000,
      at: { ms: 4200 },
    });
    expect(op("przybliż o 30% gdy mówi o ATH")).toMatchObject({ zoom: 1.3, at: { phrase: "ATH" } });
    expect(op("powolny najazd na początku")).toMatchObject({ kind: "push", at: { edge: "start" } });
    expect(op("błysk na 0:12")).toMatchObject({ op: "fx", kind: "flash", at: { ms: 12000 }, color: "white" });
  });

  it("edits, removes and emphasises", () => {
    expect(op("usuń drugą plakietkę")).toEqual({ op: "remove_graphic", target: { id: "b" } });
    expect(op("usuń ostatnią grafikę")).toEqual({ op: "remove_graphic", target: { id: "b" } });
    expect(op("wydłuż tytuł o 2 s")).toEqual({ op: "edit_graphic", target: { id: "c" }, duration_ms: 4400 });
    expect(op("przesuń pierwszą plakietkę wyżej")).toMatchObject({ target: { id: "a" }, y: 0.06 });
    expect(op("przesuń plakietkę na 0:15")).toMatchObject({ target: { id: "b" }, at: { ms: 15000 } });
    expect(op("podkreśl ATH")).toEqual({ op: "caption", at: { phrase: "ATH" }, words: 1, emph: true });
    expect(op("wyróżnij „no więc”")).toMatchObject({ at: { phrase: "no więc" }, words: 2 });
    expect(op("zrób z tego Hype")).toEqual({ op: "recipe", recipe: "hype" });
  });

  it("shows what it will do and leaves the rest to AI", () => {
    const r = parseCommand("dodaj linię wsparcia na 64k od 0:12", ctx);
    expect(r.ok && r.summary).toBe("Linia poziomu WSPARCIE 64K · 0:12");
    expect(parseCommand("pokaż MACD BTC, gdy o nim mówi", ctx).ok).toBe(false);
    expect(parseCommand("niech logo przeleci do rogu", ctx).ok).toBe(false);
    expect(parseCommand("usuń trzecią plakietkę", ctx)).toMatchObject({ ok: false });
    expect(parseCommand("podkreśl ethereum", ctx)).toEqual({
      ok: false,
      reason: "Nie ma w rolce słów „ethereum”",
    });
  });

  it("reads spoken numbers", () => {
    expect(numberIn("64 tys.")).toMatchObject({ short: "64K", long: "64 000 $" });
    expect(numberIn("1,2 mln")).toMatchObject({ short: "1,2 MLN" });
    expect(numberIn("3 razy")).toMatchObject({ short: "3x" });
    expect(numberIn("75 842")).toMatchObject({ short: "75 842" });
  });
});
