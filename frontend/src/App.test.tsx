import { beforeEach, describe, expect, it } from "vitest";
import { renderAppAt } from "@/test/utils";
import { useAuthStore } from "@/stores/auth";

function login() {
  useAuthStore.setState({
    user: { id: 1, email: "a@b.com", full_name: "A", role: "admin" },
    accessToken: "test-token",
  });
}

describe("App shell", () => {
  beforeEach(() => {
    localStorage.clear();
    useAuthStore.setState({ user: null, accessToken: null });
  });

  it("redirects unauthenticated users to login", async () => {
    const { findByText } = renderAppAt("/");
    expect(await findByText("Sign in to your account")).toBeInTheDocument();
  });

  it("renders the dashboard with navigation when authenticated", async () => {
    login();
    const { findByRole, findAllByText } = renderAppAt("/");
    expect((await findAllByText("Dashboard")).length).toBeGreaterThan(0);
    expect(await findByRole("link", { name: /All Jobs/ })).toBeInTheDocument();
    expect(await findByRole("link", { name: /Executions/ })).toBeInTheDocument();
  });
});
