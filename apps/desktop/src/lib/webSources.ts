/**
 * Public web sources queried straight from the browser (both send CORS headers, no keys).
 * Only the search text leaves the machine.
 */

export interface IconHit {
  id: string; // prefix:name
  label: string;
  license: string;
}

export interface Coin {
  id: string;
  name: string;
  symbol: string;
  rank: number | null;
  thumb: string;
  large: string;
}

const COLOR_SETS = "noto,fluent-emoji-flat,twemoji,openmoji";
const LINE_SETS = "ph,tabler,lucide,mdi,material-symbols";

// Iconify search is English; common Polish words are translated first.
const PL_EN: Record<string, string> = {
  rakieta: "rocket",
  pieniadze: "money",
  pieniądze: "money",
  kasa: "money",
  wykres: "chart",
  strzalka: "arrow",
  strzałka: "arrow",
  ogien: "fire",
  ogień: "fire",
  uwaga: "warning",
  telefon: "phone",
  dolar: "dollar",
  zloto: "gold",
  złoto: "gold",
  byk: "bull",
  niedzwiedz: "bear",
  niedźwiedź: "bear",
  ksiezyc: "moon",
  księżyc: "moon",
  cel: "target",
  zegar: "clock",
  klodka: "lock",
  kłódka: "lock",
  gwiazda: "star",
  serce: "heart",
  ok: "check",
  krzyzyk: "cross",
  krzyżyk: "cross",
  pytanie: "question",
  wykrzyknik: "exclamation",
  lupa: "search",
  kalendarz: "calendar",
  prezent: "gift",
  puchar: "trophy",
  korona: "crown",
  diament: "gem",
  moneta: "coin",
  portfel: "wallet",
  kciuk: "thumbs up",
  oczy: "eyes",
  mozg: "brain",
  mózg: "brain",
  bomba: "bomb",
  blyskawica: "lightning",
  błyskawica: "lightning",
  wzrost: "chart increasing",
  spadek: "chart decreasing",
  gora: "up",
  góra: "up",
  dol: "down",
  dół: "down",
  bank: "bank",
  wiadomosc: "message",
  wiadomość: "message",
  dzwonek: "bell",
  glosnik: "speaker",
  głośnik: "speaker",
  mikrofon: "microphone",
  kamera: "camera",
  komputer: "computer",
  swiat: "globe",
  świat: "globe",
  ludzie: "people",
  czlowiek: "person",
  człowiek: "person",
  smiech: "laugh",
  śmiech: "laugh",
  szok: "shocked",
  smutek: "sad",
  radosc: "happy",
  radość: "happy",
};

export function translateQuery(q: string): string {
  const key = q.trim().toLowerCase();
  return PL_EN[key] ?? key;
}

type IconifySearch = {
  icons: string[];
  collections: Record<string, { name: string; license?: { title?: string; spdx?: string } }>;
};

export async function searchIcons(q: string, style: "color" | "line"): Promise<{ icons: IconHit[] }> {
  const qs = new URLSearchParams({
    query: translateQuery(q),
    limit: "96",
    prefixes: style === "color" ? COLOR_SETS : LINE_SETS,
  });
  const res = await fetch(`https://api.iconify.design/search?${qs}`);
  if (!res.ok) throw new Error(`Iconify: ${res.status}`);
  const data = (await res.json()) as IconifySearch;
  return {
    icons: data.icons.map((id) => {
      const prefix = id.split(":")[0];
      const lic = data.collections[prefix]?.license;
      return { id, label: id.split(":")[1].replaceAll("-", " "), license: lic?.spdx || lic?.title || "" };
    }),
  };
}

export function iconUrl(id: string, style: "color" | "line"): string {
  const [prefix, name] = id.split(":");
  const base = `https://api.iconify.design/${prefix}/${name}.svg?height=512`;
  return style === "line" ? `${base}&color=%23ffffff` : base;
}

type GeckoSearch = {
  coins: {
    id: string;
    name: string;
    symbol: string;
    market_cap_rank: number | null;
    thumb: string;
    large: string;
  }[];
};

export async function searchCoins(q: string): Promise<Coin[]> {
  const res = await fetch(`https://api.coingecko.com/api/v3/search?query=${encodeURIComponent(q)}`);
  if (res.status === 429) throw new Error("CoinGecko: za dużo zapytań, spróbuj za minutę");
  if (!res.ok) throw new Error(`CoinGecko: ${res.status}`);
  const data = (await res.json()) as GeckoSearch;
  return data.coins.slice(0, 12).map((c) => ({
    id: c.id,
    name: c.name,
    symbol: c.symbol,
    rank: c.market_cap_rank,
    thumb: c.thumb,
    large: c.large,
  }));
}
