import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_health(client):
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


async def test_ready(client):
    res = await client.get("/api/v1/health/ready")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"


async def test_request_id_header(client):
    res = await client.get("/api/v1/health", headers={"x-request-id": "test-req-123"})
    assert res.headers["x-request-id"] == "test-req-123"


async def test_request_id_generated(client):
    res = await client.get("/api/v1/health")
    assert res.headers["x-request-id"]


async def test_unknown_route_returns_404(client):
    res = await client.get("/api/v1/nonexistent")
    assert res.status_code == 404


async def test_openapi_available(client):
    res = await client.get("/api/openapi.json")
    assert res.status_code == 200
    assert "paths" in res.json()


async def test_cors_preflight(client):
    res = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.status_code in (200, 204)
    assert "access-control-allow-origin" in res.headers
