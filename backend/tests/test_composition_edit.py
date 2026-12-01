import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.models import Customer, CutBatch, OrderItem, User, Variety
from backend.app.order_service import calculate, create_order, replace_composition
from backend.app.quote_token import sign_quote
from backend.app.schemas import CheckoutInput

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL required")


def test_edit_keeps_id_and_rolls_back_insufficient_stock(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine, expire_on_commit=False) as db:
        buyer = User(
            phone="+79990000151",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000152",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="P", color="pink", price=100)
        db.add_all([buyer, seller, flower])
        db.flush()
        batch = CutBatch(
            variety_id=flower.id, stage="BUD", cut_date=today, stock=10, reserved=0
        )
        db.add(batch)
        db.commit()

        def payload(quantity):
            return CheckoutInput.model_validate(
                {
                    "items": [
                        {
                            "kind": "STEMS",
                            "source": "CATALOG",
                            "flowers": [
                                {
                                    "variety_id": flower.id,
                                    "stage": "BUD",
                                    "quantity": quantity,
                                }
                            ],
                        }
                    ],
                    "fulfillment": "PICKUP",
                    "desired_date": today,
                }
            )

        order = create_order(db, payload(5), buyer, "first")
        customer = db.get(Customer, order.customer_id)

        def signed(quantity):
            data = payload(quantity).model_copy(
                update={"edit_order_id": order.id, "customer_id": customer.id}
            )
            quote = calculate(db, data, seller, customer)
            quote.pop("resolved")
            token = sign_quote(
                data.model_dump(mode="json", exclude={"quote_token", "customer_id"}),
                quote,
                -customer.id,
            )
            return data.model_copy(update={"quote_token": token})

        failing = signed(11)
        with pytest.raises(HTTPException):
            replace_composition(db, order.id, failing, seller, "fail")
        db.rollback()
        db.refresh(order)
        db.refresh(batch)
        assert (batch.stock, batch.reserved) == (10, 5)
        assert (
            len(
                db.scalars(
                    select(OrderItem).where(
                        OrderItem.order_id == order.id, OrderItem.active.is_(True)
                    )
                ).all()
            )
            == 1
        )
        updated = replace_composition(db, order.id, signed(7), seller, "success")
        db.refresh(batch)
        assert updated.id == order.id
        assert (batch.stock, batch.reserved) == (10, 7)
        assert (
            replace_composition(db, order.id, signed(7), seller, "success").id
            == order.id
        )
        updated.status = "ASSEMBLING"
        db.commit()
        with pytest.raises(HTTPException):
            replace_composition(db, order.id, signed(4), seller, "after")
    engine.dispose()


def test_return_of_inactive_flower_is_forbidden(monkeypatch):
    from backend.app.models import OrderFlower
    from backend.app.orders import sales_return
    from backend.app.schemas import SalesReturnInput

    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    with Session(engine, expire_on_commit=False) as db:
        buyer = User(
            phone="+79990000161",
            name="A",
            password_hash="x",
            role="BUYER",
            phone_verified=False,
        )
        seller = User(
            phone="+79990000162",
            name="S",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        flower = Variety(name="P", color="pink", price=100)
        db.add_all([buyer, seller, flower])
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
                            {"variety_id": flower.id, "stage": "BUD", "quantity": 2}
                        ],
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": today,
            }
        )
        order = create_order(db, data, buyer, "first")
        old_item = db.scalar(select(OrderItem).where(OrderItem.order_id == order.id))
        old_flower = db.scalar(
            select(OrderFlower).where(OrderFlower.item_id == old_item.id)
        )
        customer = db.get(Customer, order.customer_id)
        edit = data.model_copy(
            update={"edit_order_id": order.id, "customer_id": customer.id}
        )
        quote = calculate(db, edit, seller, customer)
        quote.pop("resolved")
        token = sign_quote(
            edit.model_dump(mode="json", exclude={"quote_token", "customer_id"}),
            quote,
            -customer.id,
        )
        replace_composition(
            db, order.id, edit.model_copy(update={"quote_token": token}), seller, "edit"
        )
        order.status = "COMPLETED"
        db.commit()
        with pytest.raises(HTTPException) as exc:
            sales_return(
                order.id,
                SalesReturnInput(
                    order_flower_id=old_flower.id, quantity=1, reason="return"
                ),
                "return",
                db,
                seller,
            )
        assert exc.value.status_code == 404
    engine.dispose()
