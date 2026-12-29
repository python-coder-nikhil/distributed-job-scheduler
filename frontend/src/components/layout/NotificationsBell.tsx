import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { formatDistanceToNow } from "date-fns";
import { AlertTriangle, Bell, CheckCheck, ServerOff, Inbox } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";

interface Notification {
  id: number;
  type: "failure" | "worker_offline" | "dlq" | "info";
  title: string;
  message: string;
  link: string | null;
  read: boolean;
  created_at: string;
}

interface NotificationsResponse {
  data: Notification[];
  unread_count: number;
}

const TYPE_META: Record<Notification["type"], { icon: typeof Bell; className: string }> = {
  failure: { icon: AlertTriangle, className: "text-red-500" },
  dlq: { icon: Inbox, className: "text-amber-500" },
  worker_offline: { icon: ServerOff, className: "text-orange-500" },
  info: { icon: Bell, className: "text-sky-500" },
};

export function NotificationsBell() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data } = useQuery<NotificationsResponse>({
    queryKey: ["notifications"],
    queryFn: async () => (await api.get("/notifications")).data,
    refetchInterval: 15000,
  });

  const markRead = useMutation({
    mutationFn: (id: number) => api.post(`/notifications/${id}/read`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const markAll = useMutation({
    mutationFn: () => api.post("/notifications/read-all"),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  const unread = data?.unread_count ?? 0;

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        className="relative rounded-lg p-2 text-[var(--text-muted)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text)]"
        aria-label="Notifications"
      >
        <Bell className="size-4" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--danger)] px-1 text-[10px] font-bold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-11 z-30 w-80 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] shadow-xl">
          <div className="flex items-center justify-between border-b border-[var(--border)] px-3 py-2">
            <p className="text-xs font-semibold text-[var(--text)]">Notifications</p>
            {unread > 0 && (
              <button
                onClick={() => markAll.mutate()}
                className="flex items-center gap-1 text-[11px] text-[var(--primary)] hover:underline"
              >
                <CheckCheck className="size-3" /> Mark all read
              </button>
            )}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {(data?.data ?? []).length === 0 ? (
              <p className="px-3 py-8 text-center text-xs text-[var(--text-muted)]">
                No notifications yet
              </p>
            ) : (
              data!.data.map((n) => {
                const meta = TYPE_META[n.type] ?? TYPE_META.info;
                const Icon = meta.icon;
                return (
                  <button
                    key={n.id}
                    onClick={() => {
                      if (!n.read) markRead.mutate(n.id);
                      setOpen(false);
                      if (n.link) navigate(n.link);
                    }}
                    className={cn(
                      "flex w-full gap-2.5 border-b border-[var(--border)]/60 px-3 py-2.5 text-left hover:bg-[var(--bg-subtle)]",
                      !n.read && "bg-[var(--primary)]/5",
                    )}
                  >
                    <Icon className={cn("mt-0.5 size-4 shrink-0", meta.className)} />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <p className={cn("truncate text-xs", n.read ? "text-[var(--text-muted)]" : "font-medium text-[var(--text)]")}>
                          {n.title}
                        </p>
                        {!n.read && <span className="size-1.5 shrink-0 rounded-full bg-[var(--primary)]" />}
                      </div>
                      {n.message && (
                        <p className="mt-0.5 line-clamp-2 text-[11px] text-[var(--text-muted)]">{n.message}</p>
                      )}
                      <p className="mt-1 text-[10px] text-[var(--text-muted)]">
                        {formatDistanceToNow(new Date(n.created_at), { addSuffix: true })}
                      </p>
                    </div>
                  </button>
                );
              })
            )}
          </div>
          <div className="border-t border-[var(--border)] px-3 py-1.5">
            <Badge variant="default" className="text-[10px]">
              {data?.data.length ?? 0} shown
            </Badge>
          </div>
        </div>
      )}
    </div>
  );
}
