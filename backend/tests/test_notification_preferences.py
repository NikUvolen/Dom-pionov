from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.auth import csrf, current_user
from backend.app.db import Base, get_db
from backend.app.events import order_event
from backend.app.extensions.models import Outbox, TelegramLink
from backend.app.main import app
from backend.app.models import Customer, Order, User


def test_owner_preferences_are_isolated_and_disable_order_events():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        first = User(
            phone="+79990000201",
            name="A",
            role="BUYER",
            password_hash="x",
            phone_verified=True,
        )
        second = User(
            phone="+79990000202",
            name="B",
            role="BUYER",
            password_hash="x",
            phone_verified=True,
        )
        db.add_all([first, second])
        db.flush()
        db.add_all(
            [
                TelegramLink(user_id=first.id, telegram_id="101", chat_id="101"),
                TelegramLink(user_id=second.id, telegram_id="102", chat_id="102"),
            ]
        )
        db.flush()
        customer = Customer(
            phone=first.phone, name=first.name, user_id=first.id, phone_verified=True
        )
        db.add(customer)
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="k",
            request_hash="h",
            status="NEW",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date.today(),
            flower_total=100,
            goods_total=100,
            total=100,
            discount_amount=0,
            discount_percent=0,
            prepayment_required=0,
        )
        db.add(order)
        db.commit()
        first_id, second_id, order_id = first.id, second.id, order.id
    active = [first_id]

    def override_db():
        with Session(engine) as db:
            yield db

    def override_user():
        with Session(engine) as db:
            return db.get(User, active[0])

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    app.dependency_overrides[csrf] = lambda: None
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/auth/notifications").json() == {
                "linked": True,
                "enabled": True,
            }
            assert client.patch(
                "/api/v1/auth/notifications", json={"enabled": False}
            ).json() == {"linked": True, "enabled": False}
            with Session(engine) as db:
                assert (
                    order_event(db, db.get(Order, order_id), "disabled", "hello")
                    is None
                )
                assert db.scalars(select(Outbox)).all() == []
            active[0] = second_id
            assert client.get("/api/v1/auth/notifications").json() == {
                "linked": True,
                "enabled": True,
            }
    finally:
        app.dependency_overrides.clear()


def test_unlinked_user_cannot_create_telegram_link_via_preference():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000203",
            name="C",
            role="BUYER",
            password_hash="x",
            phone_verified=False,
        )
        db.add(user)
        db.commit()
        uid = user.id

    def override_db():
        with Session(engine) as db:
            yield db

    def override_user():
        with Session(engine) as db:
            return db.get(User, uid)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    app.dependency_overrides[csrf] = lambda: None
    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/auth/notifications").json() == {
                "linked": False,
                "enabled": False,
            }
            assert (
                client.patch(
                    "/api/v1/auth/notifications", json={"enabled": True}
                ).status_code
                == 409
            )
        with Session(engine) as db:
            assert db.scalars(select(TelegramLink)).all() == []
    finally:
        app.dependency_overrides.clear()


def test_seller_event_is_not_affected_by_customer_preference(monkeypatch):
    from backend.app.events import seller_event

    monkeypatch.setenv("SELLER_TELEGRAM_CHAT_ID", "201")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        assert seller_event(db, event_key="seller:test", text="New order") is not None
        event = db.scalar(select(Outbox))
        assert event.recipient == "201"


def test_preference_change_requires_csrf(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000204",
            name="D",
            role="BUYER",
            password_hash="x",
            phone_verified=True,
        )
        db.add(user)
        db.commit()
        uid = user.id

    def override_db():
        with Session(engine) as db:
            yield db

    def override_user():
        with Session(engine) as db:
            return db.get(User, uid)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    try:
        with TestClient(app) as client:
            assert (
                client.patch(
                    "/api/v1/auth/notifications", json={"enabled": False}
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()
