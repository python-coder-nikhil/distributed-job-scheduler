

async def test_register_first_user_is_admin(client):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "a@b.com", "password": "password123", "full_name": "A"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["user"]["role"] == "admin"
    assert body["access_token"]
    assert body["refresh_token"]


async def test_register_duplicate_email_conflicts(client, admin_auth):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "admin@test.com", "password": "password123"},
    )
    assert res.status_code == 409


async def test_register_weak_password_rejected(client):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "x@y.com", "password": "short"},
    )
    assert res.status_code == 422


async def test_login_success(client, admin_auth):
    res = await client.post(
        "/api/v1/auth/login", json={"email": "admin@test.com", "password": "password123"}
    )
    assert res.status_code == 200
    assert res.json()["user"]["email"] == "admin@test.com"


async def test_login_wrong_password(client, admin_auth):
    res = await client.post(
        "/api/v1/auth/login", json={"email": "admin@test.com", "password": "wrongpass1"}
    )
    assert res.status_code == 401


async def test_me_requires_auth(client):
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_me_returns_user(client, admin_auth):
    headers, _ = admin_auth
    res = await client.get("/api/v1/auth/me", headers=headers)
    assert res.status_code == 200
    assert res.json()["email"] == "admin@test.com"


async def test_refresh_rotates_token(client, admin_auth):
    _, data = admin_auth
    res = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert res.status_code == 200
    new_refresh = res.json()["refresh_token"]
    assert new_refresh != data["refresh_token"]
    # Old refresh token must now be rejected (rotation)
    res2 = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert res2.status_code == 401


async def test_logout_revokes_refresh(client, admin_auth):
    headers, data = admin_auth
    assert (await client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    res = await client.post("/api/v1/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert res.status_code == 401
