import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import {
  type AiStatus,
  api,
  type MomentAction,
  type Radar,
  type RadarMoment,
  type RadarOptions,
  type Reel,
} from "../api/client";
import { t } from "../i18n";
import { formatMs } from "../lib/time";
import { useUi } from "../store";

const statusColor: Record<string, string> = {
  scanning: "text-accent",
  ranking: "text-accent",
  scanned: "text-warn",
  done: "text-ok",
  failed: "text-err",
};

const OPTIONS_KEY = "sf.radarOptions";
const defaults: Required<RadarOptions> = {
  count: 5,
  min_s: 20,
  max_s: 60,
  autopilot: false,
  deliver: "express",
  min_score: 60,
  graphics: true,
  prefer_asr: false,
  watch: false,
  judge: true,
};

function loadOptions(): Required<RadarOptions> {
  try {
    const saved = JSON.parse(localStorage.getItem(OPTIONS_KEY) ?? "{}");
    // Saved before the judge existed: watching the whole film was the only way, the judge replaces it.
    if (!("judge" in saved)) saved.watch = false;
    return { ...defaults, ...saved };
  } catch {
    return defaults;
  }
}

/** What Gemini scored after watching a moment (0–10 each). */
const JUDGE_KEYS = ["hook", "standalone", "payoff", "emotion", "visual"] as const;

function upsert(qc: ReturnType<typeof useQueryClient>, radar: Radar) {
  qc.setQueryData<Radar[]>(["radars"], (old = []) =>
    old.some((r) => r.id === radar.id) ? old.map((r) => (r.id === radar.id ? radar : r)) : [radar, ...old],
  );
}

function NumberField(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (n: number) => void;
}) {
  return (
    <label className="flex-1">
      <span className="label">{props.label}</span>
      <input
        type="number"
        className="field w-full"
        min={props.min}
        max={props.max}
        value={props.value}
        onChange={(e) =>
          props.onChange(Math.max(props.min, Math.min(props.max, Number(e.target.value) || 0)))
        }
      />
    </label>
  );
}

function NewRadarForm() {
  const qc = useQueryClient();
  const openRadar = useUi((s) => s.openRadar);
  const focusTick = useUi((s) => s.newRadarFocus);
  const { data: formats = [] } = useQuery({ queryKey: ["formats"], queryFn: api.formats });
  const [kind, setKind] = useState<"url" | "file">("url");
  const [value, setValue] = useState("");
  const [formatId, setFormatId] = useState<string>(() => localStorage.getItem("sf.lastFormat") ?? "");
  const [opts, setOpts] = useState(loadOptions);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (focusTick) input.current?.focus();
  }, [focusTick]);

  const set = (patch: Partial<RadarOptions>) => {
    const next = { ...opts, ...patch };
    setOpts(next);
    localStorage.setItem(OPTIONS_KEY, JSON.stringify(next));
  };

  const create = useMutation({
    mutationFn: () =>
      api.createRadar({
        format_id: formatId || null,
        source: {
          kind,
          url: kind === "url" ? value.trim() : null,
          path: kind === "file" ? value.trim().replace(/^"|"$/g, "") : null,
        },
        options: { ...opts, max_s: Math.max(opts.max_s, opts.min_s + 2) },
      }),
    onSuccess: (radar) => {
      upsert(qc, radar);
      openRadar(radar.id);
      setValue("");
    },
  });

  return (
    <form
      className="space-y-2 border-b border-line p-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (value.trim()) create.mutate();
      }}
    >
      <div className="label">{t("radar.new")}</div>
      <p className="text-xs text-lo">{t("radar.intro")}</p>
      <div className="flex gap-1 text-xs">
        {(["url", "file"] as const).map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setKind(k)}
            className={`rounded px-2 py-1 ${kind === k ? "bg-bg-3 text-hi" : "text-mid"}`}
          >
            {k === "url" ? t("reels.sourceUrl") : t("reels.sourceFile")}
          </button>
        ))}
      </div>
      <input
        ref={input}
        className="field w-full"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder={kind === "url" ? t("reels.urlPlaceholder") : t("reels.filePlaceholder")}
      />
      <select
        className="field w-full"
        value={formatId}
        onChange={(e) => {
          setFormatId(e.target.value);
          localStorage.setItem("sf.lastFormat", e.target.value);
        }}
      >
        <option value="">{t("reels.noFormat")}</option>
        {formats.map((f) => (
          <option key={f.id} value={f.id}>
            {f.client} – {f.name}
          </option>
        ))}
      </select>
      <div className="flex gap-2">
        <NumberField
          label={t("radar.count")}
          value={opts.count}
          min={1}
          max={20}
          onChange={(n) => set({ count: n })}
        />
        <NumberField
          label={t("radar.minS")}
          value={opts.min_s}
          min={8}
          max={170}
          onChange={(n) => set({ min_s: n })}
        />
        <NumberField
          label={t("radar.maxS")}
          value={opts.max_s}
          min={10}
          max={180}
          onChange={(n) => set({ max_s: n })}
        />
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={opts.autopilot}
          onChange={(e) => set({ autopilot: e.target.checked })}
        />
        <span>
          {t("radar.autopilot")}
          <span className="block text-xs text-lo">{t("radar.autopilotHint")}</span>
        </span>
      </label>
      {opts.autopilot && (
        <div className="space-y-2 rounded border border-line p-2">
          <div className="flex gap-2">
            <label className="flex-[2]">
              <span className="label">{t("radar.deliver")}</span>
              <select
                className="field w-full"
                value={opts.deliver}
                onChange={(e) => set({ deliver: e.target.value as RadarOptions["deliver"] })}
              >
                {(["express", "resolve", "none"] as const).map((d) => (
                  <option key={d} value={d}>
                    {t(`radar.delivers.${d}`)}
                  </option>
                ))}
              </select>
            </label>
            <NumberField
              label={t("radar.minScore")}
              value={opts.min_score}
              min={0}
              max={100}
              onChange={(n) => set({ min_score: n })}
            />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={opts.graphics}
              onChange={(e) => set({ graphics: e.target.checked })}
            />
            {t("radar.graphics")}
          </label>
        </div>
      )}
      {kind === "url" && (
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={opts.judge}
            onChange={(e) => set({ judge: e.target.checked })}
          />
          <span>
            {t("radar.geminiJudge")}
            <span className="block text-xs text-lo">{t("radar.geminiJudgeHint")}</span>
          </span>
        </label>
      )}
      {kind === "url" && (
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={opts.watch}
            onChange={(e) => set({ watch: e.target.checked })}
          />
          <span>
            {t("radar.geminiWatch")}
            <span className="block text-xs text-lo">{t("radar.geminiWatchHint")}</span>
          </span>
        </label>
      )}
      <label className="flex items-start gap-2 text-sm" title={t("radar.preferAsrHint")}>
        <input
          type="checkbox"
          className="mt-1"
          checked={opts.prefer_asr}
          onChange={(e) => set({ prefer_asr: e.target.checked })}
        />
        <span className="text-mid">{t("radar.preferAsr")}</span>
      </label>
      {create.error && <div className="text-xs text-err">{(create.error as Error).message}</div>}
      <button type="submit" className="btn btn-primary w-full" disabled={!value.trim() || create.isPending}>
        {t("radar.create")}
      </button>
    </form>
  );
}

function JobProgress({ jobId }: { jobId?: string }) {
  const { data: jobs = [] } = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const job = jobs.find((j) => j.id === jobId);
  if (!job) return null;
  return (
    <div className="space-y-1">
      <div className="h-1.5 overflow-hidden rounded bg-bg-3">
        <div
          className="h-full bg-accent transition-[width]"
          style={{ width: `${Math.round(job.progress * 100)}%` }}
        />
      </div>
      <p className="text-xs text-mid">{String(job.error?.message ?? job.message ?? "")}</p>
    </div>
  );
}

function CostBox({ radar, ai }: { radar: Radar; ai?: AiStatus }) {
  const qc = useQueryClient();
  const est = radar.estimate;
  const rank = useMutation({
    mutationFn: () => api.rankRadar(radar.id, { confirm_cost: true, again: false }),
    onSuccess: (r) => upsert(qc, r),
  });
  if (!est || est.free) return null;
  const keyName = est.provider === "claude" ? "anthropic_api_key" : "";
  const missingKey = !!keyName && ai?.secrets.find((k) => k.name === keyName)?.is_set === false;
  return (
    <div className="space-y-2 rounded border border-warn/50 bg-bg-2 p-3">
      <div className="text-warn">{t("radar.cost.title")}</div>
      <p className="text-sm text-mid">
        {est.cost_pln == null
          ? t("radar.cost.unknown")
          : t("radar.cost.body", {
              provider: est.provider,
              model: est.model,
              pln: est.cost_pln.toFixed(2),
              tin: est.input_tokens,
              tout: est.output_tokens,
              spent: (ai?.month_spent_pln ?? 0).toFixed(2),
              budget: ai?.budget_pln ?? 0,
            })}
      </p>
      {missingKey && <p className="text-sm text-err">{t("radar.cost.noKey")}</p>}
      <p className="text-xs text-lo">{t("radar.cost.hint")}</p>
      {est.cost_pln != null && (
        <button
          type="button"
          className="btn btn-primary"
          disabled={rank.isPending}
          onClick={() => rank.mutate()}
        >
          {t("radar.cost.run", { pln: est.cost_pln.toFixed(2) })}
        </button>
      )}
      {rank.error && <div className="text-xs text-err">{(rank.error as Error).message}</div>}
    </div>
  );
}

function scoreColor(score: number): string {
  if (score >= 75) return "bg-ok/20 text-ok";
  if (score >= 55) return "bg-accent/20 text-accent";
  return "bg-bg-3 text-mid";
}

function MomentCard({ radar, m, reel }: { radar: Radar; m: RadarMoment; reel?: Reel }) {
  const qc = useQueryClient();
  const openReel = useUi((s) => s.openReel);
  const [open, setOpen] = useState(false);
  const act = useMutation({
    mutationFn: (a: MomentAction) => api.momentAction(radar.id, m.id, a),
    onSuccess: (r) => upsert(qc, r),
  });
  const url = typeof radar.source.url === "string" ? radar.source.url : "";
  const watch = url.includes("youtu")
    ? `${url}${url.includes("?") ? "&" : "?"}t=${Math.floor(m.start_ms / 1000)}`
    : "";
  const proposed = m.status === "new" && m.ai_score != null; // AI content not yet approved
  const stage = (reel?.outputs as { autopilot?: { stage?: string } } | undefined)?.autopilot?.stage;
  return (
    <div className={`rounded border border-line p-3 ${m.status === "rejected" ? "opacity-50" : ""}`}>
      <div className="flex items-start gap-3">
        <span
          className={`tc rounded px-2 py-1 text-lg font-semibold ${scoreColor(m.score)}`}
          title={t("radar.scoreTitle", { ai: m.ai_score ?? "–", local: m.local_score })}
        >
          {m.score}
        </span>
        <div className="min-w-0 flex-1">
          <div className={`font-medium ${proposed ? "text-ai" : "text-hi"}`}>{m.title}</div>
          {m.hook && <div className={`text-sm ${proposed ? "text-ai" : "text-mid"}`}>„{m.hook}”</div>}
          <div className="tc text-xs text-lo">
            {formatMs(m.start_ms, false)} – {formatMs(m.end_ms, false)} ·{" "}
            {Math.round((m.end_ms - m.start_ms) / 1000)} s
          </div>
          {m.reason && <p className={`mt-1 text-sm ${proposed ? "text-ai/80" : "text-mid"}`}>{m.reason}</p>}
          {m.judge && (
            <div className="mt-1 flex flex-wrap gap-x-2 text-xs text-ai/80" title={t("radar.judge.title")}>
              {JUDGE_KEYS.map((k) => (
                <span key={k}>
                  {t(`radar.judge.${k}`)} {m.judge?.[k] ?? "–"}/10
                </span>
              ))}
            </div>
          )}
          <div className="mt-1 flex flex-wrap gap-1">
            {m.tags.map((tag) => (
              <span key={tag} className="rounded bg-bg-3 px-1.5 py-0.5 text-xs text-mid">
                {tag}
              </span>
            ))}
            {stage && (
              <span
                className={`rounded px-1.5 py-0.5 text-xs ${stage === "error" ? "text-err" : "text-accent"}`}
              >
                {t(`radar.autopilotStage.${stage}`)}
              </span>
            )}
          </div>
          {open && <p className="mt-2 whitespace-pre-wrap text-sm text-mid">{m.text}</p>}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-2 text-sm">
        {m.reel_id ? (
          <button type="button" className="btn btn-primary" onClick={() => openReel(m.reel_id as string)}>
            {t("radar.openReel")}
          </button>
        ) : m.status === "rejected" ? (
          <button
            type="button"
            className="btn"
            disabled={act.isPending}
            onClick={() => act.mutate("restore")}
          >
            {t("radar.restore")}
          </button>
        ) : (
          <>
            <button
              type="button"
              className="btn btn-primary"
              disabled={act.isPending}
              onClick={() => act.mutate("accept")}
            >
              {t("radar.accept")}
            </button>
            <button
              type="button"
              className="btn"
              disabled={act.isPending}
              onClick={() => act.mutate("reject")}
            >
              {t("radar.reject")}
            </button>
          </>
        )}
        <button type="button" className="btn" onClick={() => setOpen(!open)}>
          {open ? t("radar.hideText") : t("radar.showText")}
        </button>
        {watch && (
          <a className="btn" href={watch} target="_blank" rel="noreferrer">
            {t("radar.watch")}
          </a>
        )}
      </div>
      {act.error && <div className="mt-1 text-xs text-err">{(act.error as Error).message}</div>}
    </div>
  );
}

function RadarDetail({ radar }: { radar: Radar }) {
  const qc = useQueryClient();
  const openRadar = useUi((s) => s.openRadar);
  const { data: ai } = useQuery({ queryKey: ["ai"], queryFn: api.ai });
  const { data: reels = [] } = useQuery({ queryKey: ["reels"], queryFn: api.reels });
  const retry = useMutation({ mutationFn: () => api.retryRadar(radar.id), onSuccess: (r) => upsert(qc, r) });
  const again = useMutation({
    mutationFn: () => api.rankRadar(radar.id, { confirm_cost: true, again: true }),
    onSuccess: (r) => upsert(qc, r),
  });
  // A busy free AI: try now (what was already answered is kept) or stop the automatic tries.
  const tryNow = useMutation({
    mutationFn: () => api.rankRadar(radar.id, { confirm_cost: true, again: false }),
    onSuccess: (r) => upsert(qc, r),
  });
  const stopRetry = useMutation({
    mutationFn: () => api.cancelRadarRetry(radar.id),
    onSuccess: (r) => upsert(qc, r),
  });
  const remove = useMutation({
    mutationFn: () => api.deleteRadar(radar.id),
    onSuccess: () => {
      qc.setQueryData<Radar[]>(["radars"], (old = []) => old.filter((r) => r.id !== radar.id));
      openRadar(null);
    },
  });
  const scan = radar.scan as Record<string, unknown>;
  const busy = radar.status === "scanning" || radar.status === "ranking";
  const est = radar.estimate;
  const rankAgain = () => {
    if (est && !est.free && !window.confirm(t("radar.confirmAgain", { pln: (est.cost_pln ?? 0).toFixed(2) })))
      return;
    again.mutate();
  };
  const src = String(scan.transcript_source ?? "");
  return (
    <div className="h-full overflow-auto p-4">
      <div className="mx-auto max-w-3xl space-y-4">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-lg">{radar.title}</h1>
            <div className={`text-sm ${statusColor[radar.status] ?? "text-mid"}`}>
              {t(`radar.status.${radar.status}`)}
            </div>
          </div>
          {radar.status === "done" && (
            <button type="button" className="btn" disabled={again.isPending} onClick={rankAgain}>
              {t("radar.rankAgain")}
            </button>
          )}
          <button
            type="button"
            className="btn text-err"
            disabled={busy}
            onClick={() => window.confirm(t("radar.confirmDelete")) && remove.mutate()}
          >
            {t("radar.delete")}
          </button>
        </div>

        {scan.duration_ms != null && (
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-sm">
            <dt className="text-lo">{t("radar.info.duration")}</dt>
            <dd className="tc">{formatMs(Number(scan.duration_ms), false)}</dd>
            <dt className="text-lo">{t("radar.info.transcript")}</dt>
            <dd>
              {src ? t(`radar.info.sources.${src}`) : "–"}
              {scan.transcribed_s != null && scan.partial
                ? ` · ${t("radar.info.partial", {
                    min: Math.round(Number(scan.transcribed_s) / 60),
                    total: Math.round(Number(scan.duration_ms) / 60000),
                  })}`
                : ""}
            </dd>
            {Boolean(scan.watched) && (
              <>
                <dt className="text-lo">{t("radar.info.gemini")}</dt>
                <dd className={scan.watch_error ? "text-warn" : ""}>
                  {scan.watch_error
                    ? t("radar.info.geminiFailed", { error: String(scan.watch_error) })
                    : t("radar.info.geminiPicks", { n: Number(scan.video_picks ?? 0) })}
                </dd>
              </>
            )}
            <dt className="text-lo">{t("radar.info.chat")}</dt>
            <dd>
              {Number(scan.chat_messages ?? 0) > 0
                ? t("radar.info.chatN", { n: Number(scan.chat_messages) })
                : t("radar.info.noChat")}
            </dd>
            <dt className="text-lo">{t("radar.info.heatmap")}</dt>
            <dd>{scan.has_heatmap ? t("radar.info.yes") : t("radar.info.no")}</dd>
            {radar.status === "done" && (
              <>
                <dt className="text-lo">{t("radar.info.ai")}</dt>
                <dd>
                  {radar.used_ai
                    ? t("radar.info.aiUsed", { provider: est?.provider ?? "" })
                    : t("radar.info.aiNone")}
                  {Number(scan.judged ?? 0) > 0 && ` · ${t("radar.info.judged", { n: Number(scan.judged) })}`}
                </dd>
              </>
            )}
          </dl>
        )}

        {busy && (
          <JobProgress jobId={String((radar.status === "ranking" ? scan.rank_job : scan.job) ?? "")} />
        )}
        {radar.error && (
          <div
            className={`flex items-center gap-3 rounded border p-2 text-sm ${radar.status === "done" ? "border-warn/50 text-warn" : "border-err/50 text-err"}`}
          >
            <span className="flex-1">{radar.error}</span>
            {radar.status === "done" && Boolean((scan.ai_retry as { at?: string } | undefined)?.at) && (
              <>
                <button
                  type="button"
                  className="btn"
                  disabled={tryNow.isPending}
                  onClick={() => tryNow.mutate()}
                >
                  {t("radar.tryNow")}
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={stopRetry.isPending}
                  onClick={() => stopRetry.mutate()}
                >
                  {t("radar.stopRetry")}
                </button>
              </>
            )}
            {(radar.status === "failed" || radar.status === "scanned") && (
              <button
                type="button"
                className="btn"
                disabled={retry.isPending}
                onClick={() => {
                  // retrying a scanned radar re-runs the (possibly paid) AI step: show the cost first
                  const paid = scan.signals_path && est && !est.free;
                  if (
                    paid &&
                    !window.confirm(t("radar.confirmAgain", { pln: (est.cost_pln ?? 0).toFixed(2) }))
                  )
                    return;
                  retry.mutate();
                }}
              >
                {t("radar.retry")}
              </button>
            )}
          </div>
        )}
        {radar.status === "scanned" && <CostBox radar={radar} ai={ai} />}

        {radar.moments.length > 0 && (
          <section className="space-y-2">
            <div className="label">{t("radar.moments")}</div>
            {radar.moments.map((m) => (
              <MomentCard key={m.id} radar={radar} m={m} reel={reels.find((r) => r.id === m.reel_id)} />
            ))}
          </section>
        )}
        {radar.status === "done" && radar.moments.length === 0 && (
          <p className="text-lo">{t("radar.noMoments")}</p>
        )}
      </div>
    </div>
  );
}

export function RadarView() {
  const { data: radars = [] } = useQuery({ queryKey: ["radars"], queryFn: api.radars });
  const { radarId, openRadar } = useUi();
  const current = radars.find((r) => r.id === radarId);
  return (
    <div className="flex h-full">
      <aside className="flex w-80 shrink-0 flex-col border-r border-line bg-bg-1">
        <div className="min-h-0 flex-1 overflow-auto">
          <NewRadarForm />
          {radars.length === 0 && <p className="p-3 text-lo">{t("radar.empty")}</p>}
          {radars.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => openRadar(r.id)}
              className={`block w-full border-b border-line/50 px-3 py-2 text-left ${r.id === radarId ? "bg-bg-3" : "hover:bg-bg-2"}`}
            >
              <div className="truncate">{r.title}</div>
              <div className="flex gap-2 text-xs">
                <span className={statusColor[r.status] ?? "text-mid"}>{t(`radar.status.${r.status}`)}</span>
                {r.moments.length > 0 && <span className="text-lo">{r.moments.length}×</span>}
                {r.options.autopilot && <span className="text-accent">auto</span>}
              </div>
            </button>
          ))}
        </div>
      </aside>
      <section className="min-w-0 flex-1">
        {current ? (
          <RadarDetail key={current.id} radar={current} />
        ) : (
          <p className="p-6 text-lo">{t("radar.pick")}</p>
        )}
      </section>
    </div>
  );
}
