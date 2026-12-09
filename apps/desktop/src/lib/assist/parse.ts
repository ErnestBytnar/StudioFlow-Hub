import { SCENE_SPECS, type SceneId } from "../../motion/scenes";

/** The assistant without AI (ADR 0007 §4): Polish editing commands -> ReelOps@1, in the UI,
 * instantly. Anything it does not understand goes to the AI request (job reel-assist). */

export interface Anchor {
  word?: number;
  phrase?: string;
  occurrence?: number;
  ms?: number;
  edge?: "start" | "end";
}

/** One ReelOps@1 operation (the core validates it again). */
export type AssistOp = { op: string; at?: Anchor } & Record<string, unknown>;

export interface AssistWord {
  text: string;
  start_ms: number;
  end_ms: number;
}

export interface AssistGraphic {
  id: string;
  template: string;
  start_ms: number;
  end_ms: number;
  x: number;
  y: number;
}

export interface ParseCtx {
  words: AssistWord[];
  graphics: AssistGraphic[];
  clockMs: number;
  lengthMs: number;
  recipes: { id: string; name: string }[];
  names: Record<string, string>; // template id -> Polish name (catalog)
}

export type Parsed =
  | { ok: true; ops: AssistOp[]; title: string; summary: string; firstMs: number }
  | { ok: false; reason: string };

const group = (n: number) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
const clock = (ms: number) => {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};
const round3 = (v: number) => Math.round(v * 1000) / 1000;

export function fold(s: string): string {
  return s.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[̀-ͯ]/g, "");
}

// -- coins and numbers ---------------------------------------------------------------------------

const COINS: [string, string, string[]][] = [
  ["BTC", "Bitcoin", ["bitcoin", "btc", "bitek"]],
  ["ETH", "Ethereum", ["ethereum", "eth", "eter"]],
  ["SOL", "Solana", ["solan", "sol"]],
  ["XRP", "XRP", ["xrp", "ripple"]],
  ["BNB", "BNB", ["bnb", "binance coin"]],
  ["DOGE", "Dogecoin", ["doge"]],
  ["ADA", "Cardano", ["cardano", "ada"]],
  ["TON", "Toncoin", ["toncoin", "ton"]],
  ["LINK", "Chainlink", ["chainlink"]],
  ["AVAX", "Avalanche", ["avalanche", "avax"]],
  ["DOT", "Polkadot", ["polkadot"]],
  ["SUI", "Sui", ["sui"]],
  ["PEPE", "Pepe", ["pepe"]],
];

function coinIn(text: string): { symbol: string; name: string } | null {
  const words = fold(text).split(/[^a-z0-9]+/);
  for (const [symbol, name, stems] of COINS)
    if (words.some((w) => stems.some((s) => (s.length <= 4 ? w === s : w.startsWith(s)))))
      return { symbol, name };
  return null;
}

/** "64k", "64 tys.", "64 000", "1,2 mln", "+40%", "3x" -> { short: "64K", long: "64 000" }. */
export function numberIn(text: string): { short: string; long: string; money: boolean } | null {
  const m =
    /([+\-−]?)(\$?)(\d{1,3}(?:[  ]\d{3})+|\d+)(?:[.,](\d+))?\s*(k\b|tys\.?|tysi\w*|mln|milion\w*|%|procent\w*|x\b|razy)?\s*(\$|usd|dolar\w*)?/i.exec(
      text,
    );
  if (!m) return null;
  const [, sign, cur1, int, frac, unitRaw, cur2] = m;
  const digits = int.replace(/\s/g, "");
  const unit = fold(unitRaw ?? "");
  const num = frac ? `${digits},${frac}` : digits;
  const money = Boolean(cur1 || cur2);
  if (unit.startsWith("k") || unit.startsWith("tys")) {
    const full = Math.round(Number(`${digits}.${frac ?? 0}`) * 1000);
    return { short: `${sign}${num}K`, long: `${group(full)} $`, money: true };
  }
  if (unit.startsWith("mln") || unit.startsWith("milion"))
    return { short: `${sign}${num} MLN`, long: `${num} mln $`, money: true };
  if (unit === "%" || unit.startsWith("procent"))
    return { short: `${sign || "+"}${num}%`, long: "", money: false };
  if (unit === "x" || unit === "razy") return { short: `${num}x`, long: "", money: false };
  const grouped = group(Number(digits));
  return { short: `${sign}${grouped}`, long: `${grouped} $`, money };
}

// -- time ------------------------------------------------------------------------------------------

const CLOCK = /(\d{1,2}):(\d{2})(?:[.,](\d))?/;
const clockMs = (m: RegExpExecArray) => (Number(m[1]) * 60 + Number(m[2])) * 1000 + Number(m[3] ?? 0) * 100;

interface When {
  at: Anchor;
  durationMs?: number;
  rest: string; // the text without the time expressions
}

function when(text: string, ctx: ParseCtx): When {
  let rest = ` ${text} `;
  let at: Anchor | undefined;
  let durationMs: number | undefined;
  const range = /(?:od\s+)?(\d{1,2}:\d{2}(?:[.,]\d)?)\s*(?:–|-|do)\s*(\d{1,2}:\d{2}(?:[.,]\d)?)/i.exec(rest);
  if (range) {
    const a = clockMs(CLOCK.exec(range[1]) as RegExpExecArray);
    const b = clockMs(CLOCK.exec(range[2]) as RegExpExecArray);
    at = { ms: a };
    if (b > a) durationMs = b - a;
    rest = rest.replace(range[0], " ");
  }
  const dur = /(?:przez|na)\s+(\d+(?:[.,]\d+)?)\s*(?:s\b|sek\w*)/i.exec(rest);
  if (dur) {
    durationMs = Math.round(Number(dur[1].replace(",", ".")) * 1000);
    rest = rest.replace(dur[0], " ");
  }
  if (!at) {
    const one = /(?:\b(?:od|w|na|o|przy)\s+)?(\d{1,2}:\d{2}(?:[.,]\d)?)/i.exec(rest);
    if (one) {
      at = { ms: clockMs(CLOCK.exec(one[1]) as RegExpExecArray) };
      rest = rest.replace(one[0], " ");
    }
  }
  if (!at) {
    const said =
      /\b(?:gdy|kiedy)\s+(?:mówi|mowi|wspomina|pada)(?:\s+(?:o|słowo|slowo))?\s+[„"»']?([^„"»«”'.,;]+?)[”"«']?(?=$|[.,;]|\s+(?:przez|na\s+\d|od|do)\b)/i.exec(
        rest,
      ) ??
      /\b(?:przy|na)\s+(?:słowie|slowie|słowo|slowo)\s+[„"»']?([^„"»«”'.,;]+?)[”"«']?(?=$|[.,;]|\s)/i.exec(
        rest,
      );
    if (said) {
      at = { phrase: said[1].trim().split(/\s+/).slice(0, 4).join(" ") };
      rest = rest.replace(said[0], " ");
    }
  }
  if (!at) {
    if (/\b(na|od)\s+(początku|poczatku|start\w*)\b/i.test(rest)) at = { edge: "start" };
    else if (/\bna\s+(końcu|koncu|koniec)\b/i.test(rest)) at = { edge: "end" };
    rest = rest.replace(/\b(na|od)\s+(początku|poczatku|start\w*|końcu|koncu|koniec)\b/i, " ");
  }
  rest = rest.replace(/\b(tutaj|tu|teraz|w tym miejscu)\b/i, " ");
  return { at: at ?? { ms: Math.round(ctx.clockMs) }, durationMs, rest: rest.replace(/\s+/g, " ").trim() };
}

/** Reel ms of an anchor for the preview line (the core resolves it again). */
export function anchorMs(a: Anchor, ctx: ParseCtx): number | null {
  if (a.ms !== undefined) return a.ms;
  if (a.edge === "start") return 0;
  if (a.edge === "end") return Math.max(0, ctx.lengthMs - 3000);
  if (a.word !== undefined) return ctx.words[a.word]?.start_ms ?? null;
  if (a.phrase) {
    const want = fold(a.phrase).split(/\s+/).filter(Boolean);
    const ws = ctx.words.map((w) => fold(w.text).replace(/[^\w%$+.,-]/g, ""));
    let seen = 0;
    for (let i = 0; i + want.length <= ws.length; i++) {
      const hit = want.every((x, k) => (x.length >= 4 ? ws[i + k].startsWith(x) : ws[i + k] === x));
      if (hit && ++seen === (a.occurrence ?? 1)) return ctx.words[i].start_ms;
    }
    return null;
  }
  return null;
}

// -- targets ---------------------------------------------------------------------------------------

const ORDINALS: [RegExp, number][] = [
  [/\bpierwsz/, 1],
  [/\bdrug/, 2],
  [/\btrzec/, 3],
  [/\bczwart/, 4],
  [/\bpiat/, 5],
  [/\bostatni|\bostatnia|\bostatnią/, -1],
];

/** Template words (folded stems) -> template id. */
const TEMPLATE_WORDS: [RegExp, string][] = [
  [/\bbreaking|\bpiln|\bz ostatniej chwili/, "breaking"],
  [/\blicznik|\bbebenek|\bodliczani/, "counter"],
  [/\bpiktogram|\bludzik|\bsiatk\w* ikon/, "pictograms"],
  [/\blini\w*\s+(wsparci|oporu|celu|poziomu)|\blini\w* poziom|\b(wsparcie|opor|target)\b/, "level_line"],
  [/\bkart\w*\s+cen|\bcen[aeyę]\b|\bcene\b/, "price_card"],
  [/\b(duz\w*\s+)?liczb|\bnumer\b/, "big_number"],
  [/\bplakietk|\blogo\b|\bodznak/, "coin_badge"],
  [/\bpieczatk|\bstempl|\bakcent/, "word_stamp"],
  [/\bstrzalk|\bcallout/, "callout"],
  [/\btytul|\bhook|\bnaglowek/, "hook_title"],
  [/\bpasek postepu|\bprogress/, "progress_bar"],
  [/\bpas\w* z podpisem|\bpodpis|\bwezwani|\bcta\b|\bobserwuj/, "lower_third"],
  [/\bbly?sk|\bflash/, "flash"],
  [/\branking/, "ranking"],
  [/\btier/, "tier_list"],
];

function templateIn(folded: string): string | null {
  for (const [re, id] of TEMPLATE_WORDS) if (re.test(folded)) return id;
  if (/\bgrafik/.test(folded)) return "";
  return null;
}

function nthIn(folded: string): number {
  for (const [re, n] of ORDINALS) if (re.test(folded)) return n;
  return -1;
}

function pickTarget(ctx: ParseCtx, template: string | null, nth: number): AssistGraphic | null {
  const pool = ctx.graphics
    .filter((g) => !template || g.template === template)
    .sort((a, b) => a.start_ms - b.start_ms);
  if (!pool.length) return null;
  const k = nth > 0 ? nth - 1 : pool.length + nth;
  return pool[k] ?? null;
}

// -- text on graphics ------------------------------------------------------------------------------

function quoted(text: string): string | null {
  const m = /[„"»']([^„"»«”']+)[”"«']/.exec(text);
  return m ? m[1].trim() : null;
}

/** Text for a graphic: quoted, else what follows the template words (without fillers). */
function textAfter(rest: string, stem: RegExp, original: string): string {
  const q = quoted(original);
  if (q) return q;
  const folded = fold(rest);
  const m = stem.exec(folded);
  const tail = m ? rest.slice(m.index + m[0].length) : rest;
  return tail
    .replace(/^\s*(z napisem|z tekstem|napis|tekst|ze słowem|ze slowem|:)\s*/i, "")
    .replace(/\s+(na górze|na gorze|na dole|u góry|u gory)\b.*/i, "")
    .trim();
}

const STAMP_COLORS: [RegExp, string, string][] = [
  [/uwag|ostrzez|ryzyk|scam|krach|spad|dump|bess/, "down", "warn"],
  [/wzrost|rosn|pomp|hoss|ath|ksiezyc/, "up", "up"],
];

function stampStyle(text: string): { color: string; icon: string } {
  const f = fold(text);
  for (const [re, color, icon] of STAMP_COLORS)
    if (re.test(f)) return { color, icon: icon === "warn" ? "warn" : icon };
  return { color: "accent", icon: "none" };
}

function colorIn(folded: string): string | null {
  if (/zielon/.test(folded)) return "up";
  if (/czerwon/.test(folded)) return "down";
  if (/bial/.test(folded)) return "white";
  if (/marki|akcent|zolt/.test(folded)) return "accent";
  return null;
}

// -- caption decorations ---------------------------------------------------------------------------

const DECOR_NAMES: Record<string, string> = {
  underline: "Podkreślenie",
  marker: "Zakreślacz",
  circle: "Kółko",
};
const EMOJI = /\p{Extended_Pictographic}(?:️|‍\p{Extended_Pictographic})*/u;

/** The original words at the end of ``text`` matching a folded tail (folding keeps word count). */
function lastWords(text: string, foldedTail: string): string {
  const q = quoted(text);
  if (q) return q;
  const n = foldedTail.trim().split(/\s+/).length;
  return text
    .trim()
    .split(/\s+/)
    .slice(-n)
    .join(" ")
    .replace(/^(słowo|slowo|słowa|slowa)\s+/i, "");
}

function decorIn(text: string, f: string): { decor: string; phrase: string } | null {
  const emoji = EMOJI.exec(text);
  if (emoji) {
    const m = /\b(?:po|przy|za|obok|na)\s+(?:slowie\s+|slowem\s+)?(.+)$/.exec(f.replace(EMOJI, " ").trim());
    if (m) return { decor: emoji[0], phrase: lastWords(text.replace(EMOJI, " "), m[1]) };
    return null;
  }
  let m =
    /^(?:usun|zdejmij|wywal)\s+(?:dekoracj\w*|kolko|kolka|podkreslenie|zakreslenie|emoji)\s+(?:z|przy|po|na|ze)?\s*(?:slowa\s+|slowie\s+)?(.+)$/.exec(
      f,
    );
  if (m) return { decor: "", phrase: lastWords(text, m[1]) };
  m = /^(?:obrysuj|otocz|zakresl kolkiem|kolko\s+(?:na|wokol|przy))\s+(?:slowo\s+)?(.+)$/.exec(f);
  if (m) return { decor: "circle", phrase: lastWords(text, m[1]) };
  m = /^zakresl\s+(?:slowo\s+)?(.+?)\s+kolkiem$/.exec(f);
  if (m) return { decor: "circle", phrase: lastWords(text.replace(/\s+kółkiem\s*$/i, ""), m[1]) };
  m =
    /^(?:podkresl\s+(?:linia|kreska|na dole)|narysuj podkreslenie pod|podkreslenie\s+(?:pod|na))\s+(?:slowo\s+)?(.+)$/.exec(
      f,
    );
  if (m) return { decor: "underline", phrase: lastWords(text, m[1]) };
  m = /^(?:zakresl|zakreslacz\s+na|marker\s+na)\s+(?:slowo\s+)?(.+)$/.exec(f);
  if (m) return { decor: "marker", phrase: lastWords(text, m[1]) };
  return null;
}

// -- hand-drawn marks over the picture -------------------------------------------------------------

const MARK_SHAPES: [RegExp, string][] = [
  [/\b(kolk|kolo\b|kolem\b|okreg|okrag|obwodk|elips|owal|circle|kolecz)/, "circle"],
  [/\b(ramk|prostokat|kwadrat|obramuj|obramowan|box\b|rectangle|frame\b)/, "rect"],
  [/\b(podkresleni|kresk\w* pod|underline)/, "underline"],
  [/\b(strzalk|arrow)/, "arrow"],
  [/\b(krzyzyk|iks\b|cross\b|skresl)/, "cross"],
  [/\b(ptaszek|ptaszk|haczyk|check|tick\b)/, "check"],
];
const MARK_NAMES: Record<string, string> = {
  circle: "kółko",
  rect: "ramka",
  underline: "podkreślenie",
  arrow: "strzałka",
  cross: "krzyżyk",
  check: "ptaszek",
};
// Drawn by hand, or about something in the picture (not a word of the captions).
const HAND = /\b(odrecz\w*|recznie|reczn\w*|hand\w*|narysuj\w*|rysowan\w*|markerem|flamastr\w*|drawn|draw)\b/;
const ON_SCREEN =
  /\b(na ekranie|w kadrze|na obrazie|na obrazku|na wykres\w*|na cen\w*|wokol cen\w*|cene|cenie|ceny|na logo|na liczb\w*|na kurs\w*|na swiec\w*|tutaj|tu)\b/;

// -- illustrative TA and the Fear & Greed dial ---------------------------------------------------

/** "wykres macd od dołu", "rsi wyprzedanie", "golden cross", "podwójne dno" -> a ta_scene. */
export function sceneIn(f: string): SceneId | null {
  const bear = /\b(od gory|niedzwiedz\w*|spadkow\w*|bear\w*|sprzedaz\w*|w dol)\b/.test(f);
  if (/golden cross|zlot\w* krzyz/.test(f)) return "golden_cross";
  if (/death cross|krzyz\w* smierci/.test(f)) return "death_cross";
  if (/dywergen|divergen/.test(f)) return bear ? "rsi_bear_div" : "rsi_bull_div";
  if (/\b(macd|makd)\b/.test(f)) return bear ? "macd_bear_cross" : "macd_bull_cross";
  if (/\brsi\b/.test(f))
    return /wykup|overbought|przegrz|powyzej 70|\b70\b|wysok/.test(f) ? "rsi_overbought" : "rsi_oversold";
  if (/odwrocon\w* glow|inverse head/.test(f)) return "inv_head_shoulders";
  if (/glow\w* (z|i) ramion|head and shoulders/.test(f)) return "head_shoulders";
  if (/podwojn\w* (dn|dol)|double bottom/.test(f)) return "double_bottom";
  if (/podwojn\w* szczyt|double top/.test(f)) return "double_top";
  if (/(przebici|zlamani|wybici)\w* (w dol )?wsparci|breakdown/.test(f)) return "breakdown";
  if (/wybici\w*|breakout|przebici\w* opor/.test(f)) return "breakout";
  if (/(odbici|odrzuceni)\w* (od )?opor/.test(f)) return "resistance_reject";
  if (/odbici\w* od wsparci|test\w* wsparci/.test(f)) return "support_bounce";
  return null;
}

/** "ekstremalnie niski fear and greed", "fear & greed 12", "chciwość" -> the dial's value. */
export function fearGreedIn(f: string, rest: string): number | null {
  if (!/\b(fear|greed|fng)\b|\bstrach|\bchciwo/.test(f)) return null;
  const n = /(?:^|\s)(\d{1,3})(?:\s|$)/.exec(` ${rest} `);
  if (n && Number(n[1]) <= 100) return Number(n[1]);
  const said = f.replace(/fear\s*(and|&|i|n)?\s*greed|strach\w*\s*i\s*chciwo\w*|indeks\w*|wskaznik\w*/g, " ");
  const extreme = /ekstrem|skrajn|bardzo|rekord|maksymaln/.test(said);
  if (/nisk|panik|strach|fear|spad|dno/.test(said)) return extreme ? 9 : 27;
  if (/wysok|chciwo|greed|euforr|hoss/.test(said)) return extreme ? 91 : 72;
  return 50;
}

function markIn(f: string): string | null {
  for (const [re, shape] of MARK_SHAPES) if (re.test(f)) return shape;
  return null;
}

// -- the parser ------------------------------------------------------------------------------------

function label(ctx: ParseCtx, id: string) {
  return ctx.names[id] ?? id;
}

function done(
  ctx: ParseCtx,
  text: string,
  ops: AssistOp[],
  what: string,
  at?: Anchor,
  durationMs?: number,
): Parsed {
  const ms = at ? anchorMs(at, ctx) : null;
  const time =
    ms === null ? "" : durationMs ? ` · ${clock(ms)}–${clock(ms + durationMs)}` : ` · ${clock(ms)}`;
  return { ok: true, ops, title: text.trim(), summary: `${what}${time}`, firstMs: ms ?? ctx.clockMs };
}

export function parseCommand(input: string, ctx: ParseCtx): Parsed {
  const text = input.trim().replace(/[.!]+$/, "");
  const f = fold(text);
  if (text.length < 3) return { ok: false, reason: "" };

  // Recipe: "zrób z tego Hype", "przepis ekspert", "w stylu explainer".
  const recipe = /\b(zrob z tego|przepis|w stylu|styl)\s+(.+)$/.exec(f);
  if (recipe) {
    const want = recipe[2].trim();
    const r = /domow/.test(want)
      ? { id: "", name: "Styl domowy" }
      : ctx.recipes.find(
          (x) => fold(x.name).startsWith(want) || want.startsWith(fold(x.name)) || x.id === want,
        );
    if (r) return done(ctx, text, [{ op: "recipe", recipe: r.id }], `Przepis: ${r.name}`);
  }

  // A hand-drawn mark over the picture: "narysuj kółko na cenie", "hand drawn circle tutaj",
  // "czerwona ramka na wykresie przez 3 s". The AI does not see the picture either, so it lands in
  // the middle, selected: the editor drags it onto the price on the preview.
  const shape = /^(usun|skasuj|wywal|wyrzuc|zdejmij)\b/.test(f) ? null : markIn(f);
  const callout = /\bstrzalk\w* z (podpisem|napisem|tekstem)|\bcallout|golden cross|death cross/.test(f);
  const decor = decorIn(text, f);
  const decorFound = decor !== null && anchorMs({ phrase: decor.phrase }, ctx) !== null;
  if (
    shape &&
    !callout &&
    (HAND.test(f) || ON_SCREEN.test(f) || !decorFound) &&
    !(shape === "arrow" && !HAND.test(f))
  ) {
    const w = when(text, ctx);
    const params: Record<string, string | number | boolean> = { shape };
    const color = colorIn(f);
    if (color) params.color = color;
    if (/\b(grub\w*|mocn\w*|gruba)\b/.test(f)) params.thickness = 18;
    else if (/\b(ciensk\w*|cienk\w*|delikatn\w*)\b/.test(f)) params.thickness = 7;
    const op: AssistOp = {
      op: "add_graphic",
      template: "draw_mark",
      params,
      at: w.at,
      note: "Przesuń na podglądzie",
    };
    if (/\b(mal\w*|maleńk\w*|malutk\w*|small)\b/.test(f)) op.w = 0.26;
    else if (/\b(duz\w*|wielk\w*|big)\b/.test(f)) op.w = 0.65;
    if (w.durationMs) op.duration_ms = Math.min(120000, Math.max(200, w.durationMs));
    return done(
      ctx,
      text,
      [op],
      `Odręczne ${MARK_NAMES[shape]} (przeciągnij na podglądzie)`,
      w.at,
      w.durationMs,
    );
  }

  // Word decorations in captions: "zakreśl ATH", "zakreśl ATH kółkiem", "podkreśl linią spadki",
  // "dodaj 🔥 po ATH", "usuń kółko z ATH".
  if (decor) {
    const at: Anchor = { phrase: decor.phrase };
    if (anchorMs(at, ctx) === null) return { ok: false, reason: `Nie ma w rolce słów „${decor.phrase}”` };
    const n = decor.phrase.split(/\s+/).length;
    const name = DECOR_NAMES[decor.decor] ?? decor.decor;
    return done(
      ctx,
      text,
      [{ op: "caption", at, words: n, emph: null, decor: decor.decor }],
      `${decor.decor ? name : "Bez dekoracji"}: ${decor.phrase}`,
      at,
    );
  }

  // Remove: "usuń drugą plakietkę", "usuń ostatnią grafikę".
  if (/^(usun|skasuj|wywal|wyrzuc)\b/.test(f)) {
    const tpl = templateIn(f);
    if (tpl === null) return { ok: false, reason: "Nie wiem, co usunąć" };
    const g = pickTarget(ctx, tpl, nthIn(f));
    if (!g) return { ok: false, reason: tpl ? `Nie ma grafiki „${label(ctx, tpl)}”` : "Rolka nie ma grafik" };
    return done(
      ctx,
      text,
      [{ op: "remove_graphic", target: { id: g.id } }],
      `Usuń: ${label(ctx, g.template)}`,
      {
        ms: g.start_ms,
      },
    );
  }

  // Longer / shorter: "wydłuż tytuł o 2 s", "skróć ostatnią grafikę o 0,5 s".
  const longer = /^(wydluz|przedluz|skroc)\b.*?\bo\s+(\d+(?:[.,]\d+)?)\s*(?:s\b|sek)/.exec(f);
  if (longer) {
    const tpl = templateIn(f);
    const g = pickTarget(ctx, tpl || null, nthIn(f));
    if (!g) return { ok: false, reason: "Nie ma takiej grafiki" };
    const delta = Math.round(Number(longer[2].replace(",", ".")) * 1000) * (longer[1] === "skroc" ? -1 : 1);
    const dur = Math.max(300, g.end_ms - g.start_ms + delta);
    return done(
      ctx,
      text,
      [{ op: "edit_graphic", target: { id: g.id }, duration_ms: dur }],
      `${label(ctx, g.template)}: ${(dur / 1000).toFixed(1).replace(".", ",")} s`,
      { ms: g.start_ms },
    );
  }

  // Move: "przesuń kartę na 0:15", "przesuń plakietkę wyżej".
  if (/^(przesun|przenies)\b/.test(f)) {
    const tpl = templateIn(f);
    const g = pickTarget(ctx, tpl || null, nthIn(f));
    if (!g) return { ok: false, reason: "Nie ma takiej grafiki" };
    const step: Record<string, [number, number]> = {
      wyzej: [0, -0.08],
      nizej: [0, 0.08],
      "w lewo": [-0.1, 0],
      "w prawo": [0.1, 0],
    };
    for (const [word, [dx, dy]] of Object.entries(step))
      if (f.includes(word)) {
        const x = round3(Math.min(0.95, Math.max(0.05, g.x + dx)));
        const y = round3(Math.min(0.95, Math.max(0.05, g.y + dy)));
        return done(
          ctx,
          text,
          [{ op: "edit_graphic", target: { id: g.id }, x, y }],
          `${label(ctx, g.template)}: ${word}`,
          { ms: g.start_ms },
        );
      }
    const w = when(text, ctx);
    if (
      w.at.ms === Math.round(ctx.clockMs) &&
      !CLOCK.test(text) &&
      !/tutaj|tu\b|teraz/.test(f) &&
      !w.at.phrase
    )
      return { ok: false, reason: "Dokąd przesunąć? Podaj czas, np. „na 0:15”" };
    return done(
      ctx,
      text,
      [{ op: "edit_graphic", target: { id: g.id }, at: w.at }],
      `Przesuń: ${label(ctx, g.template)}`,
      w.at,
    );
  }

  // Emphasis: "podkreśl ATH", "wyróżnij »no więc«", "nie wyróżniaj bitcoin".
  const emph =
    /^(nie wyrozniaj|zdejmij wyroznienie z|podkresl|wyroznij|pogrub|zaznacz)\s+(?:slowo\s+|slowa\s+)?(.+)$/.exec(
      f,
    );
  if (emph) {
    const raw =
      quoted(text) ??
      text
        .split(/\s+/)
        .slice(text.split(/\s+/).length - emph[2].split(/\s+/).length)
        .join(" ");
    const phrase = raw.replace(/^(słowo|slowo|słowa|slowa)\s+/i, "").trim();
    const at: Anchor = { phrase };
    if (anchorMs(at, ctx) === null) return { ok: false, reason: `Nie ma w rolce słów „${phrase}”` };
    const on = !emph[1].startsWith("nie") && !emph[1].startsWith("zdejmij");
    return done(
      ctx,
      text,
      [{ op: "caption", at, words: phrase.split(/\s+/).length, emph: on }],
      `${on ? "Wyróżnij" : "Bez wyróżnienia"}: ${phrase}`,
      at,
    );
  }

  // Picture effects: "whip na cięciu", "przejście zoom w 0:14", "glitch tutaj", "mocny wstrząs na słowie krach".
  // A transition goes on the nearest cut (the core snaps it; no cut within 1.5 s = an error there).
  const fxWord = /\b(przejsci\w*|whip\w*|glitch\w*|zaklocen\w*|wstrzas\w*|trzesieni\w*|shake)\b/.exec(f);
  if (fxWord && !/\bdodaj\b.*\bgrafik/.test(f)) {
    const w = when(text, ctx);
    const kind = /glitch|zaklocen/.test(fxWord[1])
      ? "glitch"
      : /wstrzas|trzesien|shake/.test(fxWord[1])
        ? "shake"
        : /\b(zoom\w*|przybliz\w*|zbliz\w*)\b/.test(f)
          ? "zoom"
          : "whip";
    const op: AssistOp = { op: "fx", kind, at: w.at };
    if (kind === "whip" && /\bw prawo\b/.test(f)) op.direction = "right";
    if (/\b(mocn\w*|siln\w*|ostr\w*)\b/.test(f)) op.strength = 1.4;
    else if (/\b(delikatn\w*|lekk\w*|subteln\w*|slab\w*)\b/.test(f)) op.strength = 0.6;
    const names: Record<string, string> = {
      whip: "Przejście whip na cięciu",
      zoom: "Przejście zoom na cięciu",
      glitch: "Glitch",
      shake: "Wstrząs",
    };
    return done(ctx, text, [op], names[kind], w.at);
  }

  // Camera: "zoom na wykres przez 3 s", "przybliż o 30% gdy mówi o ATH", "powolny najazd na początku".
  if (/\b(zoom\w*|przybliz\w*|zblizeni\w*|najazd\w*|najedz\w*|powieksz\w*|punch)\b/.test(f)) {
    const w = when(text, ctx);
    const push = /\b(najazd|najedz|powol)/.test(f);
    let zoom: number | undefined;
    const pct = /(\d+(?:[.,]\d+)?)\s*%/.exec(f);
    const times = /(?:x\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*x\b)/.exec(f);
    if (pct) {
      const p = Number(pct[1].replace(",", "."));
      zoom = p > 100 ? p / 100 : 1 + p / 100;
    } else if (times) zoom = Number((times[1] ?? times[2]).replace(",", "."));
    if (zoom !== undefined) zoom = Math.min(2.5, Math.max(1.01, Math.round(zoom * 100) / 100));
    const target = /wykres/.test(f) ? "chart" : "speaker";
    const op: AssistOp = { op: "camera", kind: push ? "push" : "punch", at: w.at, target };
    if (zoom) op.zoom = zoom;
    if (w.durationMs) op.duration_ms = Math.min(15000, Math.max(400, w.durationMs));
    const what = `${push ? "Najazd" : "Zbliżenie"} na ${target === "chart" ? "wykres" : "prowadzącego"}${zoom ? ` ${Math.round(zoom * 100)}%` : ""}`;
    return done(ctx, text, [op], what, w.at, w.durationMs);
  }

  // Flash: "błysk na 0:12", "zielony błysk gdy mówi o ATH".
  if (/\b(blysk\w*|rozblysk\w*|flash)\b/.test(f) && !/\bdodaj\b.*\bgrafik/.test(f)) {
    const w = when(text, ctx);
    const color = colorIn(f) ?? "white";
    return done(ctx, text, [{ op: "fx", kind: "flash", at: w.at, color }], "Błysk", w.at);
  }

  // Illustrative TA (made-up candles, no prices): "wykres macd od dołu", "golden cross tutaj".
  const scene = sceneIn(f);
  if (scene) {
    const w = when(text, ctx);
    const op: AssistOp = { op: "add_graphic", template: "ta_scene", params: { scene }, at: w.at };
    if (w.durationMs) op.duration_ms = Math.min(120000, Math.max(200, w.durationMs));
    return done(ctx, text, [op], `Schemat AT (poglądowy): ${SCENE_SPECS[scene].name}`, w.at, w.durationMs);
  }
  // The Fear & Greed dial with a value from the words: "ekstremalnie niski fear and greed".
  {
    const w = when(text, ctx);
    const value = fearGreedIn(f, w.rest);
    if (value !== null) {
      const params = { value, label: "FEAR & GREED", date: "", source: false };
      const op: AssistOp = { op: "add_graphic", template: "fear_greed", params, at: w.at };
      if (w.durationMs) op.duration_ms = Math.min(120000, Math.max(200, w.durationMs));
      return done(ctx, text, [op], `Fear & Greed ${value} (poglądowo)`, w.at, w.durationMs);
    }
  }

  // Add a graphic: "dodaj linię wsparcia na 64k od 0:12", "pokaż cenę BTC 82 tysiące", "pieczątka UWAGA tutaj".
  const tpl = templateIn(f);
  if (tpl !== null) {
    if (tpl === "" || tpl === "ranking" || tpl === "tier_list")
      return {
        ok: false,
        reason: tpl
          ? "Ranking i tier listę ułożysz w inspektorze albo z AI"
          : "Jaką grafikę? Np. „dodaj liczbę +40%”",
      };
    const w = when(text, ctx);
    const params: Record<string, string | number | boolean> = {};
    const num = numberIn(w.rest);
    const coin = coinIn(w.rest);
    let what = label(ctx, tpl);
    if (tpl === "level_line") {
      const kind = /wsparci|support/.test(f) ? "support" : /\bcel|target/.test(f) ? "target" : "resistance";
      const name = { support: "WSPARCIE", target: "CEL", resistance: "OPÓR" }[kind];
      params.kind = kind;
      params.text = num ? `${name} ${num.short}` : name;
      if (/w prawo|z prawej|po prawej/.test(f)) params.side = "right";
    } else if (tpl === "price_card") {
      if (!num) return { ok: false, reason: "Jaka cena? Np. „pokaż cenę BTC 82 tysiące”" };
      const c = coin ?? { symbol: "BTC", name: "Bitcoin" };
      Object.assign(params, {
        symbol: c.symbol,
        name: c.name,
        price: num.long || num.short,
        change: "",
        change_label: "",
      });
    } else if (tpl === "big_number") {
      if (!num) return { ok: false, reason: "Jaka liczba? Np. „dodaj liczbę +40%”" };
      params.value = num.short;
      if (coin) params.label = coin.name;
      const color = colorIn(f);
      if (color) params.color = color;
    } else if (tpl === "coin_badge") {
      if (!coin) return { ok: false, reason: "Którego coina? Np. „dodaj plakietkę Solana”" };
      Object.assign(params, { symbol: coin.symbol, name: coin.name });
    } else if (tpl === "word_stamp") {
      const t = textAfter(w.rest, /pieczatk\w*|stempl\w*|akcent\w*/, text).toUpperCase();
      if (!t) return { ok: false, reason: "Jaki napis? Np. „pieczątka UWAGA”" };
      Object.assign(params, { text: t.slice(0, 16), ...stampStyle(t) });
    } else if (tpl === "callout") {
      params.text = (textAfter(w.rest, /strzalk\w*|callout/, text) || "TU").toUpperCase();
      for (const [word, dir] of [
        ["w gore", "up"],
        ["w dol", "down"],
        ["w lewo", "left"],
        ["w prawo", "right"],
      ])
        if (f.includes(word)) params.direction = dir;
    } else if (tpl === "hook_title") {
      const t = textAfter(w.rest, /tytul\w*|hook\w*|naglowek\w*/, text);
      if (!t) return { ok: false, reason: "Jaki tytuł? Np. „tytuł »Nikt wam tego nie powie«”" };
      params.text = t;
    } else if (tpl === "lower_third") {
      params.title =
        textAfter(w.rest, /pas\w* z podpisem|podpis\w*|wezwani\w*|cta/, text) || "Obserwuj po więcej";
      params.subtitle = "";
    } else if (tpl === "counter") {
      if (!num) return { ok: false, reason: "Jaka liczba? Np. „licznik 82 000 $”" };
      params.value = num.money && num.long ? num.long : num.short;
      if (coin) params.label = coin.name;
      const color = colorIn(f);
      if (color) params.color = color;
    } else if (tpl === "pictograms") {
      const ratio = /(\d+)\s*(?:na|z|\/)\s*(\d+)/.exec(w.rest);
      if (!ratio) return { ok: false, reason: "Ile na ile? Np. „piktogramy 1 na 10 osób”" };
      const [filled, total] = [Number(ratio[1]), Number(ratio[2])];
      if (total < 2 || total > 50 || filled > total)
        return { ok: false, reason: "Piktogramy: od 2 do 50 ikon" };
      const after = w.rest
        .slice(ratio.index + ratio[0].length)
        .replace(/^\s*(ikon\w*|piktogram\w*)/i, "")
        .trim();
      const icon = /monet|coin|krypto/.test(f)
        ? "coin"
        : /dom|mieszka/.test(f)
          ? "home"
          : /portfel|portfeli/.test(f)
            ? "wallet"
            : "person";
      Object.assign(params, {
        text: `*${filled} na ${total}*${after ? ` ${after}` : ""}`,
        filled,
        total,
        icon,
      });
      params.cols = total <= 10 ? 5 : total <= 30 ? 6 : 10;
    } else if (tpl === "breaking") {
      const head = textAfter(
        w.rest,
        /breaking\s*news|breaking|pasek\s+piln\w*|piln\w*|z ostatniej chwili/,
        text,
      );
      if (!head) return { ok: false, reason: "Jaki nagłówek? Np. „breaking news »Bitcoin powyżej 100k«”" };
      params.text = head;
    } else if (tpl === "flash") {
      return done(
        ctx,
        text,
        [{ op: "fx", kind: "flash", at: w.at, color: colorIn(f) ?? "white" }],
        "Błysk",
        w.at,
      );
    }
    const op: AssistOp = { op: "add_graphic", template: tpl, params, at: w.at };
    if (w.durationMs) op.duration_ms = Math.min(120000, Math.max(200, w.durationMs));
    if (tpl === "progress_bar") op.at = { edge: "start" };
    const main = params.text ?? params.value ?? params.price ?? params.symbol ?? params.title;
    if (main) what += ` ${main}`;
    return done(ctx, text, [op], what, op.at as Anchor, w.durationMs);
  }
  return { ok: false, reason: "" };
}
