import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type { Execution, ExecutionStatus, Page } from "@/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { formatDistanceToNow } from "date-fns";

const STATUSES: ExecutionStatus[] = [
  "pending", "queued", "running", "succeeded", "failed", "retrying", "cancelled", "dead_lettered",
];

const TERMINAL: ExecutionStatus[] = ["succeeded", "failed", "cancelled", "dead_lettered"];

export function ExecutionsPage() {
  const [searchParams] = useSearchParams();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState(searchParams.get("status") ?? "");
  const queryClient = useQueryClient();

  const cancel = useMutation({
    mutationFn: async (id: number) => api.post(`/executions/${id}/cancel`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["executions"] }),
  });

  const query = useQuery<Page<Execution>>({
    queryKey: ["executions", page, status],
    queryFn: async () =>
      (await api.get("/executions/", {
        params: { page, page_size: 20, status: status || undefined },
      })).data,
  });

  const totalPages = query.data ? Math.max(1, Math.ceil(query.data.meta.total / query.data.meta.page_size)) : 1;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Executions</h1>
          <p className="text-sm text-[var(--text-muted)]">
            {query.data ? `${query.data.meta.total} execution${query.data.meta.total === 1 ? "" : "s"}` : "Loading…"}
          </p>
        </div>
        <Button variant="outline" size="icon" onClick={() => query.refetch()} aria-label="Refresh">
          <RefreshCw className={query.isFetching ? "size-4 animate-spin" : "size-4"} />
        </Button>
      </div>

      <Card className="p-3">
        <Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="w-48">
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
        </Select>
      </Card>

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">{apiErrorMessage(query.error)}</div>
        ) : !query.data?.data.length ? (
          <div className="p-12 text-center">
            <p className="font-medium text-[var(--text)]">No executions yet</p>
            <p className="mt-1 text-sm text-[var(--text-muted)]">
              Executions appear here once jobs are dispatched by the scheduler or run manually.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-3 font-medium">ID</th>
                  <th className="px-5 py-3 font-medium">Job</th>
                  <th className="px-5 py-3 font-medium">Status</th>
                  <th className="px-5 py-3 font-medium">Attempt</th>
                  <th className="px-5 py-3 font-medium">Worker</th>
                  <th className="px-5 py-3 font-medium">Created</th>
                  <th className="px-5 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {query.data.data.map((ex) => (
                  <tr key={ex.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-subtle)]/50">
                    <td className="px-5 py-3 font-mono text-xs text-[var(--text-muted)]">#{ex.id}</td>
                    <td className="px-5 py-3 font-mono text-xs">#{ex.job_id}</td>
                    <td className="px-5 py-3"><StatusBadge status={ex.status} /></td>
                    <td className="px-5 py-3 text-[var(--text-muted)]">{ex.attempt}/{ex.max_attempts}</td>
                    <td className="px-5 py-3 font-mono text-xs text-[var(--text-muted)]">{ex.worker_id ?? "—"}</td>
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)]">
                      {formatDistanceToNow(new Date(ex.created_at), { addSuffix: true })}
                    </td>
                    <td className="px-5 py-3 text-right">
                      {!TERMINAL.includes(ex.status) && (
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={cancel.isPending}
                          onClick={() => cancel.mutate(ex.id)}
                        >
                          Cancel
                        </Button>
                      )}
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
