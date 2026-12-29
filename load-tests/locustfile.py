"""Locust load test for the Distributed Job Scheduler API.

Usage:
    # headless, 50 users, spawn 5/s, run 60s
    locust -f load-tests/locustfile.py --headless -u 50 -r 5 -t 60s \
        --host http://localhost:8000

    # with web UI
    locust -f load-tests/locustfile.py --host http://localhost:8000

Credentials come from env vars (never hardcode secrets):
    DJS_LOAD_EMAIL / DJS_LOAD_PASSWORD

The user logs in once per simulated user, then exercises a realistic mix of
read-heavy dashboard traffic with occasional job creation. Job-creation
load-* rows can be cleaned up via the UI or DELETE /jobs/{id}.
"""

import os
import uuid

from locust import HttpUser, between, task

EMAIL = os.environ.get("DJS_LOAD_EMAIL", "admin@example.com")
PASSWORD = os.environ.get("DJS_LOAD_PASSWORD", "")


class JobSchedulerUser(HttpUser):
    wait_time = between(0.5, 2.0)
    host = os.environ.get("DJS_BASE_URL", "http://localhost:8000")

    def on_start(self):
        if not PASSWORD:
            raise RuntimeError("Set DJS_LOAD_EMAIL and DJS_LOAD_PASSWORD")
        res = self.client.post(
            "/api/v1/auth/login",
            json={"email": EMAIL, "password": PASSWORD},
            name="auth/login",
        )
        res.raise_for_status()
        token = res.json()["access_token"]
        self.client.headers.update({"Authorization": f"Bearer {token}"})

    @task(5)
    def list_jobs(self):
        self.client.get("/api/v1/jobs/", params={"page_size": 20}, name="jobs/list")

    @task(4)
    def dashboard_summary(self):
        self.client.get("/api/v1/summary", name="monitoring/summary")

    @task(3)
    def list_executions(self):
        self.client.get(
            "/api/v1/executions/", params={"page_size": 20}, name="executions/list"
        )

    @task(2)
    def list_workers(self):
        self.client.get("/api/v1/workers/", name="workers/list")

    @task(1)
    def create_job(self):
        self.client.post(
            "/api/v1/jobs/",
            json={
                "name": f"load-{uuid.uuid4().hex[:6]}",
                "task_type": "noop",
            },
            name="jobs/create",
        )

    @task(1)
    def list_schedules(self):
        self.client.get("/api/v1/schedules", params={"page_size": 20}, name="schedules/list")
