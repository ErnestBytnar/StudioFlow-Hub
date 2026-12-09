import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { type Asset, api, assetUrl, type Brand, type GraphicDefaults, type GraphicItem } from "../api/client";
import { t } from "../i18n";
import { formatMs, parseClockMs } from "../lib/time";
import { PLACE } from "../motion/catalog";
import { brandOf, FROM_LIBRARY, TEMPLATE_IDS, templateOf } from "../motion/engine";
import { ANIM_IN, ANIM_OUT, IDLE } from "../motion/presets";
import type { ParamSpec } from "../motion/types";

/** A library clip shows in a card, full screen or half of the frame; a picture as itself or in
 * half of the frame. The inspector switches between them. */
const CLIP_TEMPLATES = ["video_card", "broll", "split"];
const PICTURE_TEMPLATES = ["image", "split"];

/** A new graphic of ``template`` at the playhead, with the template's defaults. */
export function newGraphic(
  template: string,
  d: GraphicDefaults,
  atMs: number,
  lengthMs: number,
  extra: Partial<GraphicItem> = {},
): GraphicItem {
  const tpl = templateOf(template);
  const whole = template === "progress_bar";
  const duration = template === "image" ? d.duration_ms : tpl.defaults.duration_ms;
  const start = whole ? 0 : Math.max(0, Math.min(Math.round(atMs), lengthMs - 300));
  const [x, y] = template === "image" ? [d.x, d.y] : (PLACE[template] ?? [0.5, 0.5]);
  return {
    id: crypto.randomUUID(),
    template,
    params: Object.fromEntries(tpl.params.map((p) => [p.key, p.default])),
    asset_id: null,
    start_ms: start,
    end_ms: whole ? lengthMs : Math.min(lengthMs, start + duration),
    x,
    y,
    w: template === "image" ? d.w : tpl.defaults.w,
    rotation: tpl.defaults.rotation ?? 0,
    anim_in: (template === "image" ? d.anim_in : tpl.defaults.anim_in) as GraphicItem["anim_in"],
    anim_out: (template === "image" ? d.anim_out : tpl.defaults.anim_out) as GraphicItem["anim_out"],
    idle: "auto",
    approved: true,
    note: "",
    ...extra,
    change: extra.change ?? "",
  };
}

/** A library file placed on the reel: live chart, coin badge or picture. */
export function graphicFromAsset(
  asset: Asset,
  d: GraphicDefaults,
  atMs: number,
  lengthMs: number,
): GraphicItem {
  if (asset.kind === "chart") {
    if (asset.layers.includes("data") && asset.source?.ohlc) {
      return newGraphic("chart_ta", d, atMs, lengthMs, { asset_id: asset.id, params: { title: "" } });
    }
    if (asset.layers.includes("data")) {
      const title = asset.name.split(" – ")[0];
      return newGraphic("chart", d, atMs, lengthMs, { asset_id: asset.id, params: { title, period: "" } });
    }
    return newGraphic("image", d, atMs, lengthMs, {
      asset_id: asset.id,
      x: 0.5,
      y: 0.5,
      w: 0.86,
      anim_in: "draw",
      end_ms: Math.min(lengthMs, Math.round(atMs) + 4500),
    });
  }
  if (asset.kind === "video") {
    return newGraphic("video_card", d, atMs, lengthMs, { asset_id: asset.id });
  }
  if (asset.kind === "logo") {
    const m = /^(.*?)\s*\(([^)]+)\)\s*$/.exec(asset.name);
    const params = { symbol: (m?.[2] ?? asset.name).toUpperCase(), name: m?.[1] ?? "" };
    return newGraphic("coin_badge", d, atMs, lengthMs, { asset_id: asset.id, params });
  }
  if (String(asset.source?.key ?? "").startsWith("cutout:")) {
    // A photo without background reads best as a sticker with a white outline.
    return newGraphic("image", d, atMs, lengthMs, { asset_id: asset.id, params: { outline: "white" } });
  }
  return newGraphic("image", d, atMs, lengthMs, { asset_id: asset.id });
}

/** A b-roll proposal gets the picked library file: a clip keeps the proposal's template, a photo
 * goes into the split half or becomes a picture in the card's place. Picking approves it. */
export function fillGraphic(g: GraphicItem, asset: Asset): GraphicItem {
  const params = { ...(g.params ?? {}), query: "" };
  if (asset.kind === "video") return { ...g, asset_id: asset.id, params, approved: true };
  if (g.template === "split")
    return { ...g, asset_id: asset.id, params: { ...params, media: "image" }, approved: true };
  return {
    ...g,
    template: "image",
    asset_id: asset.id,
    params: {},
    approved: true,
    anim_in: "pop",
    anim_out: "fade",
  };
}

/** Short text describing a graphic in the list. */
function summary(g: GraphicItem, assets: Map<string, Asset>): string {
  const p = g.params ?? {};
  const main = p.text ?? p.value ?? p.price ?? p.title ?? p.symbol;
  if (main) return String(main).replace(/\*/g, "");
  return g.asset_id ? (assets.get(g.asset_id)?.name ?? "") : "";
}

interface Props {
  reelId: string;
  graphics: GraphicItem[];
  assets: Map<string, Asset>;
  selectedId: string | null;
  clockMs: number;
  lengthMs: number;
  defaults: GraphicDefaults;
  brand: Brand;
  onSelect: (id: string | null, seekMs?: number) => void;
  onChange: (next: GraphicItem[]) => void;
  onOpenLibrary: () => void;
  /** Opens the library on b-roll search for a proposal that has no clip yet. */
  onFindBroll?: (graphicId: string, query: string) => void;
  onDefaults: (d: GraphicDefaults) => void;
  onBrand: (b: Brand) => void;
}

export function GraphicsPanel(p: Props) {
  const [info, setInfo] = useState("");
  const [picker, setPicker] = useState(false);
  const suggest = useMutation({ mutationFn: () => api.suggestGraphics(p.reelId) });
  const proposals = p.graphics.filter((g) => !g.approved).length;
  const update = (id: string, patch: Partial<GraphicItem>) =>
    p.onChange(p.graphics.map((g) => (g.id === id ? { ...g, ...patch } : g)));
  const selected = p.graphics.find((g) => g.id === p.selectedId);
  const add = (g: GraphicItem) => {
    p.onChange([...p.graphics, g].sort((a, b) => a.start_ms - b.start_ms));
    p.onSelect(g.id, g.start_ms + Math.min(600, (g.end_ms - g.start_ms) / 2));
    setPicker(false);
  };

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
          <button
            type="button"
            className={`btn px-2 py-1 text-xs ${picker ? "border-accent" : ""}`}
            onClick={() => setPicker((v) => !v)}
          >
            {t("editor.addGraphic")}
          </button>
        </div>
      </div>
      {picker && (
        <div className="mb-2 grid grid-cols-2 gap-1 rounded border border-line bg-bg-2 p-2">
          {TEMPLATE_IDS.filter((id) => !FROM_LIBRARY.includes(id)).map((id) => (
            <button
              key={id}
              type="button"
              className="rounded px-2 py-1.5 text-left hover:bg-bg-1"
              title={t(`motion.hints.${id}`)}
              onClick={() => add(newGraphic(id, p.defaults, p.clockMs, p.lengthMs))}
            >
              <span className="block text-sm">{t(`motion.templates.${id}`)}</span>
              <span className="block truncate text-xs text-lo">{t(`motion.hints.${id}`)}</span>
            </button>
          ))}
          <button
            type="button"
            className="col-span-2 rounded px-2 py-1.5 text-left text-sm hover:bg-bg-1"
            onClick={() => {
              setPicker(false);
              p.onOpenLibrary();
            }}
          >
            🖼 {t("motion.fromLibrary")}
          </button>
        </div>
      )}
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
          const a = g.asset_id ? p.assets.get(g.asset_id) : undefined;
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
                  onClick={() => p.onSelect(g.id, g.start_ms + Math.min(600, (g.end_ms - g.start_ms) / 2))}
                >
                  {a ? (
                    <img src={assetUrl(a.id, "thumb")} alt="" className="size-8 shrink-0 object-contain" />
                  ) : (
                    <span className="grid size-8 shrink-0 place-items-center rounded bg-bg-2 text-[10px] text-mid">
                      {t(`motion.short.${g.template}`)}
                    </span>
                  )}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm">
                      {t(`motion.templates.${g.template}`)}
                      {summary(g, p.assets) ? ` · ${summary(g, p.assets)}` : ""}
                    </span>
                    <span className="tc block truncate text-xs text-lo">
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
                <Inspector
                  g={g}
                  asset={a}
                  clockMs={p.clockMs}
                  lengthMs={p.lengthMs}
                  onPatch={(x) => update(g.id, x)}
                  onFind={p.onFindBroll ? (q) => p.onFindBroll?.(g.id, q) : undefined}
                  onDuplicate={() => {
                    const len = g.end_ms - g.start_ms;
                    const start = Math.min(Math.max(0, p.lengthMs - len), Math.round(p.clockMs));
                    add({
                      ...g,
                      id: crypto.randomUUID(),
                      start_ms: start,
                      end_ms: start + len,
                      approved: true,
                    });
                  }}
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
      <BrandPanel brand={p.brand} onChange={p.onBrand} />
    </section>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: the control is passed as children
    <label className="flex items-center justify-between gap-2">
      <span className="shrink-0 text-mid">{label}</span>
      {children}
    </label>
  );
}

function ParamField({
  spec,
  value,
  onChange,
}: {
  spec: ParamSpec;
  value: unknown;
  onChange: (v: unknown) => void;
}) {
  const label = t(`motion.params.${spec.key}`);
  if (spec.kind === "bool") {
    return (
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={value !== false} onChange={(e) => onChange(e.target.checked)} />
        <span className="text-mid">{label}</span>
      </label>
    );
  }
  if (spec.kind === "select") {
    return (
      <Row label={label}>
        <select
          className="field w-40 py-0.5"
          value={String(value ?? spec.default)}
          onChange={(e) => onChange(e.target.value)}
        >
          {(spec.options ?? []).map((o) => (
            <option key={o} value={o}>
              {t(`motion.opts.${o}`)}
            </option>
          ))}
        </select>
      </Row>
    );
  }
  if (spec.kind === "number") {
    return (
      <Row label={label}>
        <input
          type="range"
          className="w-40"
          min={spec.min}
          max={spec.max}
          step={spec.step}
          value={Number(value ?? spec.default)}
          onChange={(e) => onChange(Number(e.target.value))}
        />
      </Row>
    );
  }
  if (spec.kind === "textarea") {
    return (
      <div>
        <span className="text-mid">{label}</span>
        <textarea
          key={String(value)}
          className="field mt-0.5 w-full py-1"
          rows={2}
          defaultValue={String(value ?? "")}
          onBlur={(e) => onChange(e.target.value)}
        />
        <span className="text-lo">{t("motion.highlightHint")}</span>
      </div>
    );
  }
  return (
    <Row label={label}>
      <input
        key={String(value)}
        className="field w-40 py-0.5"
        defaultValue={String(value ?? "")}
        onBlur={(e) => onChange(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
      />
    </Row>
  );
}

function Inspector({
  g,
  asset,
  clockMs,
  lengthMs,
  onPatch,
  onDuplicate,
  onFind,
}: {
  g: GraphicItem;
  asset: Asset | undefined;
  clockMs: number;
  lengthMs: number;
  onPatch: (p: Partial<GraphicItem>) => void;
  onDuplicate: () => void;
  onFind?: (query: string) => void;
}) {
  const tpl = templateOf(g.template);
  const params = g.params ?? {};
  const setTime = (which: "start_ms" | "end_ms", ms: number | null) => {
    if (ms === null) return;
    const v = Math.max(0, Math.min(lengthMs, Math.round(ms)));
    const next = { start_ms: g.start_ms, end_ms: g.end_ms, [which]: v };
    if (next.end_ms - next.start_ms >= 200) onPatch({ [which]: v });
  };
  const switchable =
    asset?.kind === "video" ? CLIP_TEMPLATES : asset?.kind === "image" ? PICTURE_TEMPLATES : [];
  const switchTemplate = (id: string, extra: Partial<GraphicItem> = {}, set: Record<string, string> = {}) => {
    const next = templateOf(id);
    const keep = Object.fromEntries(
      next.params.map((s) => [
        s.key,
        set[s.key] ?? (params[s.key] !== undefined ? params[s.key] : s.default),
      ]),
    );
    onPatch({
      template: id,
      params: keep,
      w: next.defaults.w,
      anim_in: next.defaults.anim_in as GraphicItem["anim_in"],
      anim_out: next.defaults.anim_out as GraphicItem["anim_out"],
      rotation: next.defaults.rotation ?? 0,
      ...extra,
    });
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
        <button
          type="button"
          className="btn ml-auto px-1.5 py-0.5"
          title={t("motion.duplicate")}
          onClick={onDuplicate}
        >
          ⧉
        </button>
      </div>
      {!g.asset_id && CLIP_TEMPLATES.includes(g.template) && onFind && (
        <div className="space-y-1 rounded border border-ai/40 p-2">
          <span className="block text-ai">{t("motion.needsClip")}</span>
          <button
            type="button"
            className="btn w-full text-xs"
            onClick={() => onFind(String(params.query ?? ""))}
          >
            🔎 {params.query ? t("motion.findBroll", { query: String(params.query) }) : t("motion.findClip")}
          </button>
        </div>
      )}
      {switchable.includes(g.template) && (
        <Row label={t("motion.template")}>
          <select
            className="field w-40 py-0.5"
            value={g.template}
            onChange={(e) => {
              const id = e.target.value;
              const [x, y] = id === "image" ? [0.5, 0.5] : (PLACE[id] ?? [0.5, 0.5]);
              const media = asset?.kind === "video" ? "video" : "image";
              switchTemplate(id, { x, y }, id === "split" ? { media } : {});
            }}
          >
            {switchable.map((id) => (
              <option key={id} value={id}>
                {t(`motion.templates.${id}`)}
              </option>
            ))}
          </select>
        </Row>
      )}
      {!asset && (
        <Row label={t("motion.template")}>
          <select
            className="field w-40 py-0.5"
            value={g.template}
            onChange={(e) => switchTemplate(e.target.value)}
          >
            {TEMPLATE_IDS.filter((id) => !FROM_LIBRARY.includes(id)).map((id) => (
              <option key={id} value={id}>
                {t(`motion.templates.${id}`)}
              </option>
            ))}
          </select>
        </Row>
      )}
      {tpl.params
        .filter((spec) => !spec.hidden)
        .map((spec) => (
          <ParamField
            key={spec.key}
            spec={spec}
            value={params[spec.key]}
            onChange={(v) =>
              onPatch({ params: { ...params, [spec.key]: v as string | number | boolean | null } })
            }
          />
        ))}
      <div className="grid grid-cols-3 gap-1">
        <Select
          label={t("editor.animIn")}
          value={g.anim_in}
          options={ANIM_IN}
          prefix="motion.anims"
          onChange={(v) => onPatch({ anim_in: v as GraphicItem["anim_in"] })}
        />
        <Select
          label={t("editor.animOut")}
          value={g.anim_out}
          options={ANIM_OUT}
          prefix="motion.anims"
          onChange={(v) => onPatch({ anim_out: v as GraphicItem["anim_out"] })}
        />
        <Select
          label={t("motion.idle")}
          value={g.idle ?? "auto"}
          options={IDLE}
          prefix="motion.idles"
          onChange={(v) => onPatch({ idle: v as GraphicItem["idle"] })}
        />
      </div>
      <Row label={t("motion.size")}>
        <input
          type="range"
          className="w-40"
          min={0.08}
          max={1.4}
          step={0.01}
          value={g.w}
          onChange={(e) => onPatch({ w: Number(e.target.value) })}
        />
      </Row>
      <Row label={t("motion.rotation")}>
        <input
          type="range"
          className="w-40"
          min={-20}
          max={20}
          step={0.5}
          value={g.rotation ?? 0}
          onChange={(e) => onPatch({ rotation: Number(e.target.value) })}
          onDoubleClick={() => onPatch({ rotation: 0 })}
        />
      </Row>
      <div className="flex gap-1">
        <button type="button" className="btn flex-1 px-1 py-0.5" onClick={() => onPatch({ x: 0.5 })}>
          ↔ {t("motion.centerX")}
        </button>
        <button
          type="button"
          className="btn flex-1 px-1 py-0.5"
          onClick={() =>
            onPatch({
              params: Object.fromEntries(tpl.params.map((s) => [s.key, params[s.key] ?? s.default])),
              anim_in: tpl.defaults.anim_in as GraphicItem["anim_in"],
              anim_out: tpl.defaults.anim_out as GraphicItem["anim_out"],
              idle: "auto",
              rotation: tpl.defaults.rotation ?? 0,
              w: tpl.defaults.w,
            })
          }
        >
          ↺ {t("motion.resetLook")}
        </button>
      </div>
    </div>
  );
}

function Select({
  label,
  value,
  options,
  prefix,
  onChange,
}: {
  label: string;
  value: string;
  options: readonly string[];
  prefix: string;
  onChange: (v: string) => void;
}) {
  const all = options.includes(value) ? options : [value, ...options];
  return (
    <label>
      <span className="label">{label}</span>
      <select className="field w-full py-0.5" value={value} onChange={(e) => onChange(e.target.value)}>
        {all.map((a) => (
          <option key={a} value={a}>
            {t(`${prefix}.${a}`)}
          </option>
        ))}
      </select>
    </label>
  );
}

const COLOR_KEYS = ["accent", "up", "down", "text", "card_color"] as const;

function BrandPanel({ brand, onChange }: { brand: Brand; onChange: (b: Brand) => void }) {
  const b = brandOf(brand) as Brand;
  const set = (patch: Partial<Brand>) => onChange({ ...b, ...patch });
  return (
    <details className="mt-3 rounded border border-line px-2 py-1">
      <summary className="cursor-pointer text-sm">{t("motion.brand.title")}</summary>
      <div className="mt-2 space-y-1.5 pb-1 text-xs">
        <p className="text-lo">{t("motion.brand.hint")}</p>
        <div className="grid grid-cols-5 gap-1">
          {COLOR_KEYS.map((k) => (
            <label key={k} className="flex flex-col items-center gap-0.5" title={t(`motion.brand.${k}`)}>
              <input
                type="color"
                className="h-7 w-full cursor-pointer rounded border border-line bg-transparent"
                value={b[k]}
                onChange={(e) => set({ [k]: e.target.value.toUpperCase() } as Partial<Brand>)}
              />
              <span className="truncate text-[10px] text-mid">{t(`motion.brand.${k}`)}</span>
            </label>
          ))}
        </div>
        <Row label={t("motion.brand.card")}>
          <select
            className="field w-40 py-0.5"
            value={b.card}
            onChange={(e) => set({ card: e.target.value as Brand["card"] })}
          >
            {(["glass", "solid", "neon", "minimal"] as const).map((c) => (
              <option key={c} value={c}>
                {t(`motion.brand.cards.${c}`)}
              </option>
            ))}
          </select>
        </Row>
        <Row label={t("motion.brand.font_display")}>
          <select
            className="field w-40 py-0.5"
            value={b.font_display}
            onChange={(e) => set({ font_display: e.target.value as Brand["font_display"] })}
          >
            {(["Montserrat", "Inter", "Bebas Neue"] as const).map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </Row>
        <Row label={t("motion.brand.font_body")}>
          <select
            className="field w-40 py-0.5"
            value={b.font_body}
            onChange={(e) => set({ font_body: e.target.value as Brand["font_body"] })}
          >
            {(["Inter", "Montserrat"] as const).map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </Row>
        {(["radius", "glow", "shadow"] as const).map((k) => (
          <Row key={k} label={t(`motion.brand.${k}`)}>
            <input
              type="range"
              className="w-40"
              min={0}
              max={1}
              step={0.05}
              value={b[k]}
              onChange={(e) => set({ [k]: Number(e.target.value) } as Partial<Brand>)}
            />
          </Row>
        ))}
      </div>
    </details>
  );
}
