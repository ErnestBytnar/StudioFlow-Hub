/** Milliseconds -> m:ss.t (UI display). Times are integer milliseconds (exact). */
export function formatMs(ms: number, withTenths = true): string {
  const sign = ms < 0 ? "-" : "";
  const abs = Math.abs(Math.round(ms));
  const h = Math.floor(abs / 3_600_000);
  const m = Math.floor((abs % 3_600_000) / 60_000);
  const s = Math.floor((abs % 60_000) / 1000);
  const tenth = Math.floor((abs % 1000) / 100);
  const base = h
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
  return sign + base + (withTenths ? `.${tenth}` : "");
}

/** "1:02:03.5" / "12:30" / "45" -> integer milliseconds; null when invalid. */
export function parseClockMs(text: string): number | null {
  const parts = text.trim().replace(",", ".").split(":");
  if (parts.length === 0 || parts.length > 3 || parts.some((p) => !/^\d+(\.\d+)?$/.test(p))) return null;
  let wholeSeconds = 0;
  for (const p of parts.slice(0, -1)) wholeSeconds = (wholeSeconds + Number(p)) * 60;
  const [whole, frac = ""] = parts[parts.length - 1].split(".");
  return (wholeSeconds + Number(whole)) * 1000 + Number(frac.padEnd(3, "0").slice(0, 3));
}
