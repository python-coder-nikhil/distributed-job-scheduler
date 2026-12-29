JOB = {
    "name": "nightly-report",
    "description": "Generate nightly report",
    "task_type": "generate_report",
    "payload": {"format": "pdf"},
    "priority": 3,
    "timeout_seconds": 600,
    "max_retries": 2,
    "retry_delay_seconds": 30,
}


async def test_create_job(client, admin_auth):
    headers, _ = admin_auth
    res = await client.post("/api/v1/jobs/", json=JOB, headers=headers)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["name"] == "nightly-report"
    assert body["status"] == "active"
    assert body["payload"] == {"format": "pdf"}


async def test_create_job_with_cron_schedule(client, admin_auth):
    headers, _ = admin_auth
    payload = {
        **JOB,
        "schedules": [{"kind": "cron", "cron_expr": "*/15 * * * *", "timezone": "UTC"}],
    }
    res = await client.post("/api/v1/jobs/", json=payload, headers=headers)
    assert res.status_code == 201, res.text
    sched = res.json()["schedules"][0]
    assert sched["kind"] == "cron"
    assert sched["next_run_at"] is not None


async def test_create_job_invalid_cron_rejected(client, admin_auth):
    headers, _ = admin_auth
    payload = {**JOB, "schedules": [{"kind": "cron", "cron_expr": "not a cron"}]}
    res = await client.post("/api/v1/jobs/", json=payload, headers=headers)
    assert res.status_code == 422


async def test_create_job_once_requires_run_at(client, admin_auth):
    headers, _ = admin_auth
    payload = {**JOB, "schedules": [{"kind": "once"}]}
    res = await client.post("/api/v1/jobs/", json=payload, headers=headers)
    assert res.status_code == 422


async def test_list_jobs_pagination_and_search(client, admin_auth):
    headers, _ = admin_auth
    for i in range(3):
        await client.post("/api/v1/jobs/", json={**JOB, "name": f"job-{i}"}, headers=headers)
    res = await client.get("/api/v1/jobs/", params={"page_size": 2}, headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["meta"]["total"] == 3
    assert len(body["data"]) == 2
    res = await client.get("/api/v1/jobs/", params={"q": "job-1"}, headers=headers)
    assert res.json()["meta"]["total"] == 1


async def test_list_jobs_sort_and_filters(client, admin_auth):
    headers, _ = admin_auth
    for i, prio in enumerate([1, 5, 10]):
        await client.post(
            "/api/v1/jobs/",
            json={**JOB, "name": f"sort-{i}", "priority": prio},
            headers=headers,
        )

    res = await client.get(
        "/api/v1/jobs/", params={"sort": "priority", "order": "asc"}, headers=headers
    )
    assert res.status_code == 200
    priorities = [j["priority"] for j in res.json()["data"]]
    assert priorities == sorted(priorities)

    res = await client.get(
        "/api/v1/jobs/",
        params={"priority": 5, "sort": "name", "order": "asc"},
        headers=headers,
    )
    data = res.json()["data"]
    assert all(j["priority"] == 5 for j in data)
    assert [j["name"] for j in data] == sorted(j["name"] for j in data)

    res = await client.get(
        "/api/v1/jobs/", params={"created_after": "2999-01-01T00:00:00"}, headers=headers
    )
    assert res.json()["meta"]["total"] == 0
    # last_execution_at is present in list payloads (null before any run)
    res = await client.get("/api/v1/jobs/", params={"page_size": 1}, headers=headers)
    assert "last_execution_at" in res.json()["data"][0]


async def test_jobs_require_auth(client):
    assert (await client.get("/api/v1/jobs/")).status_code == 401
    assert (await client.post("/api/v1/jobs/", json=JOB)).status_code == 401


async def test_job_lifecycle(client, admin_auth):
    headers, _ = admin_auth
    job = (await client.post("/api/v1/jobs/", json=JOB, headers=headers)).json()
    jid = job["id"]

    # execute now -> creates pending execution + outbox event
    res = await client.post(f"/api/v1/jobs/{jid}/execute", headers=headers)
    assert res.status_code == 201
    assert res.json()["status"] == "pending"

    # pause / resume
    res = await client.post(f"/api/v1/jobs/{jid}/pause", headers=headers)
    assert res.json()["status"] == "paused"
    res = await client.post(f"/api/v1/jobs/{jid}/execute", headers=headers)
    assert res.status_code == 409  # paused job cannot execute
    res = await client.post(f"/api/v1/jobs/{jid}/resume", headers=headers)
    assert res.json()["status"] == "active"

    # executions list
    res = await client.get(f"/api/v1/jobs/{jid}/executions", headers=headers)
    assert res.json()["meta"]["total"] == 1

    # patch
    res = await client.patch(f"/api/v1/jobs/{jid}", json={"priority": 1}, headers=headers)
    assert res.json()["priority"] == 1

    # cancel
    res = await client.post(f"/api/v1/jobs/{jid}/cancel", headers=headers)
    assert res.json()["cancelled"] == 1

    # delete
    assert (await client.delete(f"/api/v1/jobs/{jid}", headers=headers)).status_code == 204
    assert (await client.get(f"/api/v1/jobs/{jid}", headers=headers)).status_code == 404


async def test_viewer_cannot_mutate(client, admin_auth):
    headers, _ = admin_auth
    # second user is viewer by default
    await client.post(
        "/api/v1/auth/register",
        json={"email": "viewer@test.com", "password": "password123"},
    )
    login = await client.post(
        "/api/v1/auth/login", json={"email": "viewer@test.com", "password": "password123"}
    )
    viewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    res = await client.post("/api/v1/jobs/", json=JOB, headers=viewer_headers)
    assert res.status_code == 403
    # but can read
    assert (await client.get("/api/v1/jobs/", headers=viewer_headers)).status_code == 200


async def test_schedule_toggle_enable_disable(client, admin_auth):
    """PATCH /schedules/{id} toggles enabled and maintains next_run_at:
    disable clears it, enable recomputes it."""
    headers, _ = admin_auth
    res = await client.post(
        "/api/v1/jobs/",
        json={**JOB, "schedules": [{"kind": "cron", "cron_expr": "*/15 * * * *"}]},
        headers=headers,
    )
    sid = res.json()["schedules"][0]["id"]

    # disable -> enabled false, next_run_at cleared
    r = await client.patch(f"/api/v1/schedules/{sid}", json={"enabled": False}, headers=headers)
    assert r.status_code == 200
    assert r.json()["enabled"] is False
    assert r.json()["next_run_at"] is None

    # enable -> recomputes next_run_at for the cron schedule
    r = await client.patch(f"/api/v1/schedules/{sid}", json={"enabled": True}, headers=headers)
    assert r.status_code == 200
    assert r.json()["enabled"] is True
    assert r.json()["next_run_at"] is not None
