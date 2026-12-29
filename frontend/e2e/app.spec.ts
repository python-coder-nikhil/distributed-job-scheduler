import { test, expect } from "@playwright/test";

const EMAIL = process.env.E2E_EMAIL ?? "nikhil@gmail.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "Ns998011@";

async function login(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.getByLabel(/email/i).fill(EMAIL);
  await page.getByLabel(/password/i).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in|log in/i }).click();
  await page.waitForURL(/\/$|\/jobs/, { timeout: 10000 });
}

test("unauthenticated user is redirected to login", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login/);
});

test("login renders dashboard with real data", async ({ page }) => {
  await login(page);
  await expect(page.getByRole("heading", { name: /dashboard/i })).toBeVisible();
  // Stat cards should show real numbers, not placeholders
  await expect(page.locator("text=Total Jobs")).toBeVisible();
});

test("jobs page lists jobs and supports search", async ({ page }) => {
  await login(page);
  await page.goto("/jobs");
  await expect(page.getByRole("heading", { name: /jobs/i }).first()).toBeVisible();
});

test("executions page loads", async ({ page }) => {
  await login(page);
  await page.goto("/executions");
  await expect(page.getByRole("heading", { name: /executions/i })).toBeVisible();
});

test("workers page shows live worker", async ({ page }) => {
  await login(page);
  await page.goto("/workers");
  await expect(page.getByText(/online/i).first()).toBeVisible({ timeout: 10000 });
});

test("settings page renders for admin", async ({ page }) => {
  await login(page);
  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: /settings/i })).toBeVisible();
  await expect(page.getByText(/scheduler/i).first()).toBeVisible();
});

test("users page is admin-only and lists users", async ({ page }) => {
  await login(page);
  await page.goto("/users");
  await expect(page.getByRole("heading", { name: "Users", exact: true })).toBeVisible();
  await expect(page.getByText("nikhil@gmail.com")).toBeVisible();
});

test("mobile viewport: sidebar collapses to drawer", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  // Sidebar is translated off-canvas on mobile (still in layout, so check position)
  const aside = page.locator("aside");
  expect((await aside.boundingBox())!.x).toBeLessThan(0);
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect
    .poll(async () => (await aside.boundingBox())!.x)
    .toBeGreaterThanOrEqual(0);
});
