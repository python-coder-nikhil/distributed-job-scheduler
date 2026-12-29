import { useQuery } from "@tanstack/react-query";
import { api, apiErrorMessage } from "@/lib/api";
import type { Page, Worker } from "@/types";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { formatDistanceToNow } from "date-fns";

export function WorkersPage() {
  const query = useQuery<Page<Worker>>({
    queryKey: ["workers"],
    queryFn: async () => (await api.get("/workers/")).data,
    refetchInterval: 15000,
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-[var(--text)]">Workers</h1>
        <p className="text-sm text-[var(--text-muted)]">
          {query.data ? `${query.data.meta.total} registered worker${query.data.meta.total === 1 ? "" : "s"}` : "Loading…"}
        </p>
      </div>

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">{apiErrorMessage(query.error)}</div>
        ) : !query.data?.data.length ? (
          <div className="p-12 text-center">
            <p className="font-medium text-[var(--text)]">No workers registered</p>
            <p className="mt-1 text-sm text-[var(--text-muted)]">
              Workers register themselves via heartbeat when the worker service starts (Phase 5).
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-3 font-medium">Worker</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Load</th>
                  <th className="px-5 py-3 font-medium">Processed</th>
                  <th className="px-5 py-3 font-medium">Failed</th>
                  <th className="px-5 py-3 font-medium">Last heartbeat</th>
                </tr>
              </thead>
              <tbody>
                {query.data.data.map((w) => (
                  <tr key={w.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-5 py-3">
                      <p className="font-medium text-[var(--text)]">{w.hostname}</p>
                      <p className="font-mono text-xs text-[var(--text-muted)]">{w.id}</p>
                    </td>
                    <td className="px-5 py-3"><StatusBadge status={w.status} /></td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{w.active_tasks}/{w.max_concurrency}</td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{w.total_processed}</td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{w.total_failed}</td>
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)]">
                      {w.last_heartbeat_at ? formatDistanceToNow(new Date(w.last_heartbeat_at), { addSuffix: true }) : "never"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
