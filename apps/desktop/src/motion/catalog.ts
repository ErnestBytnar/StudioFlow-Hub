/** The template catalog: one source for the inspector, the assistant's parser (lib/assist)
 * and the AI prompt. The build writes it to dist/motion-catalog.json (vite.config.ts), where
 * the core reads it to check assistant changes and to describe the templates to the LLM. */

import { t } from "../i18n";
import { CLIP_TEMPLATES, FROM_LIBRARY, TEMPLATES } from "./engine";
import { ANIM_IN, ANIM_OUT, IDLE } from "./presets";

/** Where each template lands by default (fractions of the 9:16 frame). */
export const PLACE: Record<string, [number, number]> = {
  price_card: [0.26, 0.13],
  coin_badge: [0.26, 0.14],
  big_number: [0.46, 0.6],
  chart: [0.5, 0.7],
  callout: [0.5, 0.7],
  draw_mark: [0.5, 0.45],
  level_line: [0.46, 0.56],
  hook_title: [0.5, 0.12],
  word_stamp: [0.46, 0.58],
  lower_third: [0.4, 0.74],
  progress_bar: [0.5, 0.004],
  flash: [0.5, 0.5],
  counter: [0.5, 0.58],
  pictograms: [0.5, 0.56],
  breaking: [0.5, 0.2],
  chart_ta: [0.5, 0.64],
  ta_scene: [0.5, 0.64],
  fear_greed: [0.5, 0.62],
  video_card: [0.5, 0.36],
  broll: [0.5, 0.5],
  split: [0.5, 0.5],
};

export interface CatalogParam {
  key: string;
  kind: string;
  label: string;
  default: string | number | boolean | null;
  options?: readonly string[];
  min?: number;
  max?: number;
}

export interface CatalogTemplate {
  id: string;
  name: string;
  hint: string;
  place: [number, number];
  w: number;
  duration_ms: number;
  anim_in: string;
  anim_out: string;
  params: CatalogParam[];
  /** Shows a clip: added without one, it waits for a stock clip found by `query`. */
  clip?: boolean;
}

export interface Catalog {
  version: 1;
  templates: CatalogTemplate[];
  anim_in: readonly string[];
  anim_out: readonly string[];
  idle: readonly string[];
}

export function buildCatalog(): Catalog {
  const templates = Object.values(TEMPLATES)
    // Library templates need a file; clip ones may wait for it (b-roll proposals).
    .filter((tpl) => !FROM_LIBRARY.includes(tpl.id) || CLIP_TEMPLATES.includes(tpl.id))
    .map((tpl) => ({
      id: tpl.id,
      name: t(`motion.templates.${tpl.id}`),
      hint: t(`motion.hints.${tpl.id}`),
      place: PLACE[tpl.id] ?? [0.5, 0.5],
      w: tpl.defaults.w,
      duration_ms: tpl.defaults.duration_ms,
      anim_in: tpl.defaults.anim_in,
      anim_out: tpl.defaults.anim_out,
      params: tpl.params
        .filter((p) => (!p.hidden || p.key === "query") && p.kind !== "asset")
        .map((p) => ({
          key: p.key,
          kind: p.kind,
          label: t(`motion.params.${p.key}`),
          default: p.default,
          ...(p.options ? { options: p.options } : {}),
          ...(p.min !== undefined ? { min: p.min } : {}),
          ...(p.max !== undefined ? { max: p.max } : {}),
        })),
      ...(CLIP_TEMPLATES.includes(tpl.id) ? { clip: true } : {}),
    }));
  return { version: 1, templates, anim_in: ANIM_IN, anim_out: ANIM_OUT, idle: IDLE };
}
