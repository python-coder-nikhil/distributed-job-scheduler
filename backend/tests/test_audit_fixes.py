"""Regression tests for issues found in the production-readiness audit."""


JOB = {
    "name": "audit-job",
    "task_type": "noop",
    "payload": {},
}


async def _make_job(client, headers, name="audit-job"):
    res = await client.post(
        "/api/v1/jobs/", json={**JOB, "name": name}, headers=headers
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _make_viewer(client, admin_headers):
    """Register a second user (role=viewer) and return its auth headers."""
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "viewer@test.com", "password": "password123"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


# ---------------------------------------------------------------- RBAC


async def test_viewer_cannot_cancel_execution(client, admin_auth):
    headers, _ = admin_auth
    viewer = await _make_viewer(client, headers)
    job = await _make_job(client, headers)
    ex = (
        await client.post(f"/api/v1/jobs/{job['id']}/execute", headers=headers)
    ).json()
    res = await client.post(f"/api/v1/executions/{ex['id']}/cancel", headers=viewer)
    assert res.status_code == 403


async def test_viewer_cannot_replay_dlq(client, admin_auth):
    viewer = await _make_viewer(client, admin_auth[0])
    res = await client.post("/api/v1/queues/dlq/replay", headers=viewer)
    assert res.status_code == 403


async def test_operator_can_cancel_execution(client, admin_auth):
    """Sanity: admin (superset of operator) still can."""
    headers, _ = admin_auth
    job = await _make_job(client, headers)
    ex = (
        await client.post(f"/api/v1/jobs/{job['id']}/execute", headers=headers)
    ).json()
    res = await client.post(f"/api/v1/executions/{ex['id']}/cancel", headers=headers)
    assert res.status_code == 200


# ------------------------------------------------------- Dependencies API


async def test_dependency_lifecycle(client, admin_auth):
    headers, _ = admin_auth
    a = await _make_job(client, headers, "dep-a")
    b = await _make_job(client, headers, "dep-b")

    res = await client.post(
        f"/api/v1/jobs/{a['id']}/dependencies",
        json={"depends_on_job_id": b["id"]},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    assert res.json()["depends_on_job_id"] == b["id"]
    assert res.json()["depends_on_name"] == "dep-b"

    # JobOut embeds dependencies with resolved names
    detail = (await client.get(f"/api/v1/jobs/{a['id']}", headers=headers)).json()
    assert detail["dependencies"][0]["depends_on_name"] == "dep-b"

    res = await client.get(f"/api/v1/jobs/{a['id']}/dependencies", headers=headers)
    assert len(res.json()) == 1

    res = await client.delete(
        f"/api/v1/jobs/{a['id']}/dependencies/{b['id']}", headers=headers
    )
    assert res.status_code == 204
    res = await client.get(f"/api/v1/jobs/{a['id']}/dependencies", headers=headers)
    assert res.json() == []


async def test_dependency_rejects_self_and_duplicates(client, admin_auth):
    headers, _ = admin_auth
    a = await _make_job(client, headers, "self-dep")
    res = await client.post(
        f"/api/v1/jobs/{a['id']}/dependencies",
        json={"depends_on_job_id": a["id"]},
        headers=headers,
    )
    assert res.status_code == 422

    b = await _make_job(client, headers, "dup-dep")
    for _ in range(2):
        res = await client.post(
            f"/api/v1/jobs/{a['id']}/dependencies",
            json={"depends_on_job_id": b["id"]},
            headers=headers,
        )
    assert res.status_code == 409


async def test_dependency_cycle_rejected(client, admin_auth):
    headers, _ = admin_auth
    a = await _make_job(client, headers, "cycle-a")
    b = await _make_job(client, headers, "cycle-b")
    c = await _make_job(client, headers, "cycle-c")

    # a -> b -> c is fine
    assert (
        await client.post(
            f"/api/v1/jobs/{a['id']}/dependencies",
            json={"depends_on_job_id": b["id"]},
            headers=headers,
        )
    ).status_code == 201
    assert (
        await client.post(
            f"/api/v1/jobs/{b['id']}/dependencies",
            json={"depends_on_job_id": c["id"]},
            headers=headers,
        )
    ).status_code == 201
    # c -> a would close the cycle a->b->c->a
    res = await client.post(
        f"/api/v1/jobs/{c['id']}/dependencies",
        json={"depends_on_job_id": a["id"]},
        headers=headers,
    )
    assert res.status_code == 422
    assert "cycle" in res.json()["detail"].lower()


async def test_dependency_missing_job_404(client, admin_auth):
    headers, _ = admin_auth
    a = await _make_job(client, headers, "missing-dep")
    res = await client.post(
        f"/api/v1/jobs/{a['id']}/dependencies",
        json={"depends_on_job_id": 999999},
        headers=headers,
    )
    assert res.status_code == 404


async def test_viewer_cannot_manage_dependencies(client, admin_auth):
    headers, _ = admin_auth
    viewer = await _make_viewer(client, headers)
    a = await _make_job(client, headers, "viewer-dep")
    b = await _make_job(client, headers, "viewer-dep-b")
    res = await client.post(
        f"/api/v1/jobs/{a['id']}/dependencies",
        json={"depends_on_job_id": b["id"]},
        headers=viewer,
    )
    assert res.status_code == 403
