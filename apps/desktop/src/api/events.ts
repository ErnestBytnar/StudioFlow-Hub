import type { QueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useUi } from "../store";
import { type Job, type Radar, type Reel, token } from "./client";

/** Live updates from the core: job progress, reel changes, Resolve status. */
export function useEvents(qc: QueryClient): void {
  const setConnected = useUi((s) => s.setConnected);
  useEffect(() => {
    let ws: WebSocket | null = null;
    let stop = false;
    let retry: number | undefined;
    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${proto}://${location.host}/api/ws?token=${encodeURIComponent(token)}`);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!stop) retry = window.setTimeout(connect, 1500);
      };
      ws.onmessage = (msg) => {
        const ev = JSON.parse(msg.data) as { type: string; data: unknown };
        if (ev.type === "job.updated") {
          const job = ev.data as Job;
          qc.setQueryData<Job[]>(["jobs"], (old = []) => {
            const rest = old.filter((j) => j.id !== job.id);
            return [job, ...rest].sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""));
          });
        } else if (ev.type === "reel.updated") {
          const reel = ev.data as Reel;
          qc.setQueryData<Reel[]>(["reels"], (old = []) =>
            old.some((r) => r.id === reel.id)
              ? old.map((r) => (r.id === reel.id ? reel : r))
              : [reel, ...old],
          );
        } else if (ev.type === "reel.deleted") {
          const { id } = ev.data as { id: string };
          qc.setQueryData<Reel[]>(["reels"], (old = []) => old.filter((r) => r.id !== id));
        } else if (ev.type === "radar.updated") {
          const radar = ev.data as Radar;
          qc.setQueryData<Radar[]>(["radars"], (old = []) =>
            old.some((r) => r.id === radar.id)
              ? old.map((r) => (r.id === radar.id ? radar : r))
              : [radar, ...old],
          );
        } else if (ev.type === "radar.deleted") {
          const { id } = ev.data as { id: string };
          qc.setQueryData<Radar[]>(["radars"], (old = []) => old.filter((r) => r.id !== id));
        } else if (ev.type.startsWith("asset.")) {
          qc.invalidateQueries({ queryKey: ["assets"] });
        } else if (ev.type === "storage.cleaned") {
          qc.invalidateQueries({ queryKey: ["storage"] });
          qc.invalidateQueries({ queryKey: ["system"] });
        } else if (ev.type === "resolve.status") {
          qc.invalidateQueries({ queryKey: ["system"] });
        }
      };
    };
    connect();
    return () => {
      stop = true;
      window.clearTimeout(retry);
      ws?.close();
    };
  }, [qc, setConnected]);
}
