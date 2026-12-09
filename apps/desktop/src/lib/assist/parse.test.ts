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
    expect(op("whip na cięciu w 0:14")).toMatchObject({ op: "fx", kind: "whip", at: { ms: 14000 } });
    expect(op("przejście zoom w 0:14")).toMatchObject({ op: "fx", kind: "zoom" });
    expect(op("przejście w prawo")).toMatchObject({ op: "fx", kind: "whip", direction: "right" });
    expect(op("glitch tutaj")).toMatchObject({ op: "fx", kind: "glitch" });
    expect(op("mocny wstrząs na 0:05")).toMatchObject({
      op: "fx",
      kind: "shake",
      strength: 1.4,
      at: { ms: 5000 },
    });
    expect(op("zoom na wykres przez 3 s")).toMatchObject({ op: "camera" });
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
    expect(parseCommand("zrób to bardziej dynamiczne w drugiej połowie", ctx).ok).toBe(false);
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

describe("new templates and caption decorations (E7)", () => {
  it("adds a counter, pictograms and a breaking bar", () => {
    expect(op("licznik 82 tysiące dolarów")).toMatchObject({
      template: "counter",
      params: { value: "82 000 $" },
    });
    expect(op("piktogramy 3 na 10 osób traci pieniądze")).toMatchObject({
      template: "pictograms",
      params: { text: "*3 na 10* osób traci pieniądze", filled: 3, total: 10, icon: "person", cols: 5 },
    });
    expect(op("breaking news „Bitcoin powyżej 100k” na początku")).toMatchObject({
      template: "breaking",
      params: { text: "Bitcoin powyżej 100k" },
      at: { edge: "start" },
    });
  });

  it("decorates caption words without touching emphasis", () => {
    expect(op("zakreśl ATH")).toEqual({
      op: "caption",
      at: { phrase: "ATH" },
      words: 1,
      emph: null,
      decor: "marker",
    });
    expect(op("zakreśl ATH kółkiem")).toMatchObject({ at: { phrase: "ATH" }, decor: "circle" });
    expect(op("obrysuj „no więc”")).toMatchObject({ at: { phrase: "no więc" }, words: 2, decor: "circle" });
    expect(op("podkreśl linią spadki")).toMatchObject({ at: { phrase: "spadki" }, decor: "underline" });
    expect(op("dodaj 🔥 po ATH")).toMatchObject({ at: { phrase: "ATH" }, decor: "🔥" });
    expect(op("usuń kółko z ATH")).toMatchObject({ at: { phrase: "ATH" }, decor: "" });
    expect(op("podkreśl ATH")).toMatchObject({ emph: true }); // still the key-word emphasis
  });

  it("draws a hand-drawn mark over the picture, not on a caption word", () => {
    // "na" and "wsparcie" are spoken words: the old rules circled the caption word instead.
    const words = [...ctx.words, { text: "cenę", start_ms: 9000, end_ms: 9400 }];
    const c = { ...ctx, words };
    const r = parseCommand("narysuj kółko na cenę", c);
    expect(r.ok && r.ops[0]).toMatchObject({
      op: "add_graphic",
      template: "draw_mark",
      params: { shape: "circle" },
      at: { ms: 4200 },
    });
    expect(op("hand drawn circle tutaj")).toMatchObject({
      template: "draw_mark",
      params: { shape: "circle" },
    });
    expect(op("zielona ramka na wykresie od 0:03 do 0:06")).toMatchObject({
      template: "draw_mark",
      params: { shape: "rect", color: "up" },
      at: { ms: 3000 },
      duration_ms: 3000,
    });
    expect(op("duże odręczne podkreślenie pod ceną")).toMatchObject({
      params: { shape: "underline" },
      w: 0.65,
    });
    expect(op("narysuj strzałkę")).toMatchObject({ template: "draw_mark", params: { shape: "arrow" } });
    expect(op("krzyżyk na wykresie")).toMatchObject({ params: { shape: "cross" } });
    // still captions / callout
    expect(op("zakreśl ATH kółkiem")).toMatchObject({ op: "caption", decor: "circle" });
    expect(op("strzałka w dół TU ODBICIE")).toMatchObject({ template: "callout" });
    expect(op("usuń kółko z ATH")).toMatchObject({ op: "caption", decor: "" });
    const summary = parseCommand("kółko tutaj", ctx);
    expect(summary.ok && summary.summary).toContain("przeciągnij na podglądzie");
  });

  it("shows illustrative indicators and the Fear & Greed dial", () => {
    const scene = (text: string) => (op(text).params as { scene: string }).scene;
    expect(op("wykres macd od dołu")).toMatchObject({
      op: "add_graphic",
      template: "ta_scene",
      at: { ms: 4200 },
    });
    expect(scene("wykres macd od dołu")).toBe("macd_bull_cross");
    expect(scene("MACD przecina od góry na 0:05")).toBe("macd_bear_cross");
    expect(scene("RSI wyprzedanie")).toBe("rsi_oversold");
    expect(scene("rsi powyżej 70")).toBe("rsi_overbought");
    expect(scene("bycza dywergencja")).toBe("rsi_bull_div");
    expect(scene("niedźwiedzia dywergencja na rsi")).toBe("rsi_bear_div");
    expect(scene("golden cross tutaj")).toBe("golden_cross");
    expect(scene("krzyż śmierci")).toBe("death_cross");
    expect(scene("wybicie oporu")).toBe("breakout");
    expect(scene("przebicie wsparcia")).toBe("breakdown");
    expect(scene("odbicie od wsparcia przez 4 s")).toBe("support_bounce");
    expect(scene("podwójne dno")).toBe("double_bottom");
    expect(scene("formacja głowa z ramionami")).toBe("head_shoulders");
    expect(scene("odwrócona głowa z ramionami")).toBe("inv_head_shoulders");
    expect(op("dodaj linię wsparcia na 64k od 0:12")).toMatchObject({ template: "level_line" });

    const fg = (text: string) => (op(text).params as { value: number }).value;
    expect(op("ekstremalnie niskie poziomy fear and greed")).toMatchObject({
      template: "fear_greed",
      params: { label: "FEAR & GREED", date: "", source: false },
    });
    expect(fg("ekstremalnie niskie poziomy fear and greed")).toBe(9);
    expect(fg("fear and greed 12 na 0:03")).toBe(12);
    expect(fg("indeks strachu i chciwości chciwość")).toBe(72);
    expect(fg("skrajna chciwość")).toBe(91);
    expect(fg("dodaj fear & greed")).toBe(50);
  });
});
