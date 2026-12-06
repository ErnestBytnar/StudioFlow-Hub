import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Job } from "../api/client";
import { t } from "../i18n";

const color: Record<Job["status"], string> = {
  queued: "text-mid",
  running: "text-accent",
  done: "text-ok",
  failed: "text-err",
  cancelled: "text-lo",
};

function JobRow({ job }: { job: Job }) {
  const [showLog, setShowLog] = useState(false);
  const log = useQuery({
    queryKey: ["log", job.id, job.status],
    queryFn: () => api.jobLog(job.id),
    enabled: showLog,
  });
  const active = job.status === "queued" || job.status === "running";
  return (
    <div className="border-b border-line/60 px-4 py-1.5">
      <div className="flex items-center gap-3">
        <span className={`w-20 shrink-0 text-xs ${color[job.status]}`}>{t(`jobs.status.${job.status}`)}</span>
        <span className="min-w-0 flex-1 truncate">{job.title}</span>
        <span className="min-w-0 max-w-[40%] truncate text-xs text-mid">
          {String(job.error?.message ?? job.message)}
        </span>
        <div className="h-1.5 w-40 shrink-0 overflow-hidden rounded bg-bg-3">
          <div
            className={`h-full ${job.status === "failed" ? "bg-err" : "bg-accent"} transition-[width] duration-100`}
            style={{ width: `${Math.round(job.progress * 100)}%` }}
          />
        </div>
        <span className="tc w-10 text-right text-xs text-mid">{Math.round(job.progress * 100)}%</span>
        {active && (
          <button
            type="button"
            className="text-xs text-mid hover:text-err"
            onClick={() => api.cancelJob(job.id)}
          >
            {t("jobs.cancel")}
          </button>
        )}
        <button
          type="button"
          className="text-xs text-mid hover:text-hi"
          onClick={() => setShowLog((v) => !v)}
        >
          {t("jobs.log")}
        </button>
      </div>
      {showLog && (
        <pre className="tc mt-1 max-h-48 overflow-auto whitespace-pre-wrap rounded bg-bg-0 p-2 text-[11px] text-mid">
          {log.data || "…"}
        </pre>
      )}
    </div>
  );
}

export function JobDock() {
  const { data = [] } = useQuery({ queryKey: ["jobs"], queryFn: api.jobs });
  const jobs = [...data]
    .sort((a, b) => {
      const rank = (j: Job) => (j.status === "running" ? 0 : j.status === "queued" ? 1 : 2);
      return rank(a) - rank(b);
    })
    .slice(0, 8);
  return (
    <section className="max-h-56 shrink-0 overflow-auto border-t border-line bg-bg-1">
      <div className="px-4 pt-2 pb-1 label">{t("jobs.title")}</div>
      {jobs.length === 0 && <div className="px-4 pb-2 text-lo">{t("jobs.none")}</div>}
      {jobs.map((j) => (
        <JobRow key={j.id} job={j} />
      ))}
    </section>
  );
}
