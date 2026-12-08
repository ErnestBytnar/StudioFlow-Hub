import { useEffect } from "react";
import { api, type Reel } from "../api/client";
import { t } from "../i18n";

/** Proposed change sets (assistant, AI): approve (A), reject (X), undo the last one (Ctrl+Z). */
export function ChangesBar({ reel }: { reel: Reel }) {
  const pending = (reel.changes ?? []).filter((c) => c.status === "proposed").reverse();
  const undoable = (reel.changes ?? []).some((c) => c.status !== "rejected");
  const newest = pending[0];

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
          <span className="min-w-0 flex-1 truncate" title={[...c.notes, ...c.errors].join("\n") || c.title}>
            {t(`assist.sources.${c.source}`)}: {c.title}
            {c.errors.length > 0 && (
              <span className="text-warn"> · {t("assist.skipped", { n: c.errors.length })}</span>
            )}
          </span>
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
