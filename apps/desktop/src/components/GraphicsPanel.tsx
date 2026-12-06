import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { type Asset, api, assetUrl, type GraphicDefaults, type GraphicItem } from "../api/client";
import { t } from "../i18n";
import { ANIM_IN, ANIM_OUT } from "../lib/anim";
import { formatMs, parseClockMs } from "../lib/time";

/** A new graphic at the playhead, using the format's default place and animation. */
export function newGraphic(asset: Asset, d: GraphicDefaults, atMs: number, lengthMs: number): GraphicItem {
  const chart = asset.kind === "chart";
  const duration = chart ? Math.max(d.duration_ms, 4500) : d.duration_ms;
  const start = Math.max(0, Math.min(Math.round(atMs), lengthMs - 300));
  return {
    id: crypto.randomUUID(),
    asset_id: asset.id,
    start_ms: start,
    end_ms: Math.min(lengthMs, start + duration),
    x: chart ? 0.5 : d.x,
    y: chart ? 0.5 : d.y,
    w: chart ? 0.86 : d.w,
    anim_in: chart ? "draw" : d.anim_in,
    anim_out: d.anim_out,
    approved: true,
    note: "",
  };
}

interface Props {
  reelId: string;
  graphics: GraphicItem[];
  assets: Map<string, Asset>;
  selectedId: string | null;
  clockMs: number;
  lengthMs: number;
  defaults: GraphicDefaults;
  onSelect: (id: string | null, seekMs?: number) => void;
  onChange: (next: GraphicItem[]) => void;
  onOpenLibrary: () => void;
  onDefaults: (d: GraphicDefaults) => void;
}

export function GraphicsPanel(p: Props) {
  const [info, setInfo] = useState("");
  const suggest = useMutation({ mutationFn: () => api.suggestGraphics(p.reelId) });
  const proposals = p.graphics.filter((g) => !g.approved).length;
  const update = (id: string, patch: Partial<GraphicItem>) =>
    p.onChange(p.graphics.map((g) => (g.id === id ? { ...g, ...patch } : g)));
  const selected = p.graphics.find((g) => g.id === p.selectedId);

  return (
    <section>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="label">{t("editor.graphics")}</span>
        <div className="flex gap-1">
          <button
            type="button"
            className="btn px-2 py-1 text-xs text-ai"
            title={t("editor.suggestHint")}
            disabled={suggest.isPending}
            onClick={() => suggest.mutate()}
          >
            {t("editor.suggest")}
          </button>
          <button type="button" className="btn px-2 py-1 text-xs" onClick={p.onOpenLibrary}>
            {t("editor.addGraphic")}
          </button>
        </div>
      </div>
      {suggest.error && <p className="text-xs text-err">{(suggest.error as Error).message}</p>}
      {proposals > 0 && (
        <div className="mb-2 flex items-center justify-between gap-2 text-xs text-ai">
          <span>{t("editor.proposals", { n: proposals })}</span>
          <button
            type="button"
            className="shrink-0 hover:underline"
            onClick={() => p.onChange(p.graphics.map((g) => ({ ...g, approved: true })))}
          >
            ✓ {t("editor.approveAll")}
          </button>
        </div>
      )}
      {p.graphics.length === 0 && <p className="text-xs text-lo">{t("editor.graphicsEmpty")}</p>}
      <div className="space-y-1">
        {p.graphics.map((g) => {
          const a = p.assets.get(g.asset_id);
          const active = g.id === p.selectedId;
          return (
            <div
              key={g.id}
              className={`rounded border px-2 py-1 ${active ? "border-accent bg-bg-2" : "border-transparent"} ${g.approved ? "" : "text-ai"}`}
            >
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                  onClick={() => p.onSelect(g.id, g.start_ms + Math.min(500, (g.end_ms - g.start_ms) / 2))}
                >
                  {a ? (
                    <img src={assetUrl(a.id, "thumb")} alt="" className="size-8 shrink-0 object-contain" />
                  ) : (
                    <span className="size-8 shrink-0" />
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm">{a?.name ?? "?"}</span>
                    <span className="tc block text-xs text-lo">
                      {formatMs(g.start_ms)}–{formatMs(g.end_ms)}
                      {g.note ? ` · ${g.note}` : ""}
                    </span>
                  </span>
                </button>
                {!g.approved && (
                  <button
                    type="button"
                    className="text-xs hover:underline"
                    onClick={() => update(g.id, { approved: true })}
                  >
                    {t("editor.approve")}
                  </button>
                )}
                <button
                  type="button"
                  title={t("editor.deleteGraphic")}
                  className="text-lo hover:text-err"
                  onClick={() => {
                    p.onChange(p.graphics.filter((x) => x.id !== g.id));
                    if (active) p.onSelect(null);
                  }}
                >
                  ×
                </button>
              </div>
              {active && (
                <GraphicDetails
                  g={g}
                  clockMs={p.clockMs}
                  lengthMs={p.lengthMs}
                  onPatch={(x) => update(g.id, x)}
                />
              )}
            </div>
          );
        })}
      </div>
      {selected && (
        <button
          type="button"
          className="mt-2 w-full text-left text-xs text-mid hover:text-hi"
          onClick={() => {
            p.onDefaults({
              ...p.defaults,
              x: selected.x,
              y: selected.y,
              w: selected.w,
              anim_in: selected.anim_in === "draw" ? p.defaults.anim_in : selected.anim_in,
              anim_out: selected.anim_out,
            });
            setInfo(t("editor.asDefaultDone"));
          }}
        >
          ⌖ {t("editor.asDefault")}
        </button>
      )}
      {info && <p className="text-xs text-ok">{info}</p>}
    </section>
  );
}

function GraphicDetails({
  g,
  clockMs,
  lengthMs,
  onPatch,
}: {
  g: GraphicItem;
  clockMs: number;
  lengthMs: number;
  onPatch: (p: Partial<GraphicItem>) => void;
}) {
  const setTime = (which: "start_ms" | "end_ms", ms: number | null) => {
    if (ms === null) return;
    const v = Math.max(0, Math.min(lengthMs, Math.round(ms)));
    const next = { start_ms: g.start_ms, end_ms: g.end_ms, [which]: v };
    if (next.end_ms - next.start_ms >= 200) onPatch({ [which]: v });
  };
  return (
    <div className="mt-2 space-y-2 pb-1 text-xs">
      <div className="flex items-center gap-1">
        <input
          key={`s${g.start_ms}`}
          className="field tc w-20 py-0.5"
          defaultValue={formatMs(g.start_ms)}
          onBlur={(e) => setTime("start_ms", parseClockMs(e.target.value))}
        />
        <button
          type="button"
          className="btn px-1 py-0.5"
          title={t("editor.startNow")}
          onClick={() => setTime("start_ms", clockMs)}
        >
          ⇤
        </button>
        <span className="text-lo">–</span>
        <input
          key={`e${g.end_ms}`}
          className="field tc w-20 py-0.5"
          defaultValue={formatMs(g.end_ms)}
          onBlur={(e) => setTime("end_ms", parseClockMs(e.target.value))}
        />
        <button
          type="button"
          className="btn px-1 py-0.5"
          title={t("editor.endNow")}
          onClick={() => setTime("end_ms", clockMs)}
        >
          ⇥
        </button>
      </div>
      <div className="flex items-center gap-2">
        <label className="flex-1">
          <span className="label">{t("editor.animIn")}</span>
          <select
            className="field w-full py-0.5"
            value={g.anim_in}
            onChange={(e) => onPatch({ anim_in: e.target.value as GraphicItem["anim_in"] })}
          >
            {ANIM_IN.map((a) => (
              <option key={a} value={a}>
                {t(`editor.anims.${a}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex-1">
          <span className="label">{t("editor.animOut")}</span>
          <select
            className="field w-full py-0.5"
            value={g.anim_out}
            onChange={(e) => onPatch({ anim_out: e.target.value as GraphicItem["anim_out"] })}
          >
            {ANIM_OUT.map((a) => (
              <option key={a} value={a}>
                {t(`editor.anims.${a}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
}
