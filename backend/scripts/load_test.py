"""Load test for the DJS API + execution pipeline.

Usage:
    DJS_LOAD_EMAIL=you@example.com DJS_LOAD_PASSWORD=secret \
        .venv/bin/python scripts/load_test.py [concurrency] [requests_per_worker]

Hits the live API: auth -> create jobs -> execute -> poll executions.
Reports latency percentiles and error counts. Read-only-ish: creates jobs
named load-* (clean them up via the UI or DELETE /jobs/{id}).
"""

import asyncio
import os
import sys
import time
import uuid

import httpx

BASE = "http://localhost:8000/api/v1"
EMAIL = os.environ.get("DJS_LOAD_EMAIL", "admin@example.com")
PASSWORD = os.environ.get("DJS_LOAD_PASSWORD", "")


async def worker(
    client: httpx.AsyncClient,
    headers: dict,
    wid: int,
    n: int,
    lat: list[float],
    errs: list[str],
):
    for i in range(n):
        t0 = time.perf_counter()
        try:
            # Alternate read-heavy and write paths
            if i % 3 == 0:
                r = await client.get("/executions/", headers=headers, params={"page_size": 20})
            elif i % 3 == 1:
                r = await client.get("/summary", headers=headers)
            else:
                r = await client.post(
                    "/jobs/",
                    headers=headers,
                    json={"name": f"load-{uuid.uuid4().hex[:6]}", "task_type": "noop"},
                )
            lat.append((time.perf_counter() - t0) * 1000)
            if r.status_code >= 400:
                errs.append(f"{r.status_code} {r.url.path}")
        except Exception as exc:
            errs.append(type(exc).__name__)


async def main():
    if not PASSWORD:
        print("Set DJS_LOAD_EMAIL and DJS_LOAD_PASSWORD env vars first.")
        sys.exit(1)

    conc = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    per = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    async with httpx.AsyncClient(base_url=BASE, timeout=30) as c:
        r = await c.post("/auth/login", json={"email": EMAIL, "password": PASSWORD})
        r.raise_for_status()
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # Warmup
        await c.get("/summary", headers=headers)

        lat: list[float] = []
        errs: list[str] = []
        t0 = time.perf_counter()
        await asyncio.gather(*[worker(c, headers, i, per, lat, errs) for i in range(conc)])
        elapsed = time.perf_counter() - t0

    lat.sort()
    total = len(lat)

    def p(q: float) -> float:
        return lat[min(total - 1, int(total * q))] if lat else 0.0

    print(f"requests: {total} | concurrency: {conc} | duration: {elapsed:.1f}s")
    print(f"throughput: {total / elapsed:.1f} req/s")
    print(
        f"latency ms — p50: {p(0.5):.0f}  p95: {p(0.95):.0f}  "
        f"p99: {p(0.99):.0f}  max: {lat[-1] if lat else 0:.0f}"
    )
    print(f"errors: {len(errs)}", errs[:5] if errs else "")


if __name__ == "__main__":
    asyncio.run(main())
