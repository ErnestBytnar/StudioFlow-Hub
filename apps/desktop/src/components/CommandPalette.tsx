import { useQueryClient } from "@tanstack/react-query";
import { Command } from "cmdk";
import { useState } from "react";
import { api } from "../api/client";
import { t } from "../i18n";
import { useUi } from "../store";
import { director, useEffects } from "./EffectsPanel";

export function CommandPalette() {
  const { paletteOpen, setPalette, setView, focusNewReel, focusNewRadar, reelId, radarId, view, toggleJobs } =
    useUi();
  const qc = useQueryClient();
  const { data: effects = [] } = useEffects();
  const [search, setSearch] = useState("");
  const run = (fn: () => void) => () => {
    setPalette(false);
    fn();
  };
  const render = (target: "express" | "resolve") => {
    if (reelId) api.render(reelId, target).then(() => qc.invalidateQueries({ queryKey: ["jobs"] }));
  };
  return (
    <Command.Dialog
      open={paletteOpen}
      onOpenChange={setPalette}
      label="Paleta poleceń"
      className="fixed left-1/2 top-24 z-50 w-[520px] -translate-x-1/2 overflow-hidden rounded-lg border border-line bg-bg-1 shadow-2xl"
    >
      <Command.Input
        value={search}
        onValueChange={setSearch}
        placeholder={t("palette.placeholder")}
        className="w-full border-b border-line bg-transparent px-4 py-3 outline-none"
      />
      <Command.List className="max-h-80 overflow-auto p-1">
        <Command.Empty className="px-3 py-2 text-lo">{t("palette.empty")}</Command.Empty>
        {[
          { label: t("palette.newRadar"), fn: focusNewRadar },
          { label: t("palette.newReel"), fn: focusNewReel },
          { label: t("palette.goRadar"), fn: () => setView("radar") },
          { label: t("palette.goReels"), fn: () => setView("reels") },
          { label: t("palette.goGraphics"), fn: () => setView("graphics") },
          { label: t("palette.goFormats"), fn: () => setView("formats") },
          { label: t("palette.goSettings"), fn: () => setView("settings") },
          { label: t("palette.toggleJobs"), fn: toggleJobs },
          ...(radarId && view === "radar"
            ? [
                {
                  label: t("palette.rankAgain"),
                  fn: () =>
                    api
                      .rankRadar(radarId, { confirm_cost: false, again: true })
                      .catch((e: Error) => window.alert(e.message)),
                },
              ]
            : []),
          ...(reelId
            ? [
                { label: t("palette.renderExpress"), fn: () => render("express") },
                { label: t("palette.sendResolve"), fn: () => render("resolve") },
                { label: t("palette.suggestGraphics"), fn: () => api.suggestGraphics(reelId) },
                { label: t("palette.roughCut"), fn: () => api.roughCut(reelId) },
                {
                  label: t("palette.cameraHere"),
                  fn: () => window.dispatchEvent(new Event("sf:camera-here")),
                },
                { label: t("palette.fxHere"), fn: () => window.dispatchEvent(new Event("sf:fx-here")) },
                { label: t("palette.reroll"), fn: () => window.dispatchEvent(new Event("sf:reroll")) },
                { label: t("palette.director"), fn: () => director(reelId, 0) },
                ...(search.trim().length >= 3
                  ? [
                      {
                        label: t("palette.assist", { text: search.trim() }),
                        fn: () =>
                          window.dispatchEvent(new CustomEvent("sf:assist", { detail: search.trim() })),
                      },
                    ]
                  : []),
                ...[{ id: "", name: t("editor.effects.house") }, ...effects].map((e) => ({
                  label: t("palette.recipe", { name: e.name }),
                  fn: () => window.dispatchEvent(new CustomEvent("sf:recipe", { detail: e.id })),
                })),
              ]
            : []),
        ].map((item) => (
          <Command.Item
            key={item.label}
            onSelect={run(item.fn)}
            className="cursor-pointer rounded px-3 py-2 data-[selected=true]:bg-bg-3"
          >
            {item.label}
          </Command.Item>
        ))}
      </Command.List>
    </Command.Dialog>
  );
}
