import { create } from "zustand";
import { initialRadarId, initialReelId, initialView } from "./api/client";

export type View = "radar" | "reels" | "graphics" | "formats" | "settings";

interface UiState {
  view: View;
  reelId: string | null;
  paletteOpen: boolean;
  jobsOpen: boolean;
  connected: boolean;
  newReelFocus: number;
  radarId: string | null;
  newRadarFocus: number;
  openRadar: (id: string | null) => void;
  focusNewRadar: () => void;
  setView: (v: View) => void;
  openReel: (id: string | null) => void;
  setPalette: (open: boolean) => void;
  toggleJobs: () => void;
  setConnected: (c: boolean) => void;
  focusNewReel: () => void;
}

export const useUi = create<UiState>((set) => ({
  view: (initialRadarId
    ? "radar"
    : ["radar", "reels", "graphics", "formats", "settings"].includes(initialView ?? "")
      ? initialView
      : "reels") as View,
  reelId: initialReelId,
  paletteOpen: false,
  jobsOpen: true,
  connected: false,
  newReelFocus: 0,
  radarId: initialRadarId,
  newRadarFocus: 0,
  openRadar: (radarId) => set({ radarId, view: "radar" }),
  focusNewRadar: () => set((s) => ({ view: "radar", radarId: null, newRadarFocus: s.newRadarFocus + 1 })),
  setView: (view) => set({ view }),
  openReel: (reelId) => set({ reelId, view: "reels" }),
  setPalette: (paletteOpen) => set({ paletteOpen }),
  toggleJobs: () => set((s) => ({ jobsOpen: !s.jobsOpen })),
  setConnected: (connected) => set({ connected }),
  focusNewReel: () => set((s) => ({ view: "reels", reelId: null, newReelFocus: s.newReelFocus + 1 })),
}));
