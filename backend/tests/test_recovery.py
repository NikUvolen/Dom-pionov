from fastapi.testclient import TestClient

from backend.app.main import app


def test_recovery_request_route_is_not_a_missing_endpoint(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    response = TestClient(app).post(
        "/api/v1/auth/recovery/request", json={"phone": "bad"}
    )
    assert response.status_code != 404


def test_recovery_is_private_one_time_and_revokes_sessions(monkeypatch):
    from datetime import UTC, datetime, timedelta
    from urllib.parse import parse_qs, urlparse

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session
    from sqlalchemy.pool import StaticPool

    from backend.app import events
    from backend.app.auth import passwords
    from backend.app.db import Base, get_db
    from backend.app.extensions.models import Outbox, TelegramLink
    from backend.app.models import AuthSession, User

    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("PUBLIC_APP_URL", "https://example.test")
    monkeypatch.setattr(events, "dispatch", lambda _: None)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000141",
            name="A",
            role="BUYER",
            phone_verified=True,
            password_hash=passwords.hash("old-password"),
        )
        db.add(user)
        db.flush()
        db.add(TelegramLink(user_id=user.id, telegram_id="123", chat_id="123"))
        db.add(
            AuthSession(
                user_id=user.id,
                refresh_hash="a" * 64,
                expires_at=datetime.now(UTC) + timedelta(days=1),
                revoked=False,
            )
        )
        db.commit()

    def override_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/auth/recovery/request", json={"phone": "+79990000141"}
            )
            assert response.status_code == 200 and "token" not in response.text
            with Session(engine) as db:
                event = db.scalar(select(Outbox))
                assert event is not None
                link = urlparse(event.text.split()[-1])
                assert not link.query, (
                    "Recovery bearer must never reach access logs or Referer"
                )
                token = parse_qs(link.fragment)["token"][0]
            assert (
                client.post(
                    "/api/v1/auth/recovery/complete",
                    json={"token": token, "password": "new-password"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/v1/auth/recovery/complete",
                    json={"token": token, "password": "new-password"},
                ).status_code
                == 400
            )
            with Session(engine) as db:
                assert db.scalar(select(AuthSession)).revoked is True
                assert passwords.verify(
                    "new-password", db.scalar(select(User)).password_hash
                )
    finally:
        app.dependency_overrides.clear()


def test_order_composition_edit_endpoint_is_protected(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    assert TestClient(app).post(
        "/api/v1/admin/orders/1/composition", json={}
    ).status_code in (401, 403)
