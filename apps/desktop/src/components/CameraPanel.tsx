import { api, type CameraMove } from "../api/client";
import { t } from "../i18n";
import { formatMs } from "../lib/time";

interface Props {
  reelId: string;
  camera: CameraMove[];
  clockMs: number;
  lengthMs: number;
  onChange: (next: CameraMove[]) => void;
  onSeek: (ms: number) => void;
}

const ZOOMS = [1.08, 1.12, 1.18, 1.25, 1.35, 1.5];

/** A punch-in at ``atMs`` (reel), clamped to the reel and kept off other moves. */
export function newCameraMove(atMs: number, lengthMs: number): CameraMove {
  const start = Math.max(0, Math.min(Math.round(atMs), lengthMs - 1000));
  return {
    id: crypto.randomUUID(),
    start_ms: start,
    end_ms: Math.min(lengthMs, start + 1600),
    zoom: 1.18,
    ease_in_ms: 300,
    ease_out_ms: 450,
    target: "speaker",
    focus_x: null,
    focus_y: null,
    approved: true,
    note: "",
    change: "",
  };
}

/** Camera moves of the reel (ADR 0007): smooth zooms in the MP4, a jump zoom in Resolve. */
export function CameraPanel(p: Props) {
  const proposals = p.camera.filter((c) => !c.approved).length;
  const update = (id: string, patch: Partial<CameraMove>) =>
    p.onChange(p.camera.map((c) => (c.id === id ? { ...c, ...patch } : c)));
  return (
    <section>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="label">{t("editor.camera.title")}</span>
        <div className="flex gap-1">
          <button
            type="button"
            className="btn px-2 py-1 text-xs text-ai"
            title={t("editor.camera.suggestHint")}
            onClick={() => api.suggestGraphics(p.reelId)}
          >
            {t("editor.suggest")}
          </button>
          <button
            type="button"
            className="btn px-2 py-1 text-xs"
            title={t("editor.camera.addHint")}
            onClick={() =>
              p.onChange(
                [...p.camera, newCameraMove(p.clockMs, p.lengthMs)].sort((a, b) => a.start_ms - b.start_ms),
              )
            }
          >
            {t("editor.camera.add")}
          </button>
        </div>
      </div>
      {proposals > 0 && (
        <div className="mb-2 flex items-center justify-between gap-2 text-xs text-ai">
          <span>{t("editor.camera.proposals", { n: proposals })}</span>
          <button
            type="button"
            className="shrink-0 hover:underline"
            onClick={() => p.onChange(p.camera.map((c) => ({ ...c, approved: true })))}
          >
            ✓ {t("editor.approveAll")}
          </button>
        </div>
      )}
      {p.camera.length === 0 && <p className="text-xs text-lo">{t("editor.camera.empty")}</p>}
      <div className="space-y-1">
        {p.camera.map((c) => (
          <div
            key={c.id}
            className={`flex items-center gap-2 rounded px-2 py-1 ${c.approved ? "" : "text-ai"}`}
          >
            <button
              type="button"
              className="min-w-0 flex-1 text-left"
              title={c.note || undefined}
              onClick={() => p.onSeek(c.start_ms)}
            >
              <span className="block truncate text-sm">
                {t(c.target === "chart" ? "editor.camera.chart" : "editor.camera.speaker")}
                {c.note ? ` · ${c.note}` : ""}
              </span>
              <span className="tc block text-xs text-lo">
                {formatMs(c.start_ms)}–{formatMs(c.end_ms)}
              </span>
            </button>
            <select
              className="field w-20 py-0.5 text-xs"
              title={t("editor.camera.zoom")}
              value={String(c.zoom)}
              onChange={(e) => update(c.id, { zoom: Number(e.target.value) })}
            >
              {[...new Set([...ZOOMS, c.zoom])]
                .sort((a, b) => a - b)
                .map((z) => (
                  <option key={z} value={String(z)}>
                    {Math.round(z * 100)}%
                  </option>
                ))}
            </select>
            <select
              className="field w-20 py-0.5 text-xs"
              title={t("editor.camera.target")}
              value={c.target}
              onChange={(e) => update(c.id, { target: e.target.value as CameraMove["target"] })}
            >
              <option value="speaker">{t("editor.camera.speaker")}</option>
              <option value="chart">{t("editor.camera.chart")}</option>
            </select>
            {!c.approved && (
              <button
                type="button"
                className="text-xs hover:underline"
                onClick={() => update(c.id, { approved: true })}
              >
                {t("editor.approve")}
              </button>
            )}
            <button
              type="button"
              title={t("editor.camera.delete")}
              className="text-lo hover:text-err"
              onClick={() => p.onChange(p.camera.filter((x) => x.id !== c.id))}
            >
              ×
            </button>
          </div>
        ))}
      </div>
      <p className="mt-1 text-xs text-lo">{t("editor.camera.resolveNote")}</p>
    </section>
  );
}
