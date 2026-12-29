import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, RotateCcw } from "lucide-react";
import { api, apiErrorMessage } from "@/lib/api";
import type { QueueStats } from "@/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { TableSkeleton } from "@/components/ui/skeleton";

interface QueuesResponse {
  data: QueueStats[];
}

const DLQ_NAME = "tasks.dlq";

export function QueuesPage() {
  const queryClient = useQueryClient();

  const query = useQuery<QueuesResponse>({
    queryKey: ["queues"],
    queryFn: async () => (await api.get("/queues/")).data,
    refetchInterval: 10000,
  });

  const replay = useMutation({
    mutationFn: async () => (await api.post("/queues/dlq/replay")).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["queues"] });
      queryClient.invalidateQueries({ queryKey: ["executions"] });
    },
  });

  const queues = query.data?.data ?? [];
  const dlq = queues.find((q) => q.name === DLQ_NAME);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-[var(--text)]">Queues</h1>
          <p className="text-sm text-[var(--text-muted)]">
            Live RabbitMQ queue statistics (auto-refreshes every 10s)
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={!dlq || dlq.messages === 0 || replay.isPending}
            onClick={() => replay.mutate()}
          >
            <RotateCcw className="mr-1.5 size-4" />
            {replay.isPending ? "Replaying…" : "Replay dead letters"}
          </Button>
          <Button variant="outline" size="icon" onClick={() => query.refetch()} aria-label="Refresh">
            <RefreshCw className={query.isFetching ? "size-4 animate-spin" : "size-4"} />
          </Button>
        </div>
      </div>

      {replay.isError && (
        <p className="text-sm text-[var(--danger)]">{apiErrorMessage(replay.error)}</p>
      )}
      {replay.isSuccess && (
        <p className="text-sm text-[var(--success)]">
          Replayed {replay.data.replayed} dead-lettered message{replay.data.replayed === 1 ? "" : "s"}.
        </p>
      )}

      <Card className="overflow-hidden">
        {query.isLoading ? (
          <TableSkeleton />
        ) : query.isError ? (
          <div className="p-10 text-center text-sm text-[var(--danger)]">
            {apiErrorMessage(query.error)}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide text-[var(--text-muted)]">
                  <th className="px-5 py-3 font-medium">Queue</th>
                  <th className="px-5 py-3 font-medium">Messages</th>
                  <th className="px-5 py-3 font-medium">Consumers</th>
                </tr>
              </thead>
              <tbody>
                {queues.map((q) => (
                  <tr key={q.name} className="border-b border-[var(--border)] last:border-0">
                    <td className="px-5 py-3 font-mono text-xs">
                      {q.name}
                      {q.name === DLQ_NAME && (
                        <span className="ml-2 text-[var(--text-muted)]">(dead letters)</span>
                      )}
                    </td>
                    <td className="px-5 py-3">{q.messages}</td>
                    <td className="px-5 py-3">{q.consumers}</td>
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

