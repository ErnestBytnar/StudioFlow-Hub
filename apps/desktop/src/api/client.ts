import type { components } from "./schema";

export type Reel = components["schemas"]["ReelOut"];
export type ReelSpec = components["schemas"]["ReelSpec-Output"];
export type CaptionStyle = components["schemas"]["CaptionStyle-Output"];
export type CaptionChunk = components["schemas"]["CaptionChunk-Output"];
export type Region = components["schemas"]["Region"];
export type Job = components["schemas"]["JobOut"];
export type Format = components["schemas"]["FormatOut"];
export type FormatIn = components["schemas"]["FormatIn"];
export type ReelCreate = components["schemas"]["ReelCreate"];
export type ReelPatch = components["schemas"]["ReelPatch"];
export type AppSettings = components["schemas"]["AppSettings-Output"];
export type SystemInfo = components["schemas"]["SystemOut"];
export type Storage = components["schemas"]["StorageOut"];
export type Asset = components["schemas"]["AssetOut"];
export type AssetJob = components["schemas"]["AssetJobOut"];
type AssetImportFull = components["schemas"]["AssetImportIn"];
export type AssetImport = Pick<AssetImportFull, "url" | "name"> & Partial<AssetImportFull>;
type ChartFull = components["schemas"]["ChartIn"];
export type ChartIn = Pick<ChartFull, "coin_id" | "name" | "symbol"> & Partial<ChartFull>;
type MarketFull = components["schemas"]["MarketIn"];
export type MarketIn = Pick<MarketFull, "symbol" | "end"> & Partial<MarketFull>;
export type StockSearchIn = Pick<components["schemas"]["StockSearchIn"], "query"> &
  Partial<components["schemas"]["StockSearchIn"]>;
export type StockPickIn = components["schemas"]["StockPickIn"];
/** One search result of broll.search@1 (plugin sf.stock). */
export interface StockHit {
  provider: "pexels" | "pixabay";
  id: string;
  kind: "video" | "photo";
  title: string;
  thumb: string;
  width: number;
  height: number;
  duration_ms: number;
  author: string;
  author_url: string;
  page_url: string;
  file: { url: string; width: number; height: number };
  license: string;
}
export interface StockResult {
  query: string;
  kind: "video" | "photo";
  results: StockHit[];
  status: Record<string, string>;
}
export type GraphicItem = components["schemas"]["GraphicItem-Output"];
export type CameraMove = components["schemas"]["CameraMove-Output"];
export type FxItem = components["schemas"]["FxItem-Output"];
export type Effect = components["schemas"]["EffectOut"];
export type SuggestIn = Partial<components["schemas"]["SuggestIn"]>;
export type ChangeSet = components["schemas"]["ChangeOut"];
export type AssistIn = Pick<components["schemas"]["AssistIn"], "text"> &
  Partial<components["schemas"]["AssistIn"]>;
/** ReelOps@1 as the assistant builds it (the core validates every op). */
export type ChangeIn = {
  title: string;
  source: "parser" | "ai" | "director" | "manual";
  ops: { version: 1; ops: { op: string }[]; summary?: string };
};
export type GraphicDefaults = components["schemas"]["GraphicDefaults-Output"];
export type AssetRole = "main" | "thumb" | "base" | "reveal" | "data";
export type Brand = components["schemas"]["Brand-Output"];
export type AiStatus = components["schemas"]["AiStatus"];
export type AiCost = components["schemas"]["AiCost"];
export type Radar = components["schemas"]["RadarOut"];
export type RadarMoment = components["schemas"]["RadarMoment"];
export type RadarCreate = components["schemas"]["RadarCreate"];
export type RadarOptions = components["schemas"]["RadarOptions-Input"];
export type MomentAction = "accept" | "reject" | "restore";

const TOKEN_KEY = "sf.token";

const hash = new URLSearchParams(window.location.hash.slice(1));

function readToken(): string {
  const fromHash = hash.get("token");
  if (fromHash) {
    sessionStorage.setItem(TOKEN_KEY, fromHash);
    history.replaceState(null, "", window.location.pathname);
  }
  return sessionStorage.getItem(TOKEN_KEY) ?? "";
}

export const token = readToken();
/** Deep link: #reel=<id> opens that reel. */
export const initialReelId = hash.get("reel");
/** Deep link: #radar=<id> opens that radar. */
export const initialRadarId = hash.get("radar");
/** Deep link: #view=graphics opens that view. */
export const initialView = hash.get("view");

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const raw = body instanceof Blob;
  const res = await fetch(path, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body && !raw ? { "Content-Type": "application/json" } : {}),
    },
    body: raw ? body : body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("json") ? res.json() : res.text()) as Promise<T>;
}

export const api = {
  system: () => request<SystemInfo>("GET", "/api/system"),
  refreshResolve: () => request("POST", "/api/resolve/refresh"),
  settings: () => request<AppSettings>("GET", "/api/settings"),
  saveSettings: (s: AppSettings) => request<AppSettings>("PUT", "/api/settings", s),
  storage: () => request<Storage>("GET", "/api/storage"),
  ai: () => request<AiStatus>("GET", "/api/ai"),
  setSecret: (name: string, value: string) => request<AiStatus>("PUT", `/api/ai/secrets/${name}`, { value }),
  deleteSecret: (name: string) => request<AiStatus>("DELETE", `/api/ai/secrets/${name}`),
  testAi: () => request<Job>("POST", "/api/ai/test"),
  radars: () => request<Radar[]>("GET", "/api/radars"),
  radar: (id: string) => request<Radar>("GET", `/api/radars/${id}`),
  createRadar: (r: RadarCreate) => request<Radar>("POST", "/api/radars", r),
  rankRadar: (id: string, p: { confirm_cost: boolean; again: boolean }) =>
    request<Radar>("POST", `/api/radars/${id}/rank`, p),
  retryRadar: (id: string) => request<Radar>("POST", `/api/radars/${id}/retry`),
  cancelRadarRetry: (id: string) => request<Radar>("DELETE", `/api/radars/${id}/ai-retry`),
  momentAction: (id: string, momentId: string, action: MomentAction) =>
    request<Radar>("POST", `/api/radars/${id}/moments/${momentId}/${action}`),
  deleteRadar: (id: string) => request("DELETE", `/api/radars/${id}`),
  cleanup: (everything: boolean) => request<Job>("POST", "/api/storage/cleanup", { everything }),
  jobs: () => request<Job[]>("GET", "/api/jobs?limit=50"),
  cancelJob: (id: string) => request("POST", `/api/jobs/${id}/cancel`),
  jobLog: (id: string) => request<string>("GET", `/api/jobs/${id}/log`),
  formats: () => request<Format[]>("GET", "/api/formats"),
  createFormat: (f: FormatIn) => request<Format>("POST", "/api/formats", f),
  updateFormat: (id: string, f: FormatIn) => request<Format>("PUT", `/api/formats/${id}`, f),
  deleteFormat: (id: string) => request("DELETE", `/api/formats/${id}`),
  reels: () => request<Reel[]>("GET", "/api/reels"),
  createReel: (r: ReelCreate) => request<Reel>("POST", "/api/reels", r),
  patchReel: (id: string, p: ReelPatch) => request<Reel>("PATCH", `/api/reels/${id}`, p),
  deleteReel: (id: string) => request("DELETE", `/api/reels/${id}`),
  prepareReel: (id: string) => request<Reel>("POST", `/api/reels/${id}/prepare`),
  relayout: (id: string) => request<Job>("POST", `/api/reels/${id}/relayout`),
  roughCut: (id: string, maxPauseMs = 220) =>
    request<Job>("POST", `/api/reels/${id}/roughcut`, { max_pause_ms: maxPauseMs }),
  clearRoughCut: (id: string) => request<Reel>("DELETE", `/api/reels/${id}/roughcut`),
  restoreCut: (id: string, startMs: number, endMs: number) =>
    request<Reel>("POST", `/api/reels/${id}/roughcut/restore`, { start_ms: startMs, end_ms: endMs }),
  render: (id: string, target: "express" | "resolve") =>
    request<Job>("POST", `/api/reels/${id}/render`, { target }),
  reveal: (id: string) => request("POST", `/api/reels/${id}/reveal`),
  suggestGraphics: (id: string, body?: SuggestIn) =>
    request<Job>("POST", `/api/reels/${id}/suggest-graphics`, body),
  effects: () => request<Effect[]>("GET", "/api/effects"),
  applyChange: (id: string, body: ChangeIn) => request<Reel>("POST", `/api/reels/${id}/changes`, body),
  approveChange: (id: string, change: string) =>
    request<Reel>("POST", `/api/reels/${id}/changes/${change}/approve`),
  rejectChange: (id: string, change: string) =>
    request<Reel>("POST", `/api/reels/${id}/changes/${change}/reject`),
  undoChange: (id: string) => request<Reel>("POST", `/api/reels/${id}/changes/undo`),
  assistEstimate: (id: string, body: AssistIn) =>
    request<AiCost>("POST", `/api/reels/${id}/assist/estimate`, body),
  assist: (id: string, body: AssistIn) => request<Job>("POST", `/api/reels/${id}/assist`, body),
  job: (id: string) => request<Job>("GET", `/api/jobs/${id}`),
  assets: (p: { client?: string; q?: string; kind?: string } = {}) => {
    const qs = new URLSearchParams(
      Object.entries(p).filter(([, v]) => v !== undefined && v !== "") as [string, string][],
    );
    return request<Asset[]>("GET", `/api/assets?${qs}`);
  },
  importAsset: (a: AssetImport) => request<AssetJob>("POST", "/api/assets/import", a),
  uploadAsset: (file: File, client = "") =>
    request<AssetJob>("POST", `/api/assets/upload?${new URLSearchParams({ name: file.name, client })}`, file),
  chartAsset: (c: ChartIn) => request<AssetJob>("POST", "/api/assets/chart", c),
  marketAsset: (m: MarketIn) => request<AssetJob>("POST", "/api/assets/market", m),
  stockSearch: (s: StockSearchIn) => request<Job>("POST", "/api/stock/search", s),
  stockPick: (p: StockPickIn) => request<AssetJob>("POST", "/api/stock/pick", p),
  cutoutAsset: (id: string) => request<AssetJob>("POST", `/api/assets/${id}/cutout`),
  patchAsset: (id: string, p: { name?: string; client?: string; tags?: string }) =>
    request<Asset>("PATCH", `/api/assets/${id}`, p),
  deleteAsset: (id: string) => request("DELETE", `/api/assets/${id}`),
};

export function assetUrl(id: string, role: AssetRole = "main"): string {
  return `/api/assets/${id}/files/${role}?token=${encodeURIComponent(token)}`;
}

export function fileUrl(reelId: string, kind: "frame" | "source" | "output", bust = ""): string {
  return `/api/reels/${reelId}/files/${kind}?token=${encodeURIComponent(token)}${bust ? `&v=${bust}` : ""}`;
}
