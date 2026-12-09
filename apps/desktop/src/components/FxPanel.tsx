import { useState } from "react";
import type { FxItem } from "../api/client";
import { t } from "../i18n";
import { FX_KINDS, type FxKind, newFx } from "../lib/fx";
import { formatMs } from "../lib/time";

interface Props {
  fx: FxItem[];
  seams: number[];
  clockMs: number;
  lengthMs: number;
  onChange: (next: FxItem[]) => void;
  onSeek: (ms: number) => void;
}

const STRENGTHS = [0.5, 1, 1.5];

/** A new effect as a reel item (a transition snaps to the nearest cut). */
export function newFxItem(kind: FxKind, atMs: number, seams: number[], lengthMs: number): FxItem {
  const x = newFx(kind, atMs, seams, lengthMs);
  return {
    id: x.id,
    kind,
    start_ms: x.start_ms,
    end_ms: x.end_ms,
    lead_ms: x.lead_ms ?? 0,
    strength: 1,
    direction: "left",
    approved: true,
    note: "",
    change: "",
  };
}

/** Transitions at cuts and picture effects (ADR 0007 §3): burnt into the MP4, markers in Resolve. */
export function FxPanel(p: Props) {
  const [kind, setKind] = useState<FxKind>("whip");
  const proposals = p.fx.filter((x) => !x.approved).length;
  const update = (id: string, patch: Partial<FxItem>) =>
    p.onChange(p.fx.map((x) => (x.id === id ? { ...x, ...patch } : x)));
  const add = () =>
    p.onChange(
      [...p.fx, newFxItem(kind, p.clockMs, p.seams, p.lengthMs)].sort((a, b) => a.start_ms - b.start_ms),
    );
  return (
    <section>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="label">{t("editor.fx.title")}</span>
        <div className="flex gap-1">
          <select
            className="field py-0.5 text-xs"
            value={kind}
            title={t("editor.fx.kindHint")}
            onChange={(e) => setKind(e.target.value as FxKind)}
          >
            {FX_KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`editor.fx.kinds.${k}`)}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn px-2 py-1 text-xs"
            title={t("editor.fx.addHint")}
            onClick={add}
          >
            {t("editor.fx.add")}
          </button>
        </div>
      </div>
      {proposals > 0 && (
        <div className="mb-2 flex items-center justify-between gap-2 text-xs text-ai">
          <span>{t("editor.fx.proposals", { n: proposals })}</span>
          <button
            type="button"
            className="shrink-0 hover:underline"
            onClick={() => p.onChange(p.fx.map((x) => ({ ...x, approved: true })))}
          >
            ✓ {t("editor.approveAll")}
          </button>
        </div>
      )}
      {p.fx.length === 0 && (
        <p className="text-xs text-lo">{t(p.seams.length ? "editor.fx.empty" : "editor.fx.noCuts")}</p>
      )}
      <div className="space-y-1">
        {p.fx.map((x) => {
          const peak = x.start_ms + (x.lead_ms ?? 0);
          return (
            <div
              key={x.id}
              className={`flex items-center gap-2 rounded px-2 py-1 ${x.approved ? "" : "text-ai"}`}
            >
              <button
                type="button"
                className="min-w-0 flex-1 text-left"
                title={x.note || undefined}
                onClick={() => p.onSeek(Math.max(0, x.start_ms - 400))}
              >
                <span className="block truncate text-sm">
                  {t(`editor.fx.kinds.${x.kind}`)}
                  {p.seams.includes(peak) ? ` · ${t("editor.fx.onCut")}` : ""}
                </span>
                <span className="tc block text-xs text-lo">{formatMs(peak)}</span>
              </button>
              <select
                className="field w-16 py-0.5 text-xs"
                title={t("editor.fx.strength")}
                value={String(x.strength ?? 1)}
                onChange={(e) => update(x.id, { strength: Number(e.target.value) })}
              >
                {[...new Set([...STRENGTHS, x.strength ?? 1])]
                  .sort((a, b) => a - b)
                  .map((s) => (
                    <option key={s} value={String(s)}>
                      {Math.round(s * 100)}%
                    </option>
                  ))}
              </select>
              {x.kind === "whip" && (
                <button
                  type="button"
                  className="btn px-1.5 py-0.5 text-xs"
                  title={t("editor.fx.direction")}
                  onClick={() => update(x.id, { direction: x.direction === "right" ? "left" : "right" })}
                >
                  {x.direction === "right" ? "→" : "←"}
                </button>
              )}
              {!x.approved && (
                <button
                  type="button"
                  className="text-xs hover:underline"
                  onClick={() => update(x.id, { approved: true })}
                >
                  {t("editor.approve")}
                </button>
              )}
              <button
                type="button"
                title={t("editor.fx.delete")}
                className="text-lo hover:text-err"
                onClick={() => p.onChange(p.fx.filter((y) => y.id !== x.id))}
              >
                ×
              </button>
            </div>
          );
        })}
      </div>
      <p className="mt-1 text-xs text-lo">{t("editor.fx.resolveNote")}</p>
    </section>
  );
}
