import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useVirtualizer } from "@tanstack/react-virtual";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  type Asset,
  type AssetJob,
  api,
  assetUrl,
  type ChartIn,
  type MarketIn,
  type StockHit,
  type StockResult,
} from "../api/client";
import { t } from "../i18n";
import { formatMs } from "../lib/time";
import { type Coin, iconUrl, searchCoins, searchIcons } from "../lib/webSources";

const KINDS = ["all", "icon", "logo", "chart", "image", "video"] as const;
const CELL = 132;
const CHECKER =
  "bg-[conic-gradient(#1f2430_25%,#151922_0_50%,#1f2430_0_75%,#151922_0)] bg-[length:16px_16px]";

function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return v;
}

/** Graphics library: browse/search assets and add new ones from the web or from files. */
export function Library({
  onPick,
  client: fixedClient,
  recordedAt,
  recordedKind,
  stockQuery,
}: {
  onPick?: (a: Asset) => void;
  /** Open on b-roll search with this phrase (a director proposal waiting for its clip). */
  stockQuery?: string;
  client?: string;
  /** ISO time of the playhead in the recording (the candles end there). */
  recordedAt?: string;
  recordedKind?: string;
}) {
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<(typeof KINDS)[number]>("all");
  const [client, setClient] = useState(fixedClient ?? "");
  const query = useDebounced(q);
  const { data: assets = [] } = useQuery({
    queryKey: ["assets", { client, q: query, kind }],
    queryFn: () =>
      api.assets({ client: client || undefined, q: query, kind: kind === "all" ? undefined : kind }),
  });
  const { data: formats = [] } = useQuery({ queryKey: ["formats"], queryFn: api.formats });
  const clients = useMemo(() => [...new Set(formats.map((f) => f.client))].sort(), [formats]);

  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      <AddPanel
        client={client}
        onPick={onPick}
        recordedAt={recordedAt}
        recordedKind={recordedKind}
        stockQuery={stockQuery}
      />
      <div className="flex flex-wrap items-center gap-2">
        <input
          className="field min-w-0 flex-1"
          placeholder={t("library.search")}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select className="field" value={client} onChange={(e) => setClient(e.target.value)}>
          <option value="">{t("library.allClients")}</option>
          {clients.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <div className="flex gap-1">
          {KINDS.map((k) => (
            <button
              key={k}
              type="button"
              className={`btn px-2 py-1 text-xs ${kind === k ? "bg-bg-3 text-hi" : "text-mid"}`}
              onClick={() => setKind(k)}
            >
              {t(`library.kinds.${k}`)}
            </button>
          ))}
        </div>
      </div>
      {onPick && <p className="text-xs text-mid">{t("editor.pickHint")}</p>}
      {assets.length === 0 ? (
        <p className="text-lo">{t("library.empty")}</p>
      ) : (
        <AssetGrid assets={assets} onPick={onPick} />
      )}
    </div>
  );
}

function AssetGrid({ assets, onPick }: { assets: Asset[]; onPick?: (a: Asset) => void }) {
  const qc = useQueryClient();
  const parent = useRef<HTMLDivElement>(null);
  const [cols, setCols] = useState(4);
  useEffect(() => {
    const el = parent.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setCols(Math.max(1, Math.floor(el.clientWidth / CELL))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const rows = Math.ceil(assets.length / cols);
  const virt = useVirtualizer({
    count: rows,
    getScrollElement: () => parent.current,
    estimateSize: () => CELL + 28,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.deleteAsset(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["assets"] }),
  });
  const [cutMsg, setCutMsg] = useState("");
  const cutout = useMutation({
    mutationFn: (id: string) => api.cutoutAsset(id),
    onMutate: () => setCutMsg(t("library.cutoutRunning")),
    onSuccess: (r) => {
      setCutMsg(r.asset ? t("library.cutoutExists") : t("library.cutoutRunning"));
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (e: Error) => setCutMsg(e.message),
  });
  return (
    <div ref={parent} className="min-h-0 flex-1 overflow-auto">
      {cutMsg && <p className="mb-1 text-xs text-mid">{cutMsg}</p>}
      <div className="relative w-full" style={{ height: virt.getTotalSize() }}>
        {virt.getVirtualItems().map((row) => (
          <div
            key={row.key}
            className="absolute left-0 flex w-full gap-2"
            style={{ top: row.start, height: row.size }}
          >
            {assets.slice(row.index * cols, row.index * cols + cols).map((a) => (
              <div key={a.id} className="group relative flex flex-col" style={{ width: CELL - 8 }}>
                <button
                  type="button"
                  title={`${a.name}${a.source.license ? `\n${t("library.license", { license: String(a.source.license) })}` : ""}${a.source.author ? `\n${t("library.author", { author: String(a.source.author) })}` : ""}`}
                  className={`flex h-[124px] items-center justify-center rounded border border-line p-2 ${CHECKER} ${onPick ? "hover:border-accent" : ""}`}
                  onClick={() => onPick?.(a)}
                >
                  <img
                    src={assetUrl(a.id, "thumb")}
                    alt={a.name}
                    loading="lazy"
                    className="max-h-full max-w-full object-contain"
                  />
                  {a.kind === "video" && (
                    <span className="absolute bottom-6 left-1 rounded bg-bg-0/80 px-1 text-[10px] text-hi">
                      ▶ {formatMs(Number(a.source.duration_ms ?? 0), false)}
                    </span>
                  )}
                </button>
                <span className="truncate text-xs text-mid" title={a.name}>
                  {a.name}
                </span>
                {!onPick && (
                  <button
                    type="button"
                    title={t("library.delete")}
                    className="absolute top-1 right-1 hidden rounded bg-bg-0/80 px-1 text-lo group-hover:block hover:text-err"
                    onClick={() =>
                      confirm(t("library.confirmDelete", { name: a.name })) && remove.mutate(a.id)
                    }
                  >
                    ×
                  </button>
                )}
                {!onPick && a.kind === "image" && !String(a.source.key ?? "").startsWith("cutout:") && (
                  <button
                    type="button"
                    title={t("library.cutout")}
                    className="absolute top-1 left-1 hidden rounded bg-bg-0/80 px-1 text-lo group-hover:block hover:text-hi"
                    onClick={() => cutout.mutate(a.id)}
                  >
                    ✂
                  </button>
                )}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

type Tab = "icons" | "coin" | "chart" | "stock" | "file";

function AddPanel({
  client,
  onPick,
  recordedAt,
  recordedKind,
  stockQuery,
}: {
  client: string;
  onPick?: (a: Asset) => void;
  recordedAt?: string;
  recordedKind?: string;
  stockQuery?: string;
}) {
  const [tab, setTab] = useState<Tab | null>(stockQuery !== undefined ? "stock" : null);
  const [msg, setMsg] = useState("");
  const done = (res: AssetJob) => {
    if (res.asset && onPick) onPick(res.asset);
    setMsg(res.asset ? "" : t("library.adding"));
  };
  const fail = (e: Error) => setMsg(e.message);
  return (
    <section className="rounded border border-line bg-bg-1 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="label mr-2">{t("library.add")}</span>
        {(["icons", "coin", "chart", "stock", "file"] as const).map((k) => (
          <button
            key={k}
            type="button"
            className={`btn px-2 py-1 text-xs ${tab === k ? "bg-bg-3 text-hi" : ""}`}
            onClick={() => {
              setTab(tab === k ? null : k);
              setMsg("");
            }}
          >
            {t(`library.tabs.${k}`)}
          </button>
        ))}
      </div>
      {tab === "icons" && <IconSearch client={client} onDone={done} onError={fail} />}
      {tab === "coin" && (
        <CoinSearch
          onCoin={(c) =>
            api
              .importAsset({
                url: c.large,
                name: `${c.name} (${c.symbol.toUpperCase()})`,
                kind: "logo",
                provider: "coingecko",
                key: `coin:${c.id}`,
                license: "logo projektu (znak towarowy)",
                tags: `${c.symbol} ${c.id} logo`,
                client,
              })
              .then(done, fail)
          }
        />
      )}
      {tab === "chart" && (
        <ChartForm
          client={client}
          onDone={done}
          onError={fail}
          recordedAt={recordedAt}
          recordedKind={recordedKind}
        />
      )}
      {tab === "stock" && <StockSearch client={client} onDone={done} onError={fail} initial={stockQuery} />}
      {tab === "file" && <FileImport client={client} onDone={done} onError={fail} />}
      {tab && <p className="mt-2 text-xs text-lo">{t("library.rights")}</p>}
      {msg && <p className="mt-1 text-xs text-accent">{msg}</p>}
    </section>
  );
}

/** The library file a job creates, once it is done (found by its key); null if the job failed. */
async function assetWhenDone(jobId: string, key: string, kind: string): Promise<Asset | null> {
  for (let i = 0; i < 600; i++) {
    const j = await api.job(jobId);
    if (j.status === "done") {
      const list = await api.assets({ kind });
      return list.find((a) => a.source.key === key) ?? null;
    }
    if (j.status === "failed" || j.status === "cancelled")
      throw new Error(String(j.error?.message ?? j.message));
    await new Promise((r) => setTimeout(r, 700));
  }
  return null;
}

type Done = { client: string; onDone: (r: AssetJob) => void; onError: (e: Error) => void };

function IconSearch({ client, onDone, onError }: Done) {
  const [q, setQ] = useState("");
  const [style, setStyle] = useState<"color" | "line">("color");
  const query = useDebounced(q.trim(), 350);
  const { data, isFetching } = useQuery({
    queryKey: ["iconify", query, style],
    queryFn: () => searchIcons(query, style),
    enabled: query.length >= 2,
    staleTime: 3_600_000,
  });
  return (
    <div className="mt-3 space-y-2">
      <div className="flex gap-2">
        <input
          className="field min-w-0 flex-1"
          placeholder={t("library.iconQuery")}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="field"
          value={style}
          onChange={(e) => setStyle(e.target.value as "color" | "line")}
        >
          <option value="color">{t("library.iconStyle.color")}</option>
          <option value="line">{t("library.iconStyle.line")}</option>
        </select>
      </div>
      {query.length >= 2 && !isFetching && data?.icons.length === 0 && (
        <p className="text-xs text-lo">{t("library.noResults")}</p>
      )}
      <div className="flex max-h-48 flex-wrap gap-1 overflow-auto">
        {data?.icons.map((icon) => (
          <button
            key={icon.id}
            type="button"
            title={`${icon.id} · ${icon.license}`}
            className="rounded border border-transparent p-1 hover:border-accent"
            onClick={() =>
              api
                .importAsset({
                  url: iconUrl(icon.id, style),
                  name: icon.label,
                  kind: "icon",
                  provider: "iconify",
                  license: icon.license,
                  key: `icon:${icon.id}${style === "line" ? "#white" : ""}`,
                  tags: `${q} ${icon.id}`,
                  client,
                })
                .then(onDone, onError)
            }
          >
            <img src={iconUrl(icon.id, style)} alt={icon.id} className="size-10" loading="lazy" />
          </button>
        ))}
      </div>
    </div>
  );
}

/** B-roll from Pexels and Pixabay (plugin sf.stock, the user's free API keys). Searching is a job
 * (the keys stay in the core); a picked result is downloaded once into the library. */
function StockSearch({ client, onDone, onError, initial }: Done & { initial?: string }) {
  const [q, setQ] = useState(initial ?? "");
  const [kind, setKind] = useState<"video" | "photo">("video");
  const [orientation, setOrientation] = useState<"" | "vertical" | "horizontal">("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [page, setPage] = useState(1);
  /** Results of every page loaded so far (the next page is appended). */
  const [hits, setHits] = useState<StockHit[]>([]);
  const search = useMutation({
    mutationFn: (pg: number) => api.stockSearch({ query: q.trim(), kind, orientation, page: pg }),
    onSuccess: (j, pg) => {
      setPage(pg);
      setJobId(j.id);
    },
    onError: (e: Error) => onError(e),
  });
  // A proposal's phrase is searched right away.
  const started = useRef(false);
  useEffect(() => {
    if (initial && !started.current) {
      started.current = true;
      search.mutate(1);
    }
  }, [initial, search]);
  const { data: job } = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.job(jobId as string),
    enabled: !!jobId,
    refetchInterval: (query) =>
      ["done", "failed", "cancelled"].includes(query.state.data?.status ?? "") ? false : 500,
  });
  const res =
    (job?.status === "done" ? (job.result as { steps?: { search?: StockResult } })?.steps?.search : null) ??
    null;
  const busy =
    search.isPending || (!!jobId && !!job && !["done", "failed", "cancelled"].includes(job.status));
  const merged = useRef<string | null>(null);
  useEffect(() => {
    if (!res || !jobId || merged.current === jobId) return;
    merged.current = jobId;
    setHits((prev) => {
      const base = page === 1 ? [] : prev;
      const seen = new Set(base.map((h) => `${h.provider}:${h.id}`));
      return [...base, ...res.results.filter((h) => !seen.has(`${h.provider}:${h.id}`))];
    });
  }, [res, jobId, page]);
  // Another page is worth asking for while a page still came back full enough.
  const more = !!res && res.results.length >= 10 && page < 10;
  const pick = (h: StockHit) => {
    setPicked((s) => new Set(s).add(`${h.provider}:${h.id}`));
    api
      .stockPick({
        provider: h.provider,
        id: h.id,
        kind: h.kind,
        file_url: h.file.url,
        name: (h.title || `${h.provider} ${h.id}`).slice(0, 300),
        page_url: h.page_url,
        author: h.author,
        license: h.license,
        client,
        tags: `${res?.query ?? q} ${h.title}`.slice(0, 300),
      })
      .then(async (r) => {
        onDone(r);
        if (r.asset || !r.job) return;
        // Downloading: hand the new library file to the picker when it is ready.
        const asset = await assetWhenDone(
          r.job.id,
          `${h.provider}:${h.id}:${h.kind}`,
          h.kind === "video" ? "video" : "image",
        );
        if (asset) onDone({ asset, job: null });
      })
      .catch(onError);
  };
  const missingKeys = res && Object.values(res.status).every((v) => v !== "ok");
  return (
    <div className="mt-3 space-y-2">
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (q.trim()) search.mutate(1);
        }}
      >
        <input
          className="field min-w-0 flex-1"
          placeholder={t("library.stock.query")}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select className="field" value={kind} onChange={(e) => setKind(e.target.value as "video" | "photo")}>
          <option value="video">{t("library.stock.video")}</option>
          <option value="photo">{t("library.stock.photo")}</option>
        </select>
        <select
          className="field"
          value={orientation}
          onChange={(e) => setOrientation(e.target.value as "" | "vertical" | "horizontal")}
        >
          <option value="">{t("library.stock.anyShape")}</option>
          <option value="vertical">{t("library.stock.vertical")}</option>
          <option value="horizontal">{t("library.stock.horizontal")}</option>
        </select>
        <button type="submit" className="btn" disabled={busy || !q.trim()}>
          {busy ? t("library.stock.searching") : t("library.stock.search")}
        </button>
      </form>
      {job?.status === "failed" && (
        <p className="text-xs text-err">{String(job.error?.message ?? job.message)}</p>
      )}
      {res && !missingKeys && (
        <p className="text-xs text-lo">
          {Object.entries(res.status)
            .filter(([, v]) => v !== "ok")
            .map(([p, v]) =>
              t(v === "no_key" ? "library.stock.noKey" : "library.stock.failed", { provider: p, error: v }),
            )
            .join(" ")}
        </p>
      )}
      {res && page === 1 && res.results.length === 0 && (
        <p className="text-xs text-lo">{t("library.noResults")}</p>
      )}
      <div className="grid max-h-72 grid-cols-4 gap-1 overflow-auto">
        {hits.map((h) => {
          const key = `${h.provider}:${h.id}`;
          return (
            <button
              key={key}
              type="button"
              title={`${h.title}\n${t("library.stock.by", { author: h.author, provider: h.provider })} · ${h.license}`}
              className={`relative overflow-hidden rounded border ${picked.has(key) ? "border-ok" : "border-transparent hover:border-accent"}`}
              onClick={() => pick(h)}
            >
              <img src={h.thumb} alt={h.title} loading="lazy" className="aspect-video w-full object-cover" />
              {h.kind === "video" && (
                <span className="absolute bottom-0.5 left-0.5 rounded bg-bg-0/80 px-1 text-[10px] text-hi">
                  ▶ {formatMs(h.duration_ms, false)}
                </span>
              )}
              <span className="absolute right-0.5 bottom-0.5 rounded bg-bg-0/80 px-1 text-[10px] text-mid">
                {h.provider === "pexels" ? "Pexels" : "Pixabay"}
              </span>
            </button>
          );
        })}
      </div>
      {more && (
        <button
          type="button"
          className="btn w-full text-xs"
          disabled={busy}
          onClick={() => search.mutate(page + 1)}
        >
          {busy ? t("library.stock.searching") : t("library.stock.more")}
        </button>
      )}
      <p className="text-xs text-lo">
        {t("library.stock.credit")}{" "}
        <a className="underline" href="https://www.pexels.com" target="_blank" rel="noreferrer">
          Pexels
        </a>{" "}
        ·{" "}
        <a className="underline" href="https://pixabay.com" target="_blank" rel="noreferrer">
          Pixabay
        </a>
        . {t("library.stock.rights")}
      </p>
    </div>
  );
}

function CoinSearch({ onCoin, selected }: { onCoin: (c: Coin) => void; selected?: string }) {
  const [q, setQ] = useState("");
  const query = useDebounced(q.trim(), 400);
  const { data = [], isFetching } = useQuery({
    queryKey: ["coins", query],
    queryFn: () => searchCoins(query),
    enabled: query.length >= 2,
    staleTime: 3_600_000,
  });
  return (
    <div className="mt-3 space-y-1">
      <input
        className="field w-full"
        placeholder={t("library.coinQuery")}
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      {query.length >= 2 && !isFetching && data.length === 0 && (
        <p className="text-xs text-lo">{t("library.noResults")}</p>
      )}
      <div className="max-h-48 overflow-auto">
        {data.map((c) => (
          <button
            key={c.id}
            type="button"
            className={`flex w-full items-center gap-2 rounded px-2 py-1 text-left hover:bg-bg-2 ${selected === c.id ? "bg-bg-3" : ""}`}
            onClick={() => onCoin(c)}
          >
            <img src={c.thumb} alt="" className="size-5" />
            <span>{c.name}</span>
            <span className="text-lo">{c.symbol.toUpperCase()}</span>
            {c.rank && <span className="ml-auto text-xs text-lo">{t("library.rank", { n: c.rank })}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

/** "YYYY-MM-DDTHH:mm" in local time, for a datetime-local field. */
function localInput(iso?: string): string {
  const d = iso ? new Date(iso) : new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

const INTERVALS = ["5m", "15m", "1h", "4h", "1d"] as const;

function ChartForm({
  client,
  onDone,
  onError,
  recordedAt,
  recordedKind,
}: Done & { recordedAt?: string; recordedKind?: string }) {
  const [coin, setCoin] = useState<Coin | null>(null);
  const [mode, setMode] = useState<"candles" | "line">("candles");
  const [end, setEnd] = useState(() => localInput(recordedAt));
  const [interval, setInterval] = useState<NonNullable<MarketIn["interval"]>>("1h");
  const [days, setDays] = useState<ChartIn["days"]>("30");
  const [background, setBackground] = useState<"panel" | "none">("panel");
  const [line, setLine] = useState("");
  return (
    <div className="mt-1">
      <CoinSearch onCoin={setCoin} selected={coin?.id} />
      {coin && (
        <div className="mt-2 flex flex-wrap gap-1">
          {(["candles", "line"] as const).map((m) => (
            <button
              key={m}
              type="button"
              className={`btn px-2 py-1 text-xs ${mode === m ? "border-accent" : ""}`}
              onClick={() => setMode(m)}
            >
              {t(`library.chartModes.${m}`)}
            </button>
          ))}
        </div>
      )}
      {coin && mode === "candles" && (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <label>
            <span className="label">{t("library.candlesEnd")}</span>
            <input
              type="datetime-local"
              className="field block"
              value={end}
              onChange={(e) => setEnd(e.target.value)}
            />
          </label>
          <label>
            <span className="label">{t("library.interval")}</span>
            <select
              className="field block"
              value={interval}
              onChange={(e) => setInterval(e.target.value as typeof interval)}
            >
              {INTERVALS.map((i) => (
                <option key={i} value={i}>
                  {t(`library.intervals.${i}`)}
                </option>
              ))}
            </select>
          </label>
          {recordedAt && (
            <button type="button" className="btn px-2 text-xs" onClick={() => setEnd(localInput(recordedAt))}>
              {t("library.atPlayhead")}
            </button>
          )}
          <button
            type="button"
            className="btn btn-primary"
            onClick={() =>
              api
                .marketAsset({
                  symbol: coin.symbol,
                  name: coin.name,
                  coin_id: coin.id,
                  end: new Date(end).toISOString(),
                  interval,
                  count: 80,
                  client,
                })
                .then(onDone, onError)
            }
          >
            {t("library.makeCandles")} – {coin.name}
          </button>
          <p className="w-full text-xs text-lo">
            {recordedAt
              ? t(recordedKind === "upload" ? "library.candlesUpload" : "library.candlesRecorded")
              : t("library.candlesNote")}
          </p>
        </div>
      )}
      {coin && mode === "line" && (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <label>
            <span className="label">{t("library.period")}</span>
            <select
              className="field block"
              value={days}
              onChange={(e) => setDays(e.target.value as ChartIn["days"])}
            >
              {(["1", "7", "30", "90", "180", "365", "max"] as const).map((d) => (
                <option key={d} value={d}>
                  {t(`library.periods.${d}`)}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="label">{t("library.background")}</span>
            <select
              className="field block"
              value={background}
              onChange={(e) => setBackground(e.target.value as "panel" | "none")}
            >
              <option value="panel">{t("library.backgrounds.panel")}</option>
              <option value="none">{t("library.backgrounds.none")}</option>
            </select>
          </label>
          <label>
            <span className="label">{t("library.lineColor")}</span>
            <span className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={!line}
                onChange={(e) => setLine(e.target.checked ? "" : "#38BDF8")}
                title={t("library.lineAuto")}
              />
              {line && <input type="color" value={line} onChange={(e) => setLine(e.target.value)} />}
            </span>
          </label>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() =>
              api
                .chartAsset({
                  coin_id: coin.id,
                  name: coin.name,
                  symbol: coin.symbol,
                  days,
                  language: "pl",
                  theme: { background, line: line || null },
                  client,
                })
                .then(onDone, onError)
            }
          >
            {t("library.makeChart")} – {coin.name}
          </button>
          <p className="w-full text-xs text-lo">{t("library.chartNote")}</p>
        </div>
      )}
    </div>
  );
}

function FileImport({ client, onDone, onError }: Done) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [url, setUrl] = useState("");
  const [name, setName] = useState("");
  const upload = (files: FileList | null) => {
    for (const f of Array.from(files ?? [])) api.uploadAsset(f, client).then(onDone, onError);
  };
  return (
    <div className="mt-3 space-y-2">
      <button
        type="button"
        className={`w-full rounded border-2 border-dashed p-4 text-center text-sm ${over ? "border-accent text-hi" : "border-line text-mid"}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          upload(e.dataTransfer.files);
        }}
      >
        {t("library.dropHint")}
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept=".png,.jpg,.jpeg,.webp,.gif,.svg,.mp4,.mov,.m4v,.webm,.mkv"
        className="hidden"
        onChange={(e) => upload(e.target.files)}
      />
      <div className="flex gap-2">
        <input
          className="field min-w-0 flex-[2]"
          placeholder={t("library.linkPlaceholder")}
          value={url}
          onChange={(e) => setUrl(e.target.value)}
        />
        <input
          className="field min-w-0 flex-1"
          placeholder={t("library.linkName")}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button
          type="button"
          className="btn"
          disabled={!url.trim().startsWith("http")}
          onClick={() =>
            api
              .importAsset({
                url: url.trim(),
                name: name.trim() || "grafika z linku",
                kind: "image",
                provider: "link",
                client,
              })
              .then((r) => {
                setUrl("");
                setName("");
                onDone(r);
              }, onError)
          }
        >
          {t("library.importLink")}
        </button>
      </div>
    </div>
  );
}
