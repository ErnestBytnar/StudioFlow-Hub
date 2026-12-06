import { pl } from "./pl";

type Dict = typeof pl;
const dict: Dict = pl;

/** t("reels.title") or t("status.diskWarn", { path, free }) */
export function t(key: string, vars?: Record<string, string | number>): string {
  let cur: unknown = dict;
  for (const part of key.split(".")) {
    cur = typeof cur === "object" && cur !== null ? (cur as Record<string, unknown>)[part] : undefined;
  }
  let text = typeof cur === "string" ? cur : key;
  if (vars) for (const [k, v] of Object.entries(vars)) text = text.replaceAll(`{${k}}`, String(v));
  return text;
}
