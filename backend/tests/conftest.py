import os

os.environ["AUTH_RATE_LIMIT"] = "10000/minute"  # tests issue many auth calls
os.environ["DB_NULL_POOL"] = "1"  # per-test event loops can't share pooled conns
# Tests TRUNCATE every table — never run them against the dev database.
os.environ["DATABASE_URL"] = "postgresql+asyncpg://djs:djs@localhost:5432/djs_test"
os.environ["DATABASE_URL_SYNC"] = "postgresql+psycopg2://djs:djs@localhost:5432/djs_test"

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db.session import engine
from app.main import app

TABLES = [
    "notifications",
    "job_logs",
    "job_executions",
    "job_dependencies",
    "job_schedules",
    "outbox_events",
    "jobs",
    "worker_heartbeats",
    "workers",
    "users",
]


@pytest_asyncio.fixture(autouse=True)
async def clean_db():
    async with engine.begin() as conn:
        for table in TABLES:
            await conn.execute(text(f"TRUNCATE {table} CASCADE"))
    yield


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def admin_auth(client):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "admin@test.com", "password": "password123", "full_name": "Admin"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data
