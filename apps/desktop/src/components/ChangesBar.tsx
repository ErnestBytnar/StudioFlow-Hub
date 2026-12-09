import { useEffect, useRef } from "react";
import { api, type Reel } from "../api/client";
import { t } from "../i18n";

/** Where a change set landed: the first item it touched (graphic first, so it can be selected). */
export function changeTarget(reel: Reel, changeId: string): { ms: number; graphicId: string | null } | null {
  const g = reel.graphics.filter((x) => x.change === changeId).sort((a, b) => a.start_ms - b.start_ms)[0];
  // Seek into the graphic, past its entrance, so it is visible and drawn.
  if (g) return { ms: g.start_ms + Math.min(800, (g.end_ms - g.start_ms) / 2), graphicId: g.id };
  const other = [...reel.camera, ...reel.fx]
    .filter((x) => x.change === changeId)
    .map((x) => x.start_ms)
    .sort((a, b) => a - b)[0];
  return other === undefined ? null : { ms: other, graphicId: null };
}

/** Proposed change sets (assistant, AI): approve (A), reject (X), undo the last one (Ctrl+Z).
 * A new proposal is shown right away: the preview jumps to it and its graphic is selected. */
export function ChangesBar({
  reel,
  onShow,
}: {
  reel: Reel;
  onShow: (ms: number, graphicId: string | null) => void;
}) {
  const pending = (reel.changes ?? []).filter((c) => c.status === "proposed").reverse();
  const undoable = (reel.changes ?? []).some((c) => c.status !== "rejected");
  const newest = pending[0];
  const show = (changeId: string) => {
    const at = changeTarget(reel, changeId);
    if (at) onShow(at.ms, at.graphicId);
  };
  const seen = useRef<Set<string> | null>(null);
  useEffect(() => {
    const all = reel.changes ?? [];
    if (seen.current === null) {
      seen.current = new Set(all.map((c) => c.id)); // proposals from before opening the reel: no jump
      return;
    }
    const known = seen.current;
    const fresh = all.filter((c) => c.status === "proposed" && !known.has(c.id));
    for (const c of all) known.add(c.id);
    const last = fresh[fresh.length - 1];
    const at = last ? changeTarget(reel, last.id) : null;
    if (at) onShow(at.ms, at.graphicId);
  }, [reel, onShow]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) || el.isContentEditable) return;
      if (e.ctrlKey && e.code === "KeyZ") {
        e.preventDefault();
        api.undoChange(reel.id).catch(() => undefined);
      } else if (!e.ctrlKey && !e.metaKey && !e.altKey && newest) {
        if (e.code === "KeyA") api.approveChange(reel.id, newest.id);
        else if (e.code === "KeyX") api.rejectChange(reel.id, newest.id);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [reel.id, newest]);

  if (!pending.length && !undoable) return null;
  return (
    <div className="mt-1 space-y-1">
      {pending.slice(0, 3).map((c) => (
        <div
          key={c.id}
          className="flex items-center gap-2 rounded border border-ai/40 px-2 py-1 text-xs text-ai"
        >
          <span
            className="min-w-0 flex-1 truncate"
            title={[c.title, c.summary, ...c.notes, ...c.errors].filter(Boolean).join("\n")}
          >
            {t(`assist.sources.${c.source}`)}: {c.summary || c.title}
            {c.errors.length > 0 && (
              <span className="text-warn"> · {t("assist.skipped", { n: c.errors.length })}</span>
            )}
          </span>
          {changeTarget(reel, c.id) && (
            <button
              type="button"
              className="hover:underline"
              title={t("assist.showHint")}
              onClick={() => show(c.id)}
            >
              ◎ {t("assist.show")}
            </button>
          )}
          <button
            type="button"
            className="hover:underline"
            title="A"
            onClick={() => api.approveChange(reel.id, c.id)}
          >
            ✓ {t("assist.approve")}
          </button>
          <button
            type="button"
            className="hover:underline"
            title="X"
            onClick={() => api.rejectChange(reel.id, c.id)}
          >
            ✗ {t("assist.reject")}
          </button>
        </div>
      ))}
      {undoable && (
        <button
          type="button"
          className="text-xs text-lo hover:underline"
          title="Ctrl+Z"
          onClick={() => api.undoChange(reel.id).catch(() => undefined)}
        >
          ↶ {t("assist.undo")}
        </button>
      )}
    </div>
  );
}
