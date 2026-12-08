import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { type AiCost, api, type Reel } from "../api/client";
import { t } from "../i18n";
import { type ParseCtx, parseCommand } from "../lib/assist/parse";
import { buildCatalog } from "../motion/catalog";
import { useEffects } from "./EffectsPanel";

const HISTORY = "sf.assist.history";
const SAVED = "sf.assist.saved";
const read = (key: string): string[] => {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "[]");
  } catch {
    return [];
  }
};

interface Props {
  reel: Reel;
  clockMs: number;
  lengthMs: number;
  onSeek: (ms: number) => void;
}

/** "Powiedz, co zmienić…" (ADR 0007 §4): known commands go straight to ReelOps (no AI, no cost),
 * the rest to the AI request with its cost shown before Enter. Results are proposals. */
export function AssistBar({ reel, clockMs, lengthMs, onSeek }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<string[]>(() => read(SAVED));
  const [historyAt, setHistoryAt] = useState(-1);
  const { data: effects = [] } = useEffects();
  const names = useMemo(() => Object.fromEntries(buildCatalog().templates.map((x) => [x.id, x.name])), []);
  const ctx: ParseCtx = {
    words: (reel.captions ?? []).flatMap((c) => c.words),
    graphics: reel.graphics,
    clockMs,
    lengthMs,
    recipes: effects,
    names,
  };
  const parsed = text.trim().length >= 3 ? parseCommand(text, ctx) : null;
  const wantsAi = parsed !== null && !parsed.ok && text.trim().length >= 6;

  // The AI estimate, while typing (debounced): who answers and for how much.
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const id = window.setTimeout(() => setDebounced(wantsAi ? text.trim() : ""), 500);
    return () => window.clearTimeout(id);
  }, [text, wantsAi]);
  const estimate = useQuery<AiCost, Error>({
    queryKey: ["assist-estimate", reel.id, debounced],
    queryFn: () => api.assistEstimate(reel.id, { text: debounced, clock_ms: Math.round(clockMs) }),
    enabled: debounced.length >= 6,
    retry: false,
    staleTime: 60_000,
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName) && !el.isContentEditable) {
        e.preventDefault();
        input.current?.focus();
      }
    };
    const onAssist = (e: Event) => {
      const value = (e as CustomEvent<string>).detail;
      setText(value);
      input.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("sf:assist", onAssist);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("sf:assist", onAssist);
    };
  }, []);

  const remember = (value: string) => {
    const list = [value, ...read(HISTORY).filter((x) => x !== value)].slice(0, 50);
    localStorage.setItem(HISTORY, JSON.stringify(list));
  };

  const run = async (value: string) => {
    const command = value.trim();
    if (!command || busy) return;
    setError("");
    const p = parseCommand(command, ctx);
    setBusy(true);
    try {
      if (p.ok && p.ops.length === 1 && p.ops[0].op === "recipe") {
        // Same path as clicking the recipe card: stores the recipe on the reel and proposes in its style.
        window.dispatchEvent(new CustomEvent("sf:recipe", { detail: p.ops[0].recipe }));
      } else if (p.ok) {
        await api.applyChange(reel.id, {
          title: p.title,
          source: "parser",
          ops: { version: 1, ops: p.ops, summary: p.summary },
        });
        onSeek(p.firstMs);
      } else {
        await api.assist(reel.id, { text: command, clock_ms: Math.round(clockMs), confirm_cost: true });
      }
      remember(command);
      setText("");
      setHistoryAt(-1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const assistState = reel.outputs?.assist as
    | { status?: string; error?: string; summary?: string }
    | undefined;
  const save = () => {
    const value = text.trim();
    if (!value) return;
    const next = [value, ...saved.filter((x) => x !== value)].slice(0, 12);
    setSaved(next);
    localStorage.setItem(SAVED, JSON.stringify(next));
  };
  const unsave = (value: string) => {
    const next = saved.filter((x) => x !== value);
    setSaved(next);
    localStorage.setItem(SAVED, JSON.stringify(next));
  };

  let line = "";
  if (parsed?.ok) line = `${t("assist.noAi")} · ${parsed.summary}`;
  else if (wantsAi && estimate.data) {
    const e = estimate.data;
    const who = t(`assist.providers.${e.provider}`);
    const cost = e.free
      ? "0 zł"
      : e.cost_pln === null
        ? t("assist.unknownCost")
        : `≈${String(e.cost_pln).replace(".", ",")} zł`;
    line = `AI · ${who} · ${cost}`;
  } else if (wantsAi && estimate.error) line = estimate.error.message;
  else if (parsed && !parsed.ok && parsed.reason) line = parsed.reason;

  return (
    <div className="mt-2">
      <div className="flex gap-1">
        <input
          ref={input}
          className="field min-w-0 flex-1"
          placeholder={t("assist.placeholder")}
          value={text}
          disabled={busy}
          onChange={(e) => {
            setText(e.target.value);
            setHistoryAt(-1);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") run(text);
            else if (e.key === "Escape") {
              setText("");
              input.current?.blur();
            } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
              const list = read(HISTORY);
              const at = Math.min(list.length - 1, Math.max(-1, historyAt + (e.key === "ArrowUp" ? 1 : -1)));
              setHistoryAt(at);
              setText(at >= 0 ? list[at] : "");
              e.preventDefault();
            }
          }}
        />
        <button type="button" className="btn px-2 text-xs" title={t("assist.saveHint")} onClick={save}>
          ☆
        </button>
      </div>
      <p className={`mt-0.5 min-h-4 text-xs ${parsed?.ok || estimate.data ? "text-ai" : "text-lo"}`}>
        {busy ? t("assist.working") : line || t("assist.hint")}
      </p>
      {error && <p className="text-xs text-err">{error}</p>}
      {assistState?.status === "failed" && <p className="text-xs text-err">{assistState.error}</p>}
      {assistState?.status === "empty" && <p className="text-xs text-lo">AI: {assistState.summary}</p>}
      {saved.length > 0 && (
        <div className="mt-1 flex flex-wrap gap-1">
          {saved.map((s) => (
            <span key={s} className="flex items-center rounded border border-line text-xs">
              <button type="button" className="px-2 py-0.5 hover:bg-bg-2" title={s} onClick={() => run(s)}>
                {s.length > 28 ? `${s.slice(0, 27)}…` : s}
              </button>
              <button type="button" className="px-1 text-lo hover:text-err" onClick={() => unsave(s)}>
                ×
              </button>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
