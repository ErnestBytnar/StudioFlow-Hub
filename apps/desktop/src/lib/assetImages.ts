import { type AssetRole, assetUrl } from "../api/client";

const cache = new Map<string, HTMLImageElement>();

/** Library picture for canvas drawing; null until loaded (files never change, so cache forever). */
export function assetImage(id: string, role: AssetRole): HTMLImageElement | null {
  const key = `${id}/${role}`;
  let im = cache.get(key);
  if (!im) {
    im = new Image();
    im.src = assetUrl(id, role);
    cache.set(key, im);
  }
  return im.complete && im.naturalWidth ? im : null;
}
