"""User management API tests (admin-only)."""


async def _make_user(client, email, role_expect=None):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "full_name": email.split("@")[0]},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_admin_lists_users(client, admin_auth):
    headers, _ = admin_auth
    res = await client.get("/api/v1/users/", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["meta"]["total"] >= 1
    assert body["data"][0]["email"] == "admin@test.com"
    assert "hashed_password" not in body["data"][0]


async def test_non_admin_cannot_list_or_update(client, admin_auth):
    headers, _ = admin_auth
    await _make_user(client, "second@test.com")
    # second user is a viewer
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "second@test.com", "password": "password123"},
    )
    viewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (await client.get("/api/v1/users/", headers=viewer_headers)).status_code == 403
    assert (
        await client.patch("/api/v1/users/1", json={"role": "admin"}, headers=viewer_headers)
    ).status_code == 403


async def test_admin_updates_role_and_status(client, admin_auth):
    headers, _ = admin_auth
    user = await _make_user(client, "target@test.com")
    uid = user["user"]["id"]

    res = await client.patch(f"/api/v1/users/{uid}", json={"role": "operator"}, headers=headers)
    assert res.status_code == 200
    assert res.json()["role"] == "operator"

    res = await client.patch(f"/api/v1/users/{uid}", json={"is_active": False}, headers=headers)
    assert res.status_code == 200
    assert res.json()["is_active"] is False

    # Disabled user can no longer log in
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "target@test.com", "password": "password123"},
    )
    assert login.status_code == 401

    # Re-enable
    res = await client.patch(f"/api/v1/users/{uid}", json={"is_active": True}, headers=headers)
    assert res.json()["is_active"] is True


async def test_admin_cannot_demote_or_disable_self(client, admin_auth):
    headers, data = admin_auth
    uid = data["user"]["id"]
    assert (
        await client.patch(f"/api/v1/users/{uid}", json={"is_active": False}, headers=headers)
    ).status_code == 409
    assert (
        await client.patch(f"/api/v1/users/{uid}", json={"role": "viewer"}, headers=headers)
    ).status_code == 409
    # Promoting self is fine
    res = await client.patch(f"/api/v1/users/{uid}", json={"role": "admin"}, headers=headers)
    assert res.status_code == 200


async def test_update_missing_user_404(client, admin_auth):
    headers, _ = admin_auth
    res = await client.patch("/api/v1/users/99999", json={"role": "viewer"}, headers=headers)
    assert res.status_code == 404
