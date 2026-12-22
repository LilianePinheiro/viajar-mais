import os
import threading
import time

PORT = 8911
BASE = f"http://127.0.0.1:{PORT}"
os.environ.update({
    "ENVIRONMENT": "production", "APP_PASSWORD": "senha-de-teste", "SESSION_SECRET": "x" * 40,
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres@localhost:5433/viajar_test"),
    "REDIS_URL": os.environ.get("TEST_REDIS_URL", "redis://localhost:6380/1"),
    "TRAVELPAYOUTS_TOKEN": "tp-token", "TRAVELPAYOUTS_BASE_URL": BASE, "DUFFEL_TOKEN": "duffel_live_x",
    "DUFFEL_BASE_URL": BASE, "SEATS_AERO_API_KEY": "sa-key", "SEATS_AERO_BASE_URL": BASE + "/partnerapi",
    "PTAX_BASE_URL": BASE + "/odata", "TELEGRAM_BOT_TOKEN": "tg-token", "TELEGRAM_CHAT_ID": "1",
    "TELEGRAM_BASE_URL": BASE, "SMTP_HOST": "127.0.0.1", "SMTP_PORT": "8912", "SMTP_SECURITY": "none",
    "SMTP_FROM": "de@example.com", "ALERT_EMAIL_TO": "para@example.com", "PUBLIC_URL": "http://localhost:3000",
})

import pytest  # noqa: E402
import uvicorn  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402, F401
from app.db import Base, get_engine, new_session  # noqa: E402
from app.services import cache  # noqa: E402
from tests import fake_upstream  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def upstream():
    assert "test" in os.environ["DATABASE_URL"], "os testes apagam o banco: use um banco de teste"
    srv = uvicorn.Server(uvicorn.Config(fake_upstream.app, port=PORT, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    yield
    srv.should_exit = True


@pytest.fixture(autouse=True)
def clean():
    Base.metadata.drop_all(get_engine())
    Base.metadata.create_all(get_engine())
    cache.client().flushdb()
    fake_upstream.state.update(telegram=[], calls=[], fail=set(), duffel_live=True, factor=1.0, chats=[])


@pytest.fixture
def up():
    return fake_upstream.state


@pytest.fixture
def db():
    with new_session() as s:
        yield s


@pytest.fixture
def fx(db):
    from app.connectors.fx import Ptax, refresh_rates
    return refresh_rates(db, Ptax())


@pytest.fixture
def api():
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/login", json={"password": "senha-de-teste"}).status_code == 200
        yield c
