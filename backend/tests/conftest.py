"""Pytest harness for the wiring subsystem against local Postgres + Redis.

The local verification stack runs Postgres on 127.0.0.1:15432 and Redis on
127.0.0.1:16379 (the same ports used by the task's reference run).  The
compose deployment uses the default container ports instead.
"""
import os

os.environ.setdefault("DATABASE_URL", "postgresql://lab@127.0.0.1:15432/lab")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:16379/0")
os.environ.setdefault(
    "JWT_SECRET",
    "bbd5d348e91c486175f08ad5dcfaf230763a1e58487b9237ad4ea918c99efc54",
)
os.environ.setdefault("SEED_DEMO", "false")
os.environ.setdefault("DEMO_PASSWORD", "Local-piano-2026!")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.app import app  # noqa: E402
from src.cache import client as redis_client  # noqa: E402
from src.database import pool  # noqa: E402
from src.enums import Role  # noqa: E402
from src.models import users  # noqa: E402
from src.security import password_digest  # noqa: E402

PASSWORD = "Local-piano-2026!"


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session", autouse=True)
def accounts(client):
    with pool.connection() as conn:
        for role in Role:
            if users.by_username(conn, role.value) is None:
                users.insert(conn, role.value, role.value, password_digest(PASSWORD))
        return {role.value: users.by_username(conn, role.value) for role in Role}


@pytest.fixture(autouse=True)
def clean_tables():
    with pool.connection() as conn:
        conn.execute("TRUNCATE wiring_batch_decisions, wiring_controls, wiring_cases RESTART IDENTITY CASCADE")
        conn.execute("TRUNCATE reviews, runs, datasets, audit_events RESTART IDENTITY CASCADE")
    try:
        redis_client.flushdb()
    except Exception:
        pass
    yield


def login(client, username: str) -> dict:
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth(client):
    def _auth(username: str = "analyst") -> dict:
        return login(client, username)
    return _auth
