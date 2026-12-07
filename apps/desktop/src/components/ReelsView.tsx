import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, type Reel } from "../api/client";
import { t } from "../i18n";
import { useUi } from "../store";
import { ReelEditor } from "./ReelEditor";

const statusColor: Record<string, string> = {
  preparing: "text-accent",
  ready: "text-ok",
  failed: "text-err",
};

function NewReelForm() {
  const qc = useQueryClient();
  const openReel = useUi((s) => s.openReel);
  const focusTick = useUi((s) => s.newReelFocus);
  const { data: formats = [] } = useQuery({ queryKey: ["formats"], queryFn: api.formats });
  const [kind, setKind] = useState<"url" | "file">("url");
  const [value, setValue] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [formatId, setFormatId] = useState<string>(() => localStorage.getItem("sf.lastFormat") ?? "");
  const [title, setTitle] = useState("");
  const input = useRef<HTMLInputElement & HTMLTextAreaElement>(null);
  // "Copy as path" in Explorer gives one quoted path per line; several = takes joined in order.
  const paths = value
    .split(/\r?\n/)
    .map((p) => p.trim().replace(/^"|"$/g, ""))
    .filter(Boolean);

  useEffect(() => {
    if (focusTick) input.current?.focus();
  }, [focusTick]);

  const create = useMutation({
    mutationFn: () =>
      api.createReel({
        title: title || null,
        format_id: formatId || null,
        source: {
          kind: kind === "file" && paths.length > 1 ? "files" : kind,
          url: kind === "url" ? value.trim() : null,
          path: kind === "file" && paths.length === 1 ? paths[0] : null,
          paths: kind === "file" && paths.length > 1 ? paths : null,
          start: start || null,
          end: end || null,
        },
      }),
    onSuccess: (reel) => {
      qc.setQueryData<Reel[]>(["reels"], (old = []) => [reel, ...old.filter((r) => r.id !== reel.id)]);
      openReel(reel.id);
      setValue("");
      setTitle("");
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
      <div className="label">{t("reels.new")}</div>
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
      {kind === "url" ? (
        <input
          ref={input}
          className="field w-full"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder={t("reels.urlPlaceholder")}
        />
      ) : (
        <>
          <textarea
            ref={input}
            className="field w-full resize-y"
            rows={paths.length > 1 ? Math.min(6, paths.length) : 2}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={t("reels.filePlaceholder")}
          />
          {paths.length > 1 && (
            <p className="text-xs text-mid">{t("reels.filesJoined", { count: String(paths.length) })}</p>
          )}
        </>
      )}
      <div className="flex gap-2">
        <label className="flex-1">
          <span className="label">{t("reels.start")}</span>
          <input
            className="field tc w-full"
            value={start}
            onChange={(e) => setStart(e.target.value)}
            placeholder={t("reels.timeHint")}
          />
        </label>
        <label className="flex-1">
          <span className="label">{t("reels.end")}</span>
          <input
            className="field tc w-full"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
            placeholder="1:03:15"
          />
        </label>
      </div>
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
      <input
        className="field w-full"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        placeholder={t("reels.titleField")}
      />
      {create.error && <div className="text-xs text-err">{(create.error as Error).message}</div>}
      <button type="submit" className="btn btn-primary w-full" disabled={!value.trim() || create.isPending}>
        {t("reels.create")}
      </button>
    </form>
  );
}

export function ReelsView() {
  const { data: reels = [] } = useQuery({ queryKey: ["reels"], queryFn: api.reels });
  const { reelId, openReel } = useUi();
  const current = reels.find((r) => r.id === reelId);
  return (
    <div className="flex h-full">
      <aside className="flex w-80 shrink-0 flex-col border-r border-line bg-bg-1">
        <NewReelForm />
        <div className="min-h-0 flex-1 overflow-auto">
          {reels.length === 0 && <p className="p-3 text-lo">{t("reels.empty")}</p>}
          {reels.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => openReel(r.id)}
              className={`block w-full border-b border-line/50 px-3 py-2 text-left ${r.id === reelId ? "bg-bg-3" : "hover:bg-bg-2"}`}
            >
              <div className="truncate">{r.title}</div>
              <div className="flex gap-2 text-xs">
                <span className={statusColor[r.status] ?? "text-mid"}>{t(`reels.status.${r.status}`)}</span>
                <span className="truncate text-lo">{(r.source.client as string) || ""}</span>
              </div>
            </button>
          ))}
        </div>
      </aside>
      <section className="min-w-0 flex-1">
        {current ? <ReelEditor key={current.id} reel={current} /> : null}
      </section>
    </div>
  );
}
