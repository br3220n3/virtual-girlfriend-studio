"""I test usano un database separato (vgs_test) e lo ricreano da zero con le migrazioni Alembic."""
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest

ADMIN_URL = os.environ.get("VGS_TEST_ADMIN_URL", "postgresql://vgs:vgs@localhost:5432/vgs")
TEST_DB = "vgs_test"
_base = ADMIN_URL.rsplit("/", 1)[0]
os.environ["VGS_DATABASE_URL"] = _base.replace("postgresql://", "postgresql+psycopg://") + f"/{TEST_DB}"
os.environ["VGS_COOKIE_SECURE"] = "false"
# Nei test niente download: embedding calcolati dalle parole
os.environ["VGS_EMBEDDING_MODEL"] = "hash"
# Lo scheduler dei messaggi spontanei nei test si chiama a mano
os.environ["VGS_SPONTANEOUS_CHECK_SECONDS"] = "0"

API_DIR = Path(__file__).resolve().parents[1]


def _recreate_database() -> None:
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API_DIR, check=True, env=os.environ)


_recreate_database()

# Importati solo dopo aver impostato VGS_DATABASE_URL
import httpx  # noqa: E402

from app.auth.service import create_user, login_limiter  # noqa: E402
from app.core.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.providers.registry import load_models  # noqa: E402

PASSWORD = "password-di-test-123"


@pytest.fixture(scope="session", autouse=True)
def fast_mock():
    """Il provider finto risponde senza pause durante i test."""
    for m in load_models().values():
        if m.adapter == "mock":
            m.options["delay_seconds"] = 0


@pytest.fixture(scope="session")
async def user():
    async with SessionLocal() as db:
        return await create_user(db, "andrea", "Andrea", PASSWORD)


@pytest.fixture
async def client():
    login_limiter._failures.clear()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def logged(client, user):
    r = await client.post("/api/auth/login", json={"username": "andrea", "password": PASSWORD})
    assert r.status_code == 200
    return client
