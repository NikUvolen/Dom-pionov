from decimal import Decimal

from backend.app.recommendations import build_suggestions


def test_mood_prefers_matching_colors_without_explicit_color():
    rows = [
        {"id": 1, "color": "красный", "available": 10, "price": Decimal(100)},
        {"id": 2, "color": "розовый", "available": 10, "price": Decimal(100)},
    ]
    out = build_suggestions(
        rows,
        color="",
        mood="нежное",
        occasion="",
        quantity=3,
        budget=Decimal(500),
        price_for=lambda row, n: row["price"] * n,
    )
    assert out[0]["variety_id"] == 2


def test_packaging_cost_is_included_in_budget():
    rows = [{"id": 1, "color": "pink", "available": 10, "price": Decimal(100)}]
    out = build_suggestions(
        rows,
        color="pink",
        mood="",
        occasion="",
        quantity=3,
        budget=Decimal(350),
        price_for=lambda row, n: row["price"] * n + Decimal(100),
    )
    assert not any(item["quantity"] == 3 for item in out)


def test_alternative_explains_quantity_and_price_difference():
    rows = [{"id": 1, "color": "pink", "available": 2, "price": Decimal(100)}]
    out = build_suggestions(
        rows,
        color="pink",
        mood="",
        occasion="",
        quantity=3,
        budget=Decimal(500),
        price_for=lambda row, n: row["price"] * n,
    )
    assert out[0]["quantity"] == 2
    assert out[0]["quantity_difference"] == -1
    assert out[0]["price"] == "200"


def test_order_item_records_packaging_sale_price_snapshot():
    from backend.app.models import OrderItem

    assert "decoration_total" in OrderItem.__table__.columns


def test_alternative_shows_difference_in_price_and_quantity():
    rows = [
        {"id": 1, "color": "pink", "available": 10, "price": Decimal(100)},
        {"id": 2, "color": "red", "available": 2, "price": Decimal(120)},
    ]
    result = build_suggestions(
        rows,
        color="pink",
        mood="нежное",
        occasion="подарок",
        quantity=3,
        budget=Decimal(500),
        price_for=lambda row, n: row["price"] * n,
    )
    assert result[1]["quantity_difference"] == -1
    assert Decimal(result[1]["price_difference"]) == Decimal(-60)


def test_explicit_color_has_precedence_over_mood():
    rows = [
        {"id": 1, "color": "красный", "available": 10, "price": Decimal(100)},
        {"id": 2, "color": "розовый", "available": 10, "price": Decimal(100)},
    ]
    result = build_suggestions(
        rows,
        color="красный",
        mood="нежное",
        occasion="",
        quantity=3,
        budget=Decimal(500),
        price_for=lambda row, n: row["price"] * n,
    )
    assert result[0]["variety_id"] == 1


def test_non_monotonic_packaging_norm_still_finds_largest_feasible_size():
    rows = [{"id": 1, "color": "pink", "available": 10, "price": Decimal(1)}]
    result = build_suggestions(
        rows,
        color="pink",
        mood="",
        occasion="",
        quantity=10,
        budget=Decimal(20),
        price_for=lambda row, n: Decimal(100 if 4 <= n <= 7 else n),
    )
    assert result[0]["quantity"] == 10


def test_console_reset_is_audited_and_revokes_sessions():
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from backend.app.cli import reset_seller_password
    from backend.app.db import Base
    from backend.app.models import AuditEvent, AuthSession, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000111",
            name="owner",
            role="SELLER",
            password_hash="old",
            phone_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(
            AuthSession(
                user_id=user.id,
                refresh_hash="x" * 64,
                expires_at=datetime.now(UTC) + timedelta(days=1),
                revoked=False,
            )
        )
        db.commit()
        reset_seller_password(
            db, phone=user.phone, password="new-password", reason="Утерян доступ"
        )
        assert db.scalar(select(AuthSession)).revoked
        entry = db.scalar(select(AuditEvent))
        assert (
            entry.event == "SELLER_PASSWORD_RESET"
            and entry.target_user_id == user.id
            and entry.reason == "Утерян доступ"
        )
        assert "new-password" not in str(entry.__dict__)


def test_console_reset_rejects_buyers_and_empty_reason_without_changes():
    import pytest
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from backend.app.cli import reset_seller_password
    from backend.app.db import Base
    from backend.app.models import AuditEvent, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        buyer = User(
            phone="+79990000112",
            name="buyer",
            role="BUYER",
            password_hash="before",
            phone_verified=True,
        )
        seller = User(
            phone="+79990000113",
            name="seller",
            role="SELLER",
            password_hash="before",
            phone_verified=True,
        )
        db.add_all([buyer, seller])
        db.commit()
        with pytest.raises(ValueError):
            reset_seller_password(
                db, phone=buyer.phone, password="new-password", reason="reason"
            )
        with pytest.raises(ValueError):
            reset_seller_password(
                db, phone=seller.phone, password="new-password", reason="   "
            )
        assert buyer.password_hash == "before" and seller.password_hash == "before"
        assert db.scalars(select(AuditEvent)).all() == []


def test_recommendations_use_actual_price_and_packaging_norm():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.models import CutBatch, Material, MaterialNorm, User, Variety
    from backend.app.recommendations import RecommendationInput, recommend

    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        buyer = User(
            phone="+79990000114",
            name="buyer",
            role="BUYER",
            password_hash="x",
            phone_verified=False,
        )
        flower = Variety(name="P", color="розовый", price=100, active=True)
        material = Material(
            name="Film",
            kind="FILM",
            unit="m",
            sale_price=100,
            unit_cost=0,
            stock=10,
            reserved=0,
            active=True,
        )
        db.add_all([buyer, flower, material])
        db.flush()
        db.add_all(
            [
                CutBatch(
                    variety_id=flower.id,
                    stage="BUD",
                    cut_date=today,
                    stock=10,
                    reserved=0,
                ),
                MaterialNorm(
                    kind="FILM",
                    min_stems=1,
                    max_stems=9,
                    quantity=Decimal("0.6"),
                    increment_per_ten=0,
                ),
            ]
        )
        db.commit()
        result = recommend(
            RecommendationInput(
                occasion="подарок",
                mood="нежное",
                color="розовый",
                size=3,
                budget=Decimal(350),
                packaging_id=material.id,
                desired_date=today,
            ),
            db,
            buyer,
        )
        assert result["items"][0]["quantity"] == 2
        assert Decimal(result["total"]) == Decimal(260)


def test_login_rechecks_password_after_owner_reset(monkeypatch):
    import pytest
    from fastapi import HTTPException, Response
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from starlette.requests import Request

    from backend.app import auth_service
    from backend.app.cli import reset_seller_password
    from backend.app.db import Base
    from backend.app.models import User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setattr(auth_service, "check_attempts", lambda *args: None)
    with Session(engine, expire_on_commit=False) as first:
        user = User(
            phone="+79990000115",
            name="owner",
            role="SELLER",
            password_hash=auth_service.passwords.hash("old-password"),
            phone_verified=True,
        )
        first.add(user)
        first.commit()
        with Session(engine) as second:
            reset_seller_password(
                second, phone=user.phone, password="new-password", reason="reset"
            )
        request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/",
                "headers": [],
                "client": ("127.0.0.1", 1),
                "server": ("test", 80),
                "scheme": "http",
                "query_string": b"",
            }
        )
        with pytest.raises(HTTPException) as exc:
            auth_service.login(
                auth_service.Credentials(phone=user.phone, password="old-password"),
                request,
                Response(),
                first,
            )
        assert exc.value.status_code == 401


def test_refresh_and_console_reset_do_not_revive_session(monkeypatch):
    import hashlib
    import os
    from concurrent.futures import ThreadPoolExecutor
    from datetime import UTC, datetime, timedelta
    from threading import Barrier

    import pytest
    from fastapi import HTTPException, Response
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from backend.app.auth_service import passwords, refresh
    from backend.app.cli import reset_seller_password
    from backend.app.db import Base
    from backend.app.models import AuthSession, User

    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required")
    engine = create_engine(url)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    token = "r" * 64
    with Session(engine) as db:
        user = User(
            phone="+79990000116",
            name="owner",
            role="SELLER",
            password_hash=passwords.hash("old-password"),
            phone_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(
            AuthSession(
                user_id=user.id,
                refresh_hash=hashlib.sha256(token.encode()).hexdigest(),
                expires_at=datetime.now(UTC) + timedelta(days=1),
                revoked=False,
            )
        )
        db.commit()
        uid = user.id
    gate = Barrier(2)

    def run_refresh():
        with Session(engine) as db:
            gate.wait(timeout=10)
            try:
                refresh(Response(), token, db)
            except HTTPException as exc:
                assert exc.status_code == 401

    def run_reset():
        with Session(engine) as db:
            gate.wait(timeout=10)
            reset_seller_password(
                db, phone="+79990000116", password="new-password", reason="test"
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(run_refresh), pool.submit(run_reset)]
        for job in jobs:
            job.result(timeout=20)
    with Session(engine) as db:
        sessions = db.scalars(
            select(AuthSession).where(AuthSession.user_id == uid)
        ).all()
        assert sessions and all(s.revoked for s in sessions)
    engine.dispose()


def test_large_suggestions_use_norm_intervals_without_thousands_of_quotes():
    calls = []

    def price(row, n):
        calls.append(n)
        return Decimal(n)

    result = build_suggestions(
        [{"id": 1, "color": "pink", "available": 10000, "price": Decimal(1)}],
        color="pink",
        mood="",
        occasion="",
        quantity=10000,
        budget=Decimal(3000),
        price_for=price,
        segments=[(1, 5000), (5001, 10000)],
    )
    assert result[0]["quantity"] == 3000
    assert len(calls) < 50


def test_loyalty_excludes_fully_refunded_and_unpaid_completed_orders():
    from datetime import date

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.models import Customer, Order, Payment, User, Variety
    from backend.app.order_service import calculate
    from backend.app.schemas import CheckoutInput

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000117",
            name="buyer",
            role="BUYER",
            password_hash="x",
            phone_verified=True,
        )
        seller = User(
            phone="+79990000118",
            name="seller",
            role="SELLER",
            password_hash="x",
            phone_verified=True,
        )
        flower = Variety(name="P", color="pink", price=100, active=True)
        db.add_all([user, seller, flower])
        db.flush()
        customer = Customer(
            phone=user.phone, name=user.name, user_id=user.id, phone_verified=True
        )
        db.add(customer)
        db.flush()
        for n in range(6):
            order = Order(
                customer_id=customer.id,
                idempotency_key=f"order{n}",
                request_hash="x",
                status="COMPLETED",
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
            db.flush()
            db.add(
                Payment(
                    order_id=order.id,
                    amount=100,
                    method="CASH",
                    kind="PAYMENT",
                    actor_id=seller.id,
                    idempotency_key="payment",
                )
            )
            if n == 5:
                db.add(
                    Payment(
                        order_id=order.id,
                        amount=100,
                        method="CASH",
                        kind="REFUND",
                        actor_id=seller.id,
                        idempotency_key="refund",
                    )
                )
        unpaid = Order(
            customer_id=customer.id,
            idempotency_key="unpaid",
            request_hash="x",
            status="COMPLETED",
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
        db.add(unpaid)
        db.commit()
        request = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "STEMS",
                        "source": "CATALOG",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 1}
                        ],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": date.today(),
            }
        )
        assert calculate(db, request, user)["discount_percent"] == Decimal(3)
        # A fully returned product also does not qualify even if its cash refund
        # has not been recorded yet.
        from backend.app.models import OrderFlower, OrderItem, SalesReturn

        refund = db.scalar(select(Payment).where(Payment.kind == "REFUND"))
        returned_order = db.get(Order, refund.order_id)
        db.delete(refund)
        item = OrderItem(
            order_id=returned_order.id, kind="STEMS", source="MANUAL", active=True
        )
        db.add(item)
        db.flush()
        line = OrderFlower(
            item_id=item.id,
            variety_id=flower.id,
            stage="BUD",
            quantity=1,
            unit_price=100,
        )
        db.add(line)
        db.flush()
        db.add(
            SalesReturn(
                order_id=returned_order.id,
                order_flower_id=line.id,
                quantity=1,
                amount=100,
                actor_id=seller.id,
                reason="return",
                idempotency_key="goods-return",
            )
        )
        db.commit()
        assert calculate(db, request, user)["discount_percent"] == Decimal(3)
