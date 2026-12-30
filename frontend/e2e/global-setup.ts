import { request } from "@playwright/test";

const BASE = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
const PASSWORD = process.env.E2E_PASSWORD ?? "E2eTestPassword123!";

/**
 * Ensure a known admin user exists before the suite runs.
 * The first registered user becomes admin; on an already-seeded
 * environment a 409 (email taken) is fine — the account already exists.
 */
export default async function globalSetup() {
  const ctx = await request.newContext({ baseURL: BASE });
  const res = await ctx.post("/api/v1/auth/register", {
    data: { email: EMAIL, password: PASSWORD, full_name: "E2E Admin" },
  });
  if (res.status() !== 201 && res.status() !== 409) {
    throw new Error(`E2E user setup failed: ${res.status()} ${await res.text()}`);
  }

  // The first registered user becomes admin. On an already-seeded database
  // the E2E user is a viewer — warn so admin-only tests don't fail silently.
  if (res.status() === 409) {
    const login = await ctx.post("/api/v1/auth/login", {
      data: { email: EMAIL, password: PASSWORD },
    });
    const { access_token } = await login.json();
    const me = await ctx.get("/api/v1/auth/me", {
      headers: { Authorization: `Bearer ${access_token}` },
    });
    const { role } = await me.json();
    if (role !== "admin") {
      console.warn(
        `[e2e] ${EMAIL} exists but is not admin — admin-only tests will fail. ` +
          `Set E2E_EMAIL/E2E_PASSWORD to an admin account or reset the DB.`,
      );
    }
  }
  await ctx.dispose();
}
