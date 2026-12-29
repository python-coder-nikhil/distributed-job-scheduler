import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { refreshAccessToken } from "@/lib/api";

export interface LiveSnapshot {
  executions_by_status: Record<string, number>;
  recent: {
    id: number;
    job_id: number;
    status: string;
    attempt: number;
    finished_at: string | null;
  }[];
  workers: { online: number; total: number };
  queue_messages: number;
}

/** Subscribe to the SSE stream at /api/v1/events and invalidate queries
 * whenever the snapshot actually changes. Uses fetch (not EventSource) so
 * the Authorization header can be sent. Reconnects with backoff. */
export function useLiveEvents() {
  const queryClient = useQueryClient();
  const lastSig = useRef("");

  useEffect(() => {
    let aborted = false;
    let retryMs = 1000;

    async function connect() {
      let token = localStorage.getItem("access_token");
      if (!token) return;
      try {
        let res = await fetch("/api/v1/events", {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.status === 401) {
          // Access token expired — refresh once, then reconnect. Without
          // this the stream retries forever with a dead token.
          token = await refreshAccessToken();
          if (!token) return;
          res = await fetch("/api/v1/events", {
            headers: { Authorization: `Bearer ${token}` },
          });
        }
        if (!res.ok || !res.body) throw new Error(`SSE ${res.status}`);
        retryMs = 1000;
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buf = "";
        while (!aborted) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += decoder.decode(value, { stream: true });
          const parts = buf.split("\n\n");
          buf = parts.pop() ?? "";
          for (const part of parts) {
            const line = part.split("\n").find((l) => l.startsWith("data:"));
            if (!line) continue;
            const payload = line.slice(5).trim();
            if (!payload || payload === lastSig.current) continue;
            lastSig.current = payload;
            queryClient.invalidateQueries({ queryKey: ["executions"] });
            queryClient.invalidateQueries({ queryKey: ["job-executions"] });
            queryClient.invalidateQueries({ queryKey: ["summary"] });
            queryClient.invalidateQueries({ queryKey: ["workers"] });
            queryClient.invalidateQueries({ queryKey: ["queues"] });
            queryClient.invalidateQueries({ queryKey: ["logs"] });
            queryClient.invalidateQueries({ queryKey: ["jobs"] });
            queryClient.invalidateQueries({ queryKey: ["schedules"] });
            queryClient.invalidateQueries({ queryKey: ["analytics-jobs"] });
            queryClient.invalidateQueries({ queryKey: ["notifications"] });
          }
        }
      } catch {
        /* fall through to reconnect */
      }
      if (!aborted) {
        setTimeout(connect, retryMs);
        retryMs = Math.min(retryMs * 2, 15000);
      }
    }

    connect();
    return () => {
      aborted = true;
    };
  }, [queryClient]);
}
