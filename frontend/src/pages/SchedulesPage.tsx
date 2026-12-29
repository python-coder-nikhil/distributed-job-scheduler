import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type { Page, ScheduleListItem } from "@/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { TableSkeleton } from "@/components/ui/skeleton";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { formatDistanceToNow } from "date-fns";

function scheduleLabel(s: ScheduleListItem): string {
  if (s.kind === "cron") return s.cron_expr ?? "cron";
  return s.run_at ? new Date(s.run_at).toLocaleString() : "one-time";
}

export function SchedulesPage() {
  const [page, setPage] = useState(1);
  const [deleting, setDeleting] = useState<ScheduleListItem | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const query = useQuery<Page<ScheduleListItem>>({
    queryKey: ["schedules", page],
    queryFn: async () =>
      (await api.get("/schedules", { params: { page, page_size: 20 } })).data,
  });

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["schedules"] });

  const toggle = useMutation({
    mutationFn: async (s: ScheduleListItem) =>
      api.patch(`/schedules/${s.id}`, { enabled: !s.enabled }),
    // Optimistic flip so the toggle responds instantly and the row doesn't
    // appear to "jump" while the refetch re-sorts by next_run_at.
    onMutate: async (s) => {
      setActionError(null);
      await queryClient.cancelQueries({ queryKey: ["schedules"] });
      queryClient.setQueriesData<Page<ScheduleListItem>>(
        { queryKey: ["schedules"] },
        (old) =>
          old
            ? {
                ...old,
                data: old.data.map((x) =>
                  x.id === s.id ? { ...x, enabled: !x.enabled } : x,
                ),
              }
            : old,
      );
    },
    onError: (e) => setActionError(apiErrorMessage(e)),
    onSettled: invalidate,
  });

  const remove = useMutation({
    mutationFn: async (s: ScheduleListItem) => api.delete(`/schedules/${s.id}`),
    onSuccess: () => {
      setDeleting(null);
      invalidate();
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const totalPages = query.data
    ? Math.max(1, Math.ceil(query.data.meta.total / query.data.meta.page_size))
    : 1;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Scheduled Jobs</h1>
          <p className="text-sm text-[var(--text-muted)]">
            {query.data
              ? `${query.data.meta.total} schedule${query.data.meta.total === 1 ? "" : "s"}`
              : "Loading…"}
          </p>
        </div>
        <Button variant="outline" size="icon" onClick={() => query.refetch()} aria-label="Refresh">
          <RefreshCw className={query.isFetching ? "size-4 animate-spin" : "size-4"} />
        </Button>
      </div>

      {actionError && (
        <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-4 py-2 text-sm text-[var(--danger)]">
          {actionError}
        </div>
      )}

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">
            {apiErrorMessage(query.error)}
          </div>
        ) : !query.data?.data.length ? (
          <div className="p-12 text-center">
            <p className="font-medium text-[var(--text)]">No schedules yet</p>
            <p className="mt-1 text-sm text-[var(--text-muted)]">
              Add a schedule when creating a job, or from a job's detail page.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-3 font-medium">Job</th>
                  <th className="px-5 py-3 font-medium">Schedule</th>
                  <th className="px-5 py-3 font-medium">Timezone</th>
                  <th className="px-5 py-3 font-medium">Enabled</th>
                  <th className="px-5 py-3 font-medium">Next run</th>
                  <th className="px-5 py-3 font-medium">Last run</th>
                  <th className="px-5 py-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {query.data.data.map((s) => (
                  <tr
                    key={s.id}
                    className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--bg-subtle)]/50"
                  >
                    <td className="px-5 py-3">
                      <Link
                        to={`/jobs/${s.job_id}`}
                        className="font-medium text-[var(--primary)] hover:underline"
                      >
                        {s.job_name}
                      </Link>
                      <div className="text-xs text-[var(--text-muted)]">
                        {s.task_type} · <StatusBadge status={s.job_status} />
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      <span className="font-mono text-xs">{scheduleLabel(s)}</span>
                      <div className="text-xs text-[var(--text-muted)]">{s.kind}</div>
                    </td>
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)]">{s.timezone}</td>
                    <td className="px-5 py-3">
                      <button
                        onClick={() => toggle.mutate(s)}
                        disabled={toggle.isPending && toggle.variables?.id === s.id}
                        aria-pressed={s.enabled}
                        title={s.enabled ? "Click to disable" : "Click to enable"}
                        className={`relative h-5 w-9 rounded-full transition-colors disabled:opacity-50 ${
                          s.enabled ? "bg-[var(--primary)]" : "bg-[var(--border)]"
                        }`}
                        aria-label={`Schedule ${s.id} for ${s.job_name}: ${s.enabled ? "enabled" : "disabled"}`}
                      >
                        <span
                          className={`absolute top-0.5 size-4 rounded-full bg-white transition-all ${
                            s.enabled ? "left-[18px]" : "left-0.5"
                          }`}
                        />
                      </button>
                    </td>
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)]">
                      {s.next_run_at
                        ? formatDistanceToNow(new Date(s.next_run_at), { addSuffix: true })
                        : "—"}
                    </td>
                    <td className="px-5 py-3 text-xs text-[var(--text-muted)]">
                      {s.last_run_at
                        ? formatDistanceToNow(new Date(s.last_run_at), { addSuffix: true })
                        : "never"}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Button variant="ghost" size="sm" onClick={() => setDeleting(s)}>
                        Delete
                      </Button>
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
          <span>
            Page {page} of {totalPages}
          </span>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= totalPages}
              onClick={() => setPage(page + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={deleting !== null}
        onCancel={() => setDeleting(null)}
        title="Delete schedule"
        description={`Delete the ${deleting?.kind} schedule for "${deleting?.job_name}"? The job itself is not affected.`}
        confirmLabel="Delete"
        destructive
        onConfirm={() => deleting && remove.mutate(deleting)}
        loading={remove.isPending}
      />
    </div>
  );
}
