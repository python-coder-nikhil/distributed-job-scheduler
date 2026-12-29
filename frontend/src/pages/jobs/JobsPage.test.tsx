import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderAppAt } from "@/test/utils";
import { useAuthStore } from "@/stores/auth";
import type { JobListItem, Page } from "@/types";

const jobs: JobListItem[] = [
  {
    id: 1,
    name: "nightly-report",
    task_type: "generate_report",
    priority: 2,
    status: "active",
    created_at: new Date().toISOString(),
    last_execution_at: null,
    schedules: [{ kind: "cron", cron_expr: "0 9 * * *", timezone: "UTC", enabled: true }],
  },
  {
    id: 2,
    name: "send-welcome",
    task_type: "send_email",
    priority: 5,
    status: "paused",
    created_at: new Date().toISOString(),
    last_execution_at: null,
    schedules: [],
  },
];

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      get: vi.fn(async (url: string) => {
        if (url === "/jobs/") {
          const page: Page<JobListItem> = { data: jobs, meta: { page: 1, page_size: 15, total: 2 } };
          return { data: page };
        }
        if (url === "/executions/") {
          return { data: { data: [], meta: { page: 1, page_size: 1, total: 0 } } };
        }
        if (url === "/health") return { data: { status: "ok", version: "0.1.0" } };
        throw new Error(`unmocked GET ${url}`);
      }),
      post: vi.fn(),
      patch: vi.fn(),
      delete: vi.fn(),
    },
  };
});

describe("JobsPage", () => {
  beforeEach(() => {
    useAuthStore.setState({
      user: { id: 1, email: "a@b.com", full_name: "A", role: "admin" },
      accessToken: "test-token",
    });
  });

  it("renders jobs from the API", async () => {
    const { findByText, findAllByText } = renderAppAt("/jobs");
    expect(await findByText("nightly-report")).toBeInTheDocument();
    expect(await findByText("send-welcome")).toBeInTheDocument();
    expect((await findAllByText("generate_report")).length).toBeGreaterThan(0);
  });

  it("shows status badges", async () => {
    const { findAllByText } = renderAppAt("/jobs");
    expect((await findAllByText("active")).length).toBeGreaterThan(0);
    expect((await findAllByText("paused")).length).toBeGreaterThan(0);
  });
});
