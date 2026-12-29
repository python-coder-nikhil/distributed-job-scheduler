import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type { LogEntry, Page } from "@/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { formatDistanceToNow } from "date-fns";

const LEVELS = ["debug", "info", "warning", "error"];

const LEVEL_VARIANT: Record<string, "default" | "success" | "warning" | "danger"> = {
  debug: "default",
  info: "success",
  warning: "warning",
  error: "danger",
};

export function LogsPage() {
  const [page, setPage] = useState(1);
  const [level, setLevel] = useState("");

  const query = useQuery<Page<LogEntry>>({
    queryKey: ["logs", page, level],
    queryFn: async () =>
      (await api.get("/logs/", {
        params: { page, page_size: 50, level: level || undefined },
      })).data,
    refetchInterval: 10000,
  });

  const totalPages = query.data
    ? Math.max(1, Math.ceil(query.data.meta.total / query.data.meta.page_size))
    : 1;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Logs</h1>
          <p className="text-sm text-[var(--text-muted)]">
            {query.data
              ? `${query.data.meta.total} log entr${query.data.meta.total === 1 ? "y" : "ies"}`
              : "Loading…"}
          </p>
        </div>
        <Button variant="outline" size="icon" onClick={() => query.refetch()} aria-label="Refresh">
          <RefreshCw className={query.isFetching ? "size-4 animate-spin" : "size-4"} />
        </Button>
      </div>

      <Card className="p-3">
        <Select value={level} onChange={(e) => { setLevel(e.target.value); setPage(1); }} className="w-48">
          <option value="">All levels</option>
          {LEVELS.map((l) => <option key={l} value={l}>{l}</option>)}
        </Select>
      </Card>

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">
            {apiErrorMessage(query.error)}
          </div>
        ) : !query.data?.data.length ? (
          <div className="p-12 text-center">
            <p className="font-medium text-[var(--text)]">No logs yet</p>
            <p className="mt-1 text-sm text-[var(--text-muted)]">
              Worker lifecycle events (start, success, failure) appear here as executions run.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-3 font-medium">Time</th>
                  <th className="px-5 py-3 font-medium">Level</th>
                  <th className="px-5 py-3 font-medium">Job / Execution</th>
                  <th className="px-5 py-3 font-medium">Message</th>
                </tr>
              </thead>
              <tbody>
                {query.data.data.map((log) => (
                  <tr key={log.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-subtle)]/50">
                    <td className="whitespace-nowrap px-5 py-3 text-xs text-[var(--text-muted)]">
                      {formatDistanceToNow(new Date(log.timestamp), { addSuffix: true })}
                    </td>
                    <td className="px-5 py-3">
                      <Badge variant={LEVEL_VARIANT[log.level] ?? "default"}>{log.level}</Badge>
                    </td>
                    <td className="px-5 py-3 font-mono text-xs text-[var(--text-muted)]">
                      job #{log.job_id} · exec #{log.execution_id}
                    </td>
                    <td className="max-w-md truncate px-5 py-3 text-[var(--text)]" title={log.message}>
                      {log.message}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-sm text-[var(--text-muted)]">
          <span>Page {page} of {totalPages}</span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button>
            <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage(page + 1)}>Next</Button>
          </div>
        </div>
      )}
    </div>
  );
}
