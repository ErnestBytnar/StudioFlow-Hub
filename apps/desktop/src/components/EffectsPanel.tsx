import { useQuery } from "@tanstack/react-query";
import { api, type Effect, type ReelSpec } from "../api/client";
import { t } from "../i18n";

const STILL = [1500, 2000, 3000, 4000, 5000, 8000];

/** Proposals again with new variants (same content, same moments). */
export function reroll(reelId: string, spec: ReelSpec) {
  return api.suggestGraphics(reelId, {
    recipe: spec.graphics.recipe ?? "",
    temperature: spec.graphics.temperature ?? 0.3,
    reroll: true,
  });
}

/** Apply an effects recipe: proposals in the AI colour, the recipe remembered on the reel. */
export function applyRecipe(reelId: string, spec: ReelSpec, recipe: string, onSpec: (s: ReelSpec) => void) {
  onSpec({ ...spec, graphics: { ...spec.graphics, recipe } });
  return api.suggestGraphics(reelId, { recipe, temperature: spec.graphics.temperature ?? 0.3 });
}

export function useEffects() {
  return useQuery({ queryKey: ["effects"], queryFn: api.effects, staleTime: Number.POSITIVE_INFINITY });
}

interface Props {
  reelId: string;
  spec: ReelSpec;
  variant: number;
  clockMs: number;
  onSpec: (s: ReelSpec) => void;
}

/** "✨ Dopracuj z AI": the whole reel through the assistant in director mode, after the cost is shown. */
export async function director(reelId: string, clockMs: number) {
  try {
    const body = { text: "", mode: "director" as const, clock_ms: Math.round(clockMs) };
    const est = await api.assistEstimate(reelId, body);
    const cost = est.free ? "0 zł" : est.cost_pln === null ? t("assist.unknownCost") : `≈${est.cost_pln} zł`;
    const who = t(`assist.providers.${est.provider}`);
    if (!window.confirm(t("assist.directorConfirm", { who, cost }))) return;
    await api.assist(reelId, { ...body, confirm_cost: true });
  } catch (e) {
    window.alert((e as Error).message);
  }
}

/** Effects recipes (ADR 0007 §9) and variety (§7): one click for a whole look. */
export function EffectsPanel({ reelId, spec, variant, clockMs, onSpec }: Props) {
  const { data: effects = [] } = useEffects();
  const g = spec.graphics;
  const current = g.recipe ?? "";
  const temp = g.temperature ?? 0.3;
  const min = effects.find((e) => e.id === current)?.temperature_min ?? 0;
  const cards: Pick<Effect, "id" | "name" | "icon" | "description">[] = [
    { id: "", name: t("editor.effects.house"), icon: "🏠", description: t("editor.effects.houseHint") },
    ...effects,
  ];
  const setGraphics = (patch: Partial<ReelSpec["graphics"]>) =>
    onSpec({ ...spec, graphics: { ...g, ...patch } });
  return (
    <section>
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className="label">{t("editor.effects.title")}</span>
        <span className="flex-1" />
        <button
          type="button"
          className="btn px-2 py-1 text-xs text-ai"
          title={t("assist.directorHint")}
          onClick={() => director(reelId, clockMs)}
        >
          ✨ {t("assist.director")}
        </button>
        <button
          type="button"
          className="btn px-2 py-1 text-xs text-ai"
          title={
            Math.max(temp, min) <= 0.02 ? t("editor.effects.rerollStill") : t("editor.effects.rerollHint")
          }
          onClick={() => reroll(reelId, spec)}
        >
          🎲 {t("editor.effects.reroll")}
        </button>
      </div>
      <div className="grid grid-cols-2 gap-1">
        {cards.map((e) => (
          <button
            key={e.id}
            type="button"
            title={e.description}
            className={`rounded border px-2 py-1.5 text-left hover:bg-bg-2 ${
              e.id === current ? "border-accent bg-bg-2" : "border-line"
            }`}
            onClick={() => applyRecipe(reelId, spec, e.id, onSpec)}
          >
            <span className="block truncate text-sm">
              {e.icon} {e.name}
            </span>
            <span className="line-clamp-2 block text-xs text-lo">{e.description}</span>
          </button>
        ))}
      </div>
      <label className="mt-2 block text-xs text-mid" title={t("editor.effects.boldHint")}>
        <span className="flex justify-between">
          <span>{t("editor.effects.steady")}</span>
          <span>{t("editor.effects.bold")}</span>
        </span>
        <input
          type="range"
          className="w-full"
          min={0}
          max={1}
          step={0.05}
          value={temp}
          onDoubleClick={() => setGraphics({ temperature: 0.3 })}
          onChange={(e) => setGraphics({ temperature: Number(e.target.value) })}
        />
      </label>
      {min > temp && (
        <p className="text-xs text-lo">{t("editor.effects.recipeMin", { n: Math.round(min * 100) })}</p>
      )}
      <div className="mt-1 flex items-center justify-between gap-2 text-xs text-mid">
        <span title={t("editor.effects.stillHint")}>{t("editor.effects.still")}</span>
        <select
          className="field w-24 py-0.5 text-xs"
          value={String(g.max_still_ms ?? 3000)}
          onChange={(e) => setGraphics({ max_still_ms: Number(e.target.value) })}
        >
          {STILL.map((ms) => (
            <option key={ms} value={String(ms)}>
              {t("editor.effects.seconds", { s: String(ms / 1000).replace(".", ",") })}
            </option>
          ))}
        </select>
      </div>
      {variant > 0 && <p className="mt-1 text-xs text-lo">{t("editor.effects.variant", { n: variant })}</p>}
    </section>
  );
}
