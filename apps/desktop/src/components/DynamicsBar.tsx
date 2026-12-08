import { api } from "../api/client";
import { t } from "../i18n";
import type { Dynamics } from "../lib/dynamics";
import { formatMs } from "../lib/time";

interface Props {
  reelId: string;
  lengthMs: number;
  dynamics: Dynamics;
  onSeek: (ms: number) => void;
}

/** "Puste miejsca": still stretches over the reel's time line in orange, one click to fill them. */
export function DynamicsBar({ reelId, lengthMs, dynamics, onSeek }: Props) {
  if (lengthMs <= 0) return null;
  const { gaps, everyMs } = dynamics;
  const pct = (ms: number) => `${(100 * ms) / lengthMs}%`;
  return (
    <div className="mt-1">
      <div className="relative h-1.5 w-full rounded bg-bg-2" title={t("editor.dynamics.hint")}>
        {gaps.map((g) => (
          <button
            key={g.start_ms}
            type="button"
            className="absolute inset-y-0 rounded bg-warn"
            style={{ left: pct(g.start_ms), width: pct(g.end_ms - g.start_ms) }}
            title={`${formatMs(g.start_ms)}–${formatMs(g.end_ms)}`}
            onClick={() => onSeek(g.start_ms)}
          />
        ))}
      </div>
      <div className="mt-0.5 flex items-center justify-between gap-2 text-xs text-lo">
        <span>
          {t("editor.dynamics.every", { s: (everyMs / 1000).toFixed(1).replace(".", ",") })}
          {gaps.length > 0 && (
            <span className="text-warn"> · {t("editor.dynamics.gaps", { n: gaps.length })}</span>
          )}
        </span>
        {gaps.length > 0 && (
          <button
            type="button"
            className="text-ai hover:underline"
            title={t("editor.dynamics.fillHint")}
            onClick={() =>
              api.suggestGraphics(reelId, {
                ranges: gaps.map((g): [number, number] => [g.start_ms, g.end_ms]),
              })
            }
          >
            {t("editor.dynamics.fill")}
          </button>
        )}
      </div>
    </div>
  );
}
