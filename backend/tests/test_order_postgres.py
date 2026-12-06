import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.models import Customer, CutBatch, User, Variety
from backend.app.order_service import create_order
from backend.app.schemas import CheckoutInput

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL required")


def test_concurrent_last_stock_never_oversells():
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset a database without the _test suffix")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        a = User(
            phone="+79990000001",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        b = User(
            phone="+79990000002",
            name="B",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        flower = Variety(name="test", color="pink", price=Decimal(100))
        db.add_all([a, b, flower])
        db.flush()
        db.add(
            CutBatch(
                variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
            )
        )
        db.commit()
        ids = (a.id, b.id, flower.id)
    data = CheckoutInput.model_validate(
        {
            "items": [
                {
                    "kind": "STEMS",
                    "source": "CATALOG",
                    "flowers": [{"variety_id": ids[2], "stage": "BUD", "quantity": 7}],
                }
            ],
            "fulfillment": "PICKUP",
            "desired_date": today.isoformat(),
        }
    )

    from threading import Barrier

    barrier = Barrier(2)

    def attempt(uid):
        with Session(engine) as db:
            try:
                barrier.wait(timeout=10)
                create_order(db, data, db.get(User, uid), "key")
                return "ok"
            except HTTPException as e:
                db.rollback()
                return e.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, ids[:2]), key=str) == [409, "ok"]
    with Session(engine) as db:
        batch = db.scalar(select(CutBatch))
        assert (batch.stock, batch.reserved) == (10, 7)
    engine.dispose()


def test_reserve_assembly_idempotency_and_cancel():
    from backend.app.models import Payment
    from backend.app.order_service import transition

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine, expire_on_commit=False) as db:
        user = User(
            phone="+79990000003",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000004",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="flower", color="pink", price=Decimal(100))
        db.add_all([user, seller, flower])
        db.flush()
        batch = CutBatch(
            variety_id=flower.id, stage="BUD", cut_date=today, stock=48, reserved=15
        )
        db.add(batch)
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "CONSTRUCTOR",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 10}
                        ],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        order = create_order(db, data, user, "one")
        db.refresh(batch)
        assert (batch.stock, batch.reserved, batch.stock - batch.reserved) == (
            48,
            25,
            23,
        )
        assert create_order(db, data, user, "one").id == order.id
        other = data.model_copy(update={"comment": "changed"})
        with pytest.raises(HTTPException) as exc:
            create_order(db, other, user, "one")
        assert exc.value.status_code == 409
        db.rollback()
        with pytest.raises(HTTPException):
            transition(db, order, "CONFIRMED", seller)
        db.rollback()
        db.add(
            Payment(
                order_id=order.id,
                amount=Decimal(300),
                method="CASH",
                kind="PAYMENT",
                actor_id=seller.id,
                idempotency_key="pay",
            )
        )
        db.commit()
        transition(db, order, "CONFIRMED", seller)
        transition(db, order, "ASSEMBLING", seller)
        db.refresh(batch)
        assert (batch.stock, batch.reserved, batch.stock - batch.reserved) == (
            38,
            15,
            23,
        )
        with pytest.raises(HTTPException):
            transition(db, order, "ASSEMBLING", seller)
        db.rollback()
        db.refresh(batch)
        assert (batch.stock, batch.reserved) == (38, 15)
        transition(db, order, "CANCELLED", seller, reason="test")
        db.refresh(batch)
        assert (batch.stock, batch.reserved) == (38, 15)
    engine.dispose()


def test_private_order_and_photo_reject_other_user():
    from fastapi.testclient import TestClient

    from backend.app.auth import current_user
    from backend.app.db import get_db
    from backend.app.main import app
    from backend.app.models import Order, OrderPhoto

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(
            phone="+79990000021",
            name="Owner",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        intruder = User(
            phone="+79990000022",
            name="Other",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        db.add_all([owner, intruder])
        db.flush()
        customer = Customer(
            phone=owner.phone, name=owner.name, user_id=owner.id, phone_verified=False
        )
        db.add(customer)
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="1",
            request_hash="x",
            status="NEW",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=datetime.now(ZoneInfo("Asia/Irkutsk")).date(),
            flower_total=0,
            goods_total=0,
            total=0,
            prepayment_required=0,
        )
        db.add(order)
        db.flush()
        photo = OrderPhoto(
            order_id=order.id, path="/missing", content_type="image/jpeg"
        )
        db.add(photo)
        db.commit()
        order_id, photo_id, intruder_id = order.id, photo.id, intruder.id

    def override_db():
        with Session(engine) as db:
            yield db

    def override_user():
        with Session(engine) as db:
            return db.get(User, intruder_id)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    try:
        with TestClient(app) as client:
            assert client.get(f"/api/v1/orders/{order_id}").status_code == 404
            assert client.get(f"/api/v1/media/{photo_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
    engine.dispose()


def test_existing_customer_history_requires_phone_verification():
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        user = User(
            phone="+79990000030",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        db.add_all(
            [user, Customer(phone=user.phone, name="prior", phone_verified=False)]
        )
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "STEMS",
                        "source": "CATALOG",
                        "flowers": [{"variety_id": 1, "stage": "BUD", "quantity": 1}],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        with pytest.raises(HTTPException) as exc:
            create_order(db, data, user, "key")
        assert exc.value.status_code == 403
    engine.dispose()


def test_insufficient_material_rolls_back_flowers_and_order():
    from backend.app.models import Material, MaterialNorm, Order

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        user = User(
            phone="+79990000041",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        flower = Variety(name="rose", color="pink", price=100)
        ribbon = Material(
            name="white",
            kind="RIBBON",
            unit="m",
            sale_price=0,
            stock=0,
            reserved=0,
            unit_cost=0,
        )
        db.add_all(
            [
                user,
                flower,
                ribbon,
                MaterialNorm(
                    kind="RIBBON",
                    min_stems=1,
                    max_stems=19,
                    quantity=1,
                    increment_per_ten=0,
                ),
            ]
        )
        db.flush()
        batch = CutBatch(
            variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
        )
        db.add(batch)
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "CONSTRUCTOR",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 5}
                        ],
                        "ribbon_id": ribbon.id,
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        with pytest.raises(HTTPException):
            create_order(db, data, user, "key")
        db.rollback()
        db.refresh(batch)
        assert (batch.stock, batch.reserved) == (10, 0)
        assert db.scalars(select(Order)).all() == []
    engine.dispose()


def test_forecast_harvest_moves_reserved_quantity_to_batch():
    from datetime import timedelta

    from backend.app.admin import add_batch
    from backend.app.extensions.analytics_operations import preorder_recommendation_rows
    from backend.app.models import HarvestForecast
    from backend.app.schemas import BatchInput

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    due = today + timedelta(days=1)
    with Session(engine, expire_on_commit=False) as db:
        user = User(
            phone="+79990000051",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000052",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="Peony", color="pink", price=100)
        db.add_all([user, seller, flower])
        db.flush()
        forecast = HarvestForecast(
            variety_id=flower.id,
            stage="BUD",
            start_date=due,
            end_date=due,
            quantity=30,
            reserved=0,
        )
        db.add(forecast)
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "STEMS",
                        "source": "CATALOG",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 20}
                        ],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": due,
            }
        )
        order = create_order(db, data, user, "forecast")
        assert order.resource_status == "FORECAST_RESERVED"
        add_batch(
            BatchInput(variety_id=flower.id, stage="BUD", quantity=20, cut_date=due),
            db,
            seller,
        )
        db.refresh(order)
        db.refresh(forecast)
        batch = db.scalar(select(CutBatch))
        assert (forecast.quantity, forecast.reserved) == (10, 0)
        assert (batch.stock, batch.reserved) == (20, 20)
        assert order.resource_status == "ALLOCATED"
        assert order.preordered is True
        report = preorder_recommendation_rows(db, {"start": today, "end": today})
        assert [row["order_id"] for row in report] == [order.id]
        assert report[0]["type"] == "Предзаказ"
    engine.dispose()


def test_final_harvest_shortage_is_visible():
    from datetime import timedelta

    from backend.app.admin import add_batch, close_forecast
    from backend.app.models import HarvestForecast
    from backend.app.schemas import BatchInput

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    due = datetime.now(ZoneInfo("Asia/Irkutsk")).date() + timedelta(days=1)
    with Session(engine, expire_on_commit=False) as db:
        user = User(
            phone="+79990000061",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000062",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="Peony", color="pink", price=100)
        db.add_all([user, seller, flower])
        db.flush()
        forecast = HarvestForecast(
            variety_id=flower.id,
            stage="BUD",
            start_date=due,
            end_date=due,
            quantity=30,
            reserved=0,
        )
        db.add(forecast)
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "STEMS",
                        "source": "CATALOG",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 20}
                        ],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": due,
            }
        )
        order = create_order(db, data, user, "shortage")
        add_batch(
            BatchInput(variety_id=flower.id, stage="BUD", quantity=10, cut_date=due),
            db,
            seller,
        )
        db.refresh(order)
        assert order.resource_status == "PARTIALLY_ALLOCATED"
        close_forecast(forecast.id, db, seller)
        db.refresh(order)
        db.refresh(forecast)
        assert order.resource_status == "SHORTAGE"
        assert (forecast.quantity, forecast.reserved) == (0, 0)
    engine.dispose()


def test_expired_unpaid_reservation_released():
    from datetime import UTC, timedelta

    from backend.app.expiry import expire_unpaid

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine, expire_on_commit=False) as db:
        user = User(
            phone="+79990000071",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000072",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="Peony", color="pink", price=100)
        db.add_all([user, seller, flower])
        db.flush()
        batch = CutBatch(
            variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
        )
        db.add(batch)
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "CATALOG",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 5}
                        ],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        order = create_order(db, data, user, "expire")
        order.created_at = datetime.now(UTC) - timedelta(hours=25)
        db.commit()
        assert expire_unpaid(db, seller) == 1
        db.refresh(order)
        db.refresh(batch)
        assert order.status == "CANCELLED"
        assert (batch.stock, batch.reserved) == (10, 0)
    engine.dispose()


def test_login_attempts_are_limited():
    from fastapi.testclient import TestClient

    from backend.app.db import get_db
    from backend.app.main import app

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    def override_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            for _ in range(5):
                assert (
                    client.post(
                        "/api/v1/auth/login",
                        json={"phone": "+79990000081", "password": "incorrect"},
                    ).status_code
                    == 401
                )
            assert (
                client.post(
                    "/api/v1/auth/login",
                    json={"phone": "+79990000081", "password": "incorrect"},
                ).status_code
                == 429
            )
    finally:
        app.dependency_overrides.clear()
    engine.dispose()


def test_concurrent_orders_cannot_oversell_last_material(monkeypatch):
    from threading import Barrier

    from backend.app.models import Material, MaterialNorm

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        users = [
            User(
                phone=f"+7999000009{i}",
                name=str(i),
                password_hash="x",
                role="BUYER",
                phone_verified=False,
            )
            for i in (1, 2)
        ]
        flower = Variety(name="Peony", color="pink", price=100)
        ribbon = Material(
            name="white",
            kind="RIBBON",
            unit="m",
            sale_price=0,
            stock=1,
            reserved=0,
            unit_cost=0,
        )
        db.add_all(
            [
                *users,
                flower,
                ribbon,
                MaterialNorm(
                    kind="RIBBON",
                    min_stems=1,
                    max_stems=19,
                    quantity=1,
                    increment_per_ten=0,
                ),
            ]
        )
        db.flush()
        db.add(
            CutBatch(
                variety_id=flower.id, stage="BUD", cut_date=today, stock=20, reserved=0
            )
        )
        db.commit()
        ids = (users[0].id, users[1].id, flower.id, ribbon.id)
    data = CheckoutInput.model_validate(
        {
            "items": [
                {
                    "kind": "CUSTOM",
                    "source": "CONSTRUCTOR",
                    "flowers": [{"variety_id": ids[2], "stage": "BUD", "quantity": 1}],
                    "ribbon_id": ids[3],
                }
            ],
            "fulfillment": "PICKUP",
            "desired_date": today,
        }
    )
    barrier = Barrier(2)

    def attempt(uid):
        with Session(engine) as db:
            try:
                barrier.wait(timeout=10)
                create_order(db, data, db.get(User, uid), "key")
                return "ok"
            except HTTPException as e:
                db.rollback()
                return e.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(attempt, ids[:2]))
    assert sorted(result, key=str) == [409, "ok"]
    engine.dispose()


def test_stale_order_cannot_leave_cancelled_status():
    from backend.app.models import Order
    from backend.app.order_service import transition

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        seller = User(
            phone="+79990000101",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        customer = Customer(phone="+79990000102", name="C", phone_verified=False)
        db.add_all([seller, customer])
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="x",
            request_hash="x",
            status="ASSEMBLING",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=today,
            flower_total=0,
            goods_total=0,
            total=0,
            prepayment_required=0,
        )
        db.add(order)
        db.commit()
        oid, sid = order.id, seller.id
    with Session(engine) as stale, Session(engine) as other:
        old = stale.get(Order, oid)
        assert old.status == "ASSEMBLING"
        order = other.get(Order, oid)
        order.status = "CANCELLED"
        other.commit()
        with pytest.raises(HTTPException):
            transition(stale, old, "READY", stale.get(User, sid), has_photo=True)
    engine.dispose()


def test_catalog_separates_opening_stages():
    from backend.app.catalog import varieties

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        flower = Variety(name="P", color="pink", price=100)
        db.add(flower)
        db.flush()
        db.add_all(
            [
                CutBatch(
                    variety_id=flower.id,
                    stage="BUD",
                    cut_date=today,
                    stock=10,
                    reserved=3,
                ),
                CutBatch(
                    variety_id=flower.id,
                    stage="OPEN",
                    cut_date=today,
                    stock=8,
                    reserved=2,
                ),
            ]
        )
        db.commit()
        assert varieties(db)[0]["availability"] == {"BUD": 7, "OPEN": 6}
    engine.dispose()


def test_changed_price_rejects_confirmed_quote(monkeypatch):
    from backend.app.order_service import calculate
    from backend.app.quote_token import sign_quote

    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        user = User(
            phone="+79990000111",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        flower = Variety(name="P", color="pink", price=100)
        db.add_all([user, flower])
        db.flush()
        db.add(
            CutBatch(
                variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
            )
        )
        db.commit()
        data = CheckoutInput.model_validate(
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
                "desired_date": today,
            }
        )
        quote = calculate(db, data, user)
        quote.pop("resolved")
        token = sign_quote(
            data.model_dump(mode="json", exclude={"quote_token", "customer_id"}),
            quote,
            user.id,
        )
        flower.price = 200
        db.commit()
        with pytest.raises(HTTPException) as exc:
            create_order(db, data, user, "price", quote_token=token)
        assert exc.value.status_code == 409
    engine.dispose()


def test_simultaneous_overlapping_forecasts_are_rejected():
    from threading import Barrier

    from backend.app.admin import add_forecast
    from backend.app.schemas import ForecastInput

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine) as db:
        flower = Variety(name="P", color="pink", price=100)
        db.add(flower)
        db.commit()
        flower_id = flower.id
    data = ForecastInput(
        variety_id=flower_id, stage="BUD", start_date=today, end_date=today, quantity=30
    )
    barrier = Barrier(2)

    def attempt(_):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            try:
                add_forecast(data, db)
                return "ok"
            except HTTPException as e:
                db.rollback()
                return e.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, range(2)), key=str) == [409, "ok"]
    engine.dispose()


def test_assembly_locks_materials_before_flower_batches():
    from sqlalchemy import event

    from backend.app.models import Material, MaterialNorm, Payment
    from backend.app.order_service import transition

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine, expire_on_commit=False) as db:
        user = User(
            phone="+79990000121",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000122",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="P", color="pink", price=100)
        mat = Material(
            name="R",
            kind="RIBBON",
            unit="m",
            sale_price=0,
            unit_cost=0,
            stock=10,
            reserved=0,
        )
        db.add_all(
            [
                user,
                seller,
                flower,
                mat,
                MaterialNorm(
                    kind="RIBBON",
                    min_stems=1,
                    max_stems=19,
                    quantity=1,
                    increment_per_ten=0,
                ),
            ]
        )
        db.flush()
        db.add(
            CutBatch(
                variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
            )
        )
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "CONSTRUCTOR",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 1}
                        ],
                        "ribbon_id": mat.id,
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        order = create_order(db, data, user, "lockorder")
        db.add(
            Payment(
                order_id=order.id,
                amount=30,
                method="CASH",
                kind="PAYMENT",
                actor_id=seller.id,
                idempotency_key="pay",
            )
        )
        db.commit()
        transition(db, order, "CONFIRMED", seller)
        locks = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            low = statement.lower()
            if "for update" in low and (
                "from materials " in low or "from cut_batches " in low
            ):
                locks.append("materials" if "from materials " in low else "cut_batches")

        event.listen(engine, "before_cursor_execute", capture)
        transition(db, order, "ASSEMBLING", seller)
        event.remove(engine, "before_cursor_execute", capture)
        assert locks.index("materials") < locks.index("cut_batches")
    engine.dispose()


def test_concurrent_create_and_assembly_maintains_stock():
    from threading import Barrier

    from backend.app.models import Material, MaterialNorm, Payment
    from backend.app.order_service import transition

    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine, expire_on_commit=False) as db:
        buyer = User(
            phone="+79990000131",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        buyer2 = User(
            phone="+79990000132",
            name="B",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000133",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="P", color="pink", price=100)
        mat = Material(
            name="R",
            kind="RIBBON",
            unit="m",
            sale_price=0,
            unit_cost=0,
            stock=2,
            reserved=0,
        )
        db.add_all(
            [
                buyer,
                buyer2,
                seller,
                flower,
                mat,
                MaterialNorm(
                    kind="RIBBON",
                    min_stems=1,
                    max_stems=19,
                    quantity=1,
                    increment_per_ten=0,
                ),
            ]
        )
        db.flush()
        batch = CutBatch(
            variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
        )
        db.add(batch)
        db.commit()
        data = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "CONSTRUCTOR",
                        "flowers": [
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 1}
                        ],
                        "ribbon_id": mat.id,
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        order = create_order(db, data, buyer, "first")
        db.add(
            Payment(
                order_id=order.id,
                amount=30,
                method="CASH",
                kind="PAYMENT",
                actor_id=seller.id,
                idempotency_key="pay",
            )
        )
        db.commit()
        transition(db, order, "CONFIRMED", seller)
        ids = (order.id, buyer2.id, seller.id, batch.id, mat.id)
    barrier = Barrier(2)

    def assemble():
        with Session(engine) as db:
            order = db.get(
                __import__("backend.app.models", fromlist=["Order"]).Order, ids[0]
            )
            seller = db.get(User, ids[2])
            barrier.wait(timeout=10)
            transition(db, order, "ASSEMBLING", seller)

    def create():
        with Session(engine) as db:
            user = db.get(User, ids[1])
            barrier.wait(timeout=10)
            create_order(db, data, user, "second")

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(assemble), pool.submit(create)]
        for job in jobs:
            job.result(timeout=15)
    with Session(engine) as db:
        batch = db.get(CutBatch, ids[3])
        mat = db.get(Material, ids[4])
        assert (batch.stock, batch.reserved) == (9, 1)
        assert (mat.stock, mat.reserved) == (1, 1)
    engine.dispose()
