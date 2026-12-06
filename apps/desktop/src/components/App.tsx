import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api, token } from "../api/client";
import { useEvents } from "../api/events";
import { t } from "../i18n";
import { useUi } from "../store";
import { CommandPalette } from "./CommandPalette";
import { FormatsView } from "./FormatsView";
import { GraphicsView } from "./GraphicsView";
import { JobDock } from "./JobDock";
import { RadarView } from "./RadarView";
import { ReelsView } from "./ReelsView";
import { SettingsView } from "./SettingsView";
import { StatusBar } from "./StatusBar";

export function App() {
  const qc = useQueryClient();
  useEvents(qc);
  const { view, setView, setPalette, jobsOpen } = useUi();
  useQuery({ queryKey: ["jobs"], queryFn: api.jobs, enabled: !!token });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setPalette]);

  if (!token) {
    return (
      <div className="grid h-full place-items-center text-mid">
        Uruchom StudioFlow skrótem „StudioFlow.bat” – otworzy tę stronę z kluczem sesji.
      </div>
    );
  }

  const nav: { id: typeof view; label: string }[] = [
    { id: "radar", label: t("nav.radar") },
    { id: "reels", label: t("nav.reels") },
    { id: "graphics", label: t("nav.graphics") },
    { id: "formats", label: t("nav.formats") },
    { id: "settings", label: t("nav.settings") },
  ];

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-11 shrink-0 items-center gap-4 border-b border-line bg-bg-1 px-4">
        <span className="font-semibold tracking-wide">
          <span className="text-accent">◉</span> {t("app.name")}
        </span>
        <nav className="flex gap-1">
          {nav.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => setView(n.id)}
              className={`rounded px-3 py-1 ${view === n.id ? "bg-bg-3 text-hi" : "text-mid hover:text-hi"}`}
            >
              {n.label}
            </button>
          ))}
        </nav>
        <button
          type="button"
          className="ml-auto rounded border border-line px-2 py-0.5 text-lo"
          onClick={() => setPalette(true)}
        >
          Ctrl+K
        </button>
        <StatusBar />
      </header>
      <main className="min-h-0 flex-1 overflow-auto">
        {view === "radar" && <RadarView />}
        {view === "reels" && <ReelsView />}
        {view === "graphics" && <GraphicsView />}
        {view === "formats" && <FormatsView />}
        {view === "settings" && <SettingsView />}
      </main>
      {jobsOpen && <JobDock />}
      <CommandPalette />
    </div>
  );
}
