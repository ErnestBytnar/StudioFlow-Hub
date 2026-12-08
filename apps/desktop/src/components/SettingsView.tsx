import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { type AppSettings, api } from "../api/client";
import { t } from "../i18n";

export function SettingsView() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const { data: system } = useQuery({ queryKey: ["system"], queryFn: api.system });
  const [form, setForm] = useState<AppSettings | null>(null);
  useEffect(() => {
    if (data && !form) setForm(data);
  }, [data, form]);
  const save = useMutation({
    mutationFn: (s: AppSettings) => api.saveSettings(s),
    onSuccess: (s) => qc.setQueryData(["settings"], s),
  });
  if (!form) return null;
  return (
    <div className="mx-auto max-w-2xl space-y-6 p-6">
      <h1 className="text-lg">{t("settings.title")}</h1>
      <label className="block space-y-1">
        <span className="label">{t("settings.workspace")}</span>
        <input
          className="field w-full"
          value={form.workspace}
          onChange={(e) => setForm({ ...form, workspace: e.target.value })}
        />
        <span className="text-xs text-lo">{t("settings.workspaceHint")}</span>
      </label>
      <div className="flex gap-4">
        <label className="flex-1 space-y-1">
          <span className="label">{t("settings.asrModel")}</span>
          <select
            className="field w-full"
            value={form.asr_model}
            onChange={(e) => setForm({ ...form, asr_model: e.target.value as AppSettings["asr_model"] })}
          >
            {(["large-v3-turbo", "large-v3", "medium", "small", "tiny"] as const).map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
        <label className="flex-1 space-y-1">
          <span className="label">{t("settings.asrDevice")}</span>
          <select
            className="field w-full"
            value={form.asr_device}
            onChange={(e) => setForm({ ...form, asr_device: e.target.value as AppSettings["asr_device"] })}
          >
            {(["auto", "cpu", "cuda"] as const).map((d) => (
              <option key={d} value={d}>
                {t(`settings.devices.${d}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="w-28 space-y-1">
          <span className="label">{t("settings.threads")}</span>
          <input
            type="number"
            min={1}
            max={28}
            className="field w-full"
            value={form.asr_threads}
            onChange={(e) => setForm({ ...form, asr_threads: Number(e.target.value) })}
          />
        </label>
      </div>
      <label className="block space-y-1">
        <span className="label block">{t("settings.cacheLimit")}</span>
        <input
          type="number"
          min={2}
          max={500}
          className="field w-28"
          value={form.cache_limit_gb}
          onChange={(e) => setForm({ ...form, cache_limit_gb: Number(e.target.value) })}
        />
        <span className="block text-xs text-lo">{t("settings.cacheHint")}</span>
      </label>
      <AiSection form={form} setForm={setForm} save={() => save.mutateAsync(form)} />
      <StockKeys />
      <button type="button" className="btn btn-primary" onClick={() => save.mutate(form)}>
        {t("settings.save")}
      </button>
      {save.isSuccess && <span className="ml-3 text-ok">{t("settings.saved")}</span>}
      {save.error && <span className="ml-3 text-err">{(save.error as Error).message}</span>}

      <section>
        <div className="label mb-1">{t("settings.disks")}</div>
        {system?.disks.map((d) => (
          <div
            key={d.path}
            className={d.level === "ok" ? "text-mid" : d.level === "warn" ? "text-warn" : "text-err"}
          >
            {d.path}: {d.free_gb} / {d.total_gb} GB
          </div>
        ))}
      </section>
      <StoragePanel />
      <section>
        <div className="label mb-1">{t("settings.plugins")}</div>
        {system?.plugins.map((p) => (
          <div key={p.id} className="text-mid">
            {p.name}{" "}
            <span className="text-lo">
              ({p.id} {p.version})
            </span>
          </div>
        ))}
        {Object.entries(system?.plugin_errors ?? {}).map(([k, v]) => (
          <div key={k} className="text-err">
            {k}: {v}
          </div>
        ))}
      </section>
    </div>
  );
}

function StoragePanel() {
  const { data } = useQuery({ queryKey: ["storage"], queryFn: api.storage, refetchInterval: 60_000 });
  const clean = useMutation({ mutationFn: (all: boolean) => api.cleanup(all) });
  if (!data) return null;
  const cache = data.areas.find((a) => a.key === "cache");
  const over = cache ? cache.gb > data.limit_gb : false;
  return (
    <section>
      <div className="label mb-1">{t("settings.storage")}</div>
      <div className="text-xs text-lo">{data.data_dir}</div>
      <table className="mt-1 text-sm">
        <tbody>
          {data.areas.map((a) => (
            <tr key={a.key} className={a.key === "cache" && over ? "text-warn" : "text-mid"}>
              <td className="pr-4">{t(`settings.areas.${a.key}`)}</td>
              <td className="tc pr-4 text-right">
                {a.gb.toFixed(2)} GB{a.key === "cache" ? ` / ${data.limit_gb} GB` : ""}
              </td>
              <td className="text-xs text-lo">{a.entries ? t("settings.entries", { n: a.entries }) : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {data.last_cleanup && (
        <p className="mt-1 text-xs text-lo">
          {t("settings.lastCleanup", {
            at: new Date(String(data.last_cleanup.at)).toLocaleString("pl-PL"),
            gb: String(data.last_cleanup.freed_gb),
          })}
        </p>
      )}
      <div className="mt-2 flex gap-2">
        <button type="button" className="btn" disabled={clean.isPending} onClick={() => clean.mutate(false)}>
          {t("settings.cleanNow")}
        </button>
        <button
          type="button"
          className="btn text-err"
          disabled={clean.isPending}
          onClick={() => window.confirm(t("settings.confirmCleanAll")) && clean.mutate(true)}
        >
          {t("settings.cleanAll")}
        </button>
      </div>
    </section>
  );
}

type Provider = AppSettings["ai_provider"];
const MODEL_FIELD = { claude: "claude_model", gemini: "gemini_model", ollama: "ollama_model" } as const;
const MODELS: Record<string, string[]> = {
  claude: ["claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"],
  gemini: ["gemini-4-hydrogen", "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"],
  ollama: ["SpeakLeash/bielik-11b-v3.1-instruct:Q4_K_M"],
};
const KEY_FOR: Record<string, string> = { claude: "anthropic_api_key", gemini: "gemini_api_key" };

function AiSection(props: {
  form: AppSettings;
  setForm: (s: AppSettings) => void;
  save: () => Promise<AppSettings>;
}) {
  const { form, setForm } = props;
  const qc = useQueryClient();
  const { data: ai } = useQuery({ queryKey: ["ai"], queryFn: api.ai });
  const { data: jobs = [] } = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const [keyValue, setKeyValue] = useState("");
  const [testId, setTestId] = useState<string | null>(null);
  const provider = form.ai_provider;
  const keyName = KEY_FOR[provider];
  const keySet = ai?.secrets.find((k) => k.name === keyName)?.is_set ?? false;
  const setKey = useMutation({
    mutationFn: (v: string) => api.setSecret(keyName, v),
    onSuccess: (s) => {
      qc.setQueryData(["ai"], s);
      setKeyValue("");
    },
  });
  const delKey = useMutation({
    mutationFn: () => api.deleteSecret(keyName),
    onSuccess: (s) => qc.setQueryData(["ai"], s),
  });
  const test = useMutation({
    mutationFn: async () => {
      await props.save(); // the test uses the saved provider and model
      return api.testAi();
    },
    onSuccess: (job) => {
      setTestId(job.id);
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });
  const testJob = jobs.find((j) => j.id === testId);
  const field = provider !== "none" ? MODEL_FIELD[provider] : null;
  return (
    <section className="space-y-3 rounded border border-line p-4">
      <div className="label">{t("settings.ai.title")}</div>
      <label className="block space-y-1">
        <span className="label">{t("settings.ai.provider")}</span>
        <select
          className="field w-full"
          value={provider}
          onChange={(e) => setForm({ ...form, ai_provider: e.target.value as Provider })}
        >
          {(["gemini", "claude", "ollama", "none"] as const).map((p) => (
            <option key={p} value={p}>
              {t(`settings.ai.providers.${p}`)}
            </option>
          ))}
        </select>
        <span className={`block text-xs ${provider === "gemini" ? "text-warn" : "text-lo"}`}>
          {t(`settings.ai.notes.${provider}`)}
        </span>
      </label>
      {field && (
        <div className="flex gap-4">
          <label className="flex-1 space-y-1">
            <span className="label">{t("settings.ai.model")}</span>
            <input
              className="field w-full"
              list={`models-${provider}`}
              value={form[field]}
              onChange={(e) => setForm({ ...form, [field]: e.target.value })}
            />
            <datalist id={`models-${provider}`}>
              {MODELS[provider].map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
          </label>
          {provider === "ollama" && (
            <label className="flex-1 space-y-1">
              <span className="label">{t("settings.ai.host")}</span>
              <input
                className="field w-full"
                value={form.ollama_host}
                onChange={(e) => setForm({ ...form, ollama_host: e.target.value })}
              />
            </label>
          )}
        </div>
      )}
      {keyName && (
        <form
          className="space-y-1"
          onSubmit={(e) => {
            e.preventDefault();
            if (keyValue.trim()) setKey.mutate(keyValue.trim());
          }}
        >
          <span className="label">
            {t("settings.ai.keys")}: {ai?.secrets.find((k) => k.name === keyName)?.label}{" "}
            <span className={keySet ? "text-ok" : "text-warn"}>
              ({keySet ? t("settings.ai.keySet") : t("settings.ai.keyMissing")})
            </span>
          </span>
          <div className="flex gap-2">
            <input
              type="password"
              autoComplete="off"
              className="field flex-1"
              value={keyValue}
              onChange={(e) => setKeyValue(e.target.value)}
              placeholder={t("settings.ai.keyPlaceholder")}
            />
            <button type="submit" className="btn" disabled={!keyValue.trim() || setKey.isPending}>
              {t("settings.ai.keySave")}
            </button>
            {keySet && (
              <button type="button" className="btn text-err" onClick={() => delKey.mutate()}>
                {t("settings.ai.keyDelete")}
              </button>
            )}
          </div>
          <span className="block text-xs text-lo">{t("settings.ai.keyHint")}</span>
          {setKey.error && <span className="block text-xs text-err">{(setKey.error as Error).message}</span>}
        </form>
      )}
      <div className="flex flex-wrap gap-4">
        <label className="space-y-1">
          <span className="label block">{t("settings.ai.budget")}</span>
          <input
            type="number"
            min={0}
            className="field w-28"
            value={form.ai_budget_pln}
            onChange={(e) => setForm({ ...form, ai_budget_pln: Number(e.target.value) })}
          />
        </label>
        <label className="space-y-1">
          <span className="label block">{t("settings.ai.autorun")}</span>
          <input
            type="number"
            min={0}
            step={0.5}
            className="field w-28"
            value={form.ai_autorun_max_pln}
            onChange={(e) => setForm({ ...form, ai_autorun_max_pln: Number(e.target.value) })}
          />
        </label>
        <label className="space-y-1">
          <span className="label block">{t("settings.ai.usdPln")}</span>
          <input
            type="number"
            min={1}
            step={0.01}
            className="field w-28"
            value={form.usd_pln}
            onChange={(e) => setForm({ ...form, usd_pln: Number(e.target.value) })}
          />
        </label>
      </div>
      {ai && (
        <p className="text-sm text-mid">
          {t("settings.ai.spent", { spent: ai.month_spent_pln.toFixed(2), budget: ai.budget_pln })}
        </p>
      )}
      {provider !== "none" && (
        <div className="flex items-center gap-3">
          <button type="button" className="btn" disabled={test.isPending} onClick={() => test.mutate()}>
            {t("settings.ai.test")}
          </button>
          {testJob?.status === "done" && (
            <span className="text-ok">
              {t("settings.ai.testOk", { model: form[field ?? "claude_model"] })}
            </span>
          )}
          {testJob?.status === "failed" && (
            <span className="text-err">{String(testJob.error?.message ?? t("common.error"))}</span>
          )}
          {(testJob?.status === "running" || testJob?.status === "queued") && (
            <span className="text-mid">{String(testJob.message ?? "")}</span>
          )}
          {test.error && <span className="text-err">{(test.error as Error).message}</span>}
        </div>
      )}
    </section>
  );
}

const STOCK_KEYS = [
  { name: "pexels_api_key", url: "https://www.pexels.com/api/" },
  { name: "pixabay_api_key", url: "https://pixabay.com/api/docs/" },
] as const;

/** Free API keys for b-roll search (Pexels, Pixabay), stored in the Windows Credential Manager. */
function StockKeys() {
  const qc = useQueryClient();
  const { data: ai } = useQuery({ queryKey: ["ai"], queryFn: api.ai });
  const [values, setValues] = useState<Record<string, string>>({});
  const setKey = useMutation({
    mutationFn: ({ name, value }: { name: string; value: string }) => api.setSecret(name, value),
    onSuccess: (st, v) => {
      qc.setQueryData(["ai"], st);
      setValues((x) => ({ ...x, [v.name]: "" }));
    },
  });
  const delKey = useMutation({
    mutationFn: (name: string) => api.deleteSecret(name),
    onSuccess: (st) => qc.setQueryData(["ai"], st),
  });
  return (
    <section className="space-y-3 rounded border border-line p-4">
      <div className="label">{t("settings.stock.title")}</div>
      <p className="text-xs text-lo">{t("settings.stock.hint")}</p>
      {STOCK_KEYS.map(({ name, url }) => {
        const info = ai?.secrets.find((k) => k.name === name);
        const value = values[name] ?? "";
        return (
          <form
            key={name}
            className="space-y-1"
            onSubmit={(e) => {
              e.preventDefault();
              if (value.trim()) setKey.mutate({ name, value: value.trim() });
            }}
          >
            <span className="label">
              {info?.label}{" "}
              <span className={info?.is_set ? "text-ok" : "text-warn"}>
                ({info?.is_set ? t("settings.ai.keySet") : t("settings.ai.keyMissing")})
              </span>{" "}
              <a className="text-xs underline" href={url} target="_blank" rel="noreferrer">
                {t("settings.stock.getKey")}
              </a>
            </span>
            <div className="flex gap-2">
              <input
                type="password"
                autoComplete="off"
                className="field flex-1"
                value={value}
                onChange={(e) => setValues((x) => ({ ...x, [name]: e.target.value }))}
                placeholder={t("settings.ai.keyPlaceholder")}
              />
              <button type="submit" className="btn" disabled={!value.trim() || setKey.isPending}>
                {t("settings.ai.keySave")}
              </button>
              {info?.is_set && (
                <button type="button" className="btn text-err" onClick={() => delKey.mutate(name)}>
                  {t("settings.ai.keyDelete")}
                </button>
              )}
            </div>
          </form>
        );
      })}
      {setKey.error && <span className="block text-xs text-err">{(setKey.error as Error).message}</span>}
    </section>
  );
}
