# Frontend — Distributed Job Scheduler

React 19 + TypeScript admin dashboard for the scheduler.

- **Stack:** Vite, Tailwind CSS 4, TanStack Query, Zustand,
  React Hook Form + Zod, Recharts, Framer Motion, Lucide icons.
- **Pages:** dashboard, jobs (list/detail/create with dependencies),
  executions, schedules, workers, queues, analytics, logs, users,
  settings — see `src/pages/`.
- **Real-time:** SSE stream (`src/lib/events.ts`) with token refresh on
  reconnect.
- **Auth:** JWT access/refresh via `src/lib/api.ts`.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api → :8000
npm run typecheck  # tsc --noEmit
npm run lint       # oxlint
npm run test       # vitest
npm run build      # production build
npx playwright test  # E2E (requires backend stack running)
```

See the root `README.md` for the full project.
