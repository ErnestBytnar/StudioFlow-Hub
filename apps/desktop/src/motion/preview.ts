/** Engine adapter for the editor: library files through the Hub API, cached for the session. */

import { assetUrl } from "../api/client";
import { assetImage } from "../lib/assetImages";
import type { AssetSource, ImageLike } from "./types";

const data = new Map<string, unknown>();
const pending = new Set<string>();

interface Clip {
  el: HTMLVideoElement;
  ready: boolean;
  lastAsk: number;
  lastMs: number;
  idle: number;
}
const clips = new Map<string, Clip>();

/** Shortest distance between two clip times on a loop of ``len`` seconds. */
const loopGap = (a: number, b: number, len: number) => {
  const d = Math.abs(a - b) % len;
  return Math.min(d, len - d);
};

/** Library clip in the editor: one muted <video> per clip. While the editor plays (the engine
 * asks for steadily advancing times) the element plays too and is only corrected when it drifts;
 * when the editor stands still or jumps, the element seeks to the exact time. */
function clipFrame(id: string, ms: number): ImageLike | null {
  let c = clips.get(id);
  if (!c) {
    const el = document.createElement("video");
    el.muted = true;
    el.loop = true;
    el.playsInline = true;
    el.preload = "auto";
    el.src = assetUrl(id, "main");
    const clip: Clip = { el, ready: false, lastAsk: 0, lastMs: -1, idle: 0 };
    el.addEventListener("loadeddata", () => {
      clip.ready = true;
    });
    clips.set(id, clip);
    c = clip;
  }
  const el = c.el;
  if (!c.ready || !el.duration || !el.videoWidth) return null;
  const frame = { width: el.videoWidth, height: el.videoHeight, source: el };
  // Motion blur draws a sub-frame a moment earlier: keep the clip where it is.
  if (ms < c.lastMs && c.lastMs - ms < 80) return frame;
  const now = performance.now();
  const len = el.duration;
  const target = (ms / 1000) % len;
  const advancing =
    now - c.lastAsk < 250 && ms > c.lastMs && Math.abs(ms - c.lastMs - (now - c.lastAsk)) < 150;
  if (advancing) {
    if (el.paused) el.play().catch(() => undefined);
    if (loopGap(el.currentTime, target, len) > 0.25) el.currentTime = target;
  } else {
    if (!el.paused) el.pause();
    if (!el.seeking && loopGap(el.currentTime, target, len) > 0.02) el.currentTime = target;
  }
  window.clearTimeout(c.idle);
  c.idle = window.setTimeout(() => el.pause(), 300);
  c.lastAsk = now;
  c.lastMs = ms;
  return frame;
}

export const previewAssets: AssetSource = {
  image(id, role): ImageLike | null {
    const im = assetImage(id, role);
    return im ? { width: im.naturalWidth, height: im.naturalHeight, source: im } : null;
  },
  data(id) {
    if (data.has(id)) return data.get(id) ?? null;
    if (!pending.has(id)) {
      pending.add(id);
      fetch(assetUrl(id, "data"))
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => data.set(id, d))
        .catch(() => data.set(id, null));
    }
    return null;
  },
  video: clipFrame,
};
