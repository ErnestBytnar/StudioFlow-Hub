import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { t } from "../i18n";
import { useUi } from "../store";

export function StatusBar() {
  const connected = useUi((s) => s.connected);
  const { data } = useQuery({ queryKey: ["system"], queryFn: api.system, refetchInterval: 30_000 });
  const resolve = data?.resolve as {
    connected?: boolean;
    checked?: boolean;
    product?: string;
    version?: string;
  };
  const lowDisks = (data?.disks ?? []).filter((d) => d.level !== "ok");
  return (
    <div className="flex items-center gap-4 text-xs">
      {!connected && <span className="text-err">{t("status.connection")}</span>}
      {(data?.tools_missing.length ?? 0) > 0 && <span className="text-warn">{t("status.toolsMissing")}</span>}
      {lowDisks.map((d) => (
        <span key={d.path} className={d.level === "critical" ? "text-err" : "text-warn"}>
          {t("status.diskWarn", { path: d.path, free: d.free_gb })}
        </span>
      ))}
      <button
        type="button"
        title="Sprawdź ponownie"
        onClick={() => api.refreshResolve()}
        className="flex items-center gap-1.5 text-mid hover:text-hi"
      >
        <span className={`inline-block size-2 rounded-full ${resolve?.connected ? "bg-ok" : "bg-lo"}`} />
        {!resolve?.checked
          ? t("status.resolveChecking")
          : resolve.connected
            ? t("status.resolveOn", { product: resolve.product ?? "", version: resolve.version ?? "" })
            : t("status.resolveOff")}
      </button>
    </div>
  );
}
