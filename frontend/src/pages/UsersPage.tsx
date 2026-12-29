import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiErrorMessage } from "@/lib/api";
import type { Page } from "@/types";
import { useAuthStore } from "@/stores/auth";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { TableSkeleton } from "@/components/ui/skeleton";
import { Select } from "@/components/ui/input";
import { formatDistanceToNow } from "date-fns";

interface AdminUser {
  id: number;
  email: string;
  full_name: string;
  role: "admin" | "operator" | "viewer";
  is_active: boolean;
  created_at: string;
}

export function UsersPage() {
  const { user: me } = useAuthStore();
  const queryClient = useQueryClient();

  const { data, isLoading, isError, error } = useQuery<Page<AdminUser>>({
    queryKey: ["admin-users"],
    queryFn: async () => (await api.get("/users/")).data,
    enabled: me?.role === "admin",
  });

  const update = useMutation({
    mutationFn: ({ id, ...body }: { id: number; role?: string; is_active?: boolean }) =>
      api.patch(`/users/${id}`, body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-users"] }),
  });

  if (me?.role !== "admin") {
    return <p className="text-sm text-[var(--danger)]">Admin access required.</p>;
  }
  if (isLoading) return <TableSkeleton />;
  if (isError) return <p className="text-sm text-[var(--danger)]">{apiErrorMessage(error)}</p>;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-[var(--text)]">Users</h1>
        <p className="text-sm text-[var(--text-muted)]">Manage roles and account access</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>All users</CardTitle>
          <CardDescription>{data?.meta.total ?? 0} registered</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-xs text-[var(--text-muted)]">
                  <th className="pb-2 pr-4">User</th>
                  <th className="pb-2 pr-4">Role</th>
                  <th className="pb-2 pr-4">Status</th>
                  <th className="pb-2 pr-4">Joined</th>
                  <th className="pb-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {data?.data.map((u) => {
                  const isSelf = u.id === me?.id;
                  return (
                    <tr key={u.id} className="border-b border-[var(--border)]/60 last:border-0">
                      <td className="py-2.5 pr-4">
                        <p className="font-medium text-[var(--text)]">{u.full_name || u.email}</p>
                        <p className="text-xs text-[var(--text-muted)]">{u.email}</p>
                      </td>
                      <td className="py-2.5 pr-4">
                        <Select
                          value={u.role}
                          disabled={isSelf}
                          onChange={(e) =>
                            update.mutate({ id: u.id, role: e.target.value })
                          }
                          className="h-8 w-32 text-xs"
                        >
                          <option value="viewer">viewer</option>
                          <option value="operator">operator</option>
                          <option value="admin">admin</option>
                        </Select>
                      </td>
                      <td className="py-2.5 pr-4">
                        <Badge variant={u.is_active ? "success" : "danger"}>
                          {u.is_active ? "active" : "disabled"}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-4 text-xs text-[var(--text-muted)]">
                        {formatDistanceToNow(new Date(u.created_at), { addSuffix: true })}
                      </td>
                      <td className="py-2.5 text-right">
                        {!isSelf && (
                          <Button
                            variant="ghost"
                            size="sm"
                            disabled={update.isPending}
                            onClick={() =>
                              update.mutate({ id: u.id, is_active: !u.is_active })
                            }
                          >
                            {u.is_active ? "Disable" : "Enable"}
                          </Button>
                        )}
                        {isSelf && <span className="text-xs text-[var(--text-muted)]">you</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
