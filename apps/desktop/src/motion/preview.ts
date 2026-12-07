/** Engine adapter for the editor: library files through the Hub API, cached for the session. */

import { assetUrl } from "../api/client";
import { assetImage } from "../lib/assetImages";
import type { AssetSource, ImageLike } from "./types";

const data = new Map<string, unknown>();
const pending = new Set<string>();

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
};
