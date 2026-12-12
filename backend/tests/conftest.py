import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://dom_pionov@127.0.0.1:55432/kiosk_20261213_test",
)
os.environ["COOKIE_SECURE"] = "false"
os.environ["TELEGRAM_NOTIFICATIONS"] = "false"
os.environ["TELEGRAM_BOT_USERNAME"] = "kiosk_test_bot"
os.environ["TELEGRAM_POLLING"] = "false"
assert os.environ["DATABASE_URL"].endswith(
    ("/kiosk_20261213_test", "/pionov_test", "/kiosk_clean_test")
), "Tests require the dedicated kiosk test database"

from backend.app.auth import passwords
from backend.app.db import Base, SessionLocal
from backend.app.main import app
from backend.app.models import User


@pytest.fixture
def client():
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(delete(table))
        db.add(
            User(
                phone="+79990000001",
                name="Владелец",
                password_hash=passwords.hash("owner-password"),
                role="SELLER",
                is_active=True,
            )
        )
        db.commit()
    with TestClient(app) as c:
        yield c


def login(c):
    r = c.post(
        "/api/v1/auth/login",
        json={"phone": "+79990000001", "password": "owner-password"},
    )
    assert r.status_code == 200, r.text
    c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
