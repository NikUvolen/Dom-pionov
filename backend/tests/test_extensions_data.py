from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.extensions.imports import import_rows
from backend.app.extensions.models import LegacySale, Outbox
from backend.app.extensions.outbox import claim, enqueue


def setup_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[LegacySale.__table__, Outbox.__table__])
    return Session(engine)


def test_import_duplicate_does_not_create_another_sale():
    with setup_db() as db:
        rows = [{"source_id": "row1", "variety": "Sarah", "quantity": 5}]
        assert import_rows(db, "notebook", rows) == 1
        db.commit()
        assert import_rows(db, "notebook", rows) == 0
        assert len(db.scalars(select(LegacySale)).all()) == 1


def test_outbox_claim_has_lease_and_no_second_claim():
    with setup_db() as db:
        enqueue(db, recipient="123", text="Ваш заказ создан", event_key="order:1")
        db.commit()
        now = datetime.now(UTC)
        event = claim(db, now=now, lease=timedelta(minutes=2))
        assert event is not None and event.status == "SENDING"
        db.commit()
        assert claim(db, now=now, lease=timedelta(minutes=2)) is None


def test_telegram_failure_is_not_recorded_as_sent():
    import httpx

    from backend.app.extensions.worker import deliver

    with setup_db() as db:
        event = enqueue(db, recipient="123", text="Заказ", event_key="event:1")
        db.commit()
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                403, json={"ok": False, "description": "Forbidden"}
            )
        )
        with httpx.Client(transport=transport) as client:
            deliver(db, event.id, token="test-token", client=client)
        db.refresh(event)
        assert event.status == "FAILED"
        assert event.telegram_message_id is None


def test_telegram_success_records_message_id():
    import httpx

    from backend.app.extensions.worker import deliver

    with setup_db() as db:
        event = enqueue(db, recipient="123", text="Заказ", event_key="event:2")
        db.commit()
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200, json={"ok": True, "result": {"message_id": 45}}
            )
        )
        with httpx.Client(transport=transport) as client:
            deliver(db, event.id, token="test-token", client=client)
        db.refresh(event)
        assert event.status == "SENT"
        assert event.telegram_message_id == 45


def test_missing_token_moves_notification_to_retry():
    import httpx

    from backend.app.extensions.worker import deliver

    with setup_db() as db:
        event = enqueue(db, recipient="123", text="Заказ", event_key="event:3")
        db.commit()
        with httpx.Client(
            transport=httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(AssertionError("request sent"))
            )
        ) as client:
            deliver(db, event.id, token="", client=client)
        db.refresh(event)
        assert event.status == "RETRY"
        assert event.telegram_message_id is None


def test_import_rejects_changed_record_with_same_source_id():
    import pytest

    with setup_db() as db:
        import_rows(
            db, "notebook", [{"source_id": "r1", "variety": "Sarah", "quantity": 5}]
        )
        db.commit()
        with pytest.raises(ValueError, match="отличается"):
            import_rows(
                db, "notebook", [{"source_id": "r1", "variety": "Sarah", "quantity": 8}]
            )


def test_telegram_link_rejects_forwarded_contact():
    import pytest

    from backend.app.extensions.telegram import validate_contact

    with pytest.raises(ValueError):
        validate_contact(
            100, {"user_id": 200, "phone_number": "+79990000000"}, "+79990000000"
        )


def test_telegram_link_accepts_only_matching_contact():
    from backend.app.extensions.telegram import validate_contact

    assert (
        validate_contact(
            100, {"user_id": 100, "phone_number": "+79991234567"}, "+79991234567"
        )
        is None
    )


def test_webhook_requires_secret_and_deduplicates_update(monkeypatch):
    import pytest
    from fastapi import HTTPException

    from backend.app.extensions.telegram import webhook

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "super-secret")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        update = {
            "update_id": 44,
            "message": {
                "from": {"id": 111},
                "chat": {"id": 111, "type": "private"},
                "text": "/start",
            },
        }
        with pytest.raises(HTTPException) as failure:
            webhook(update, x_telegram_bot_api_secret_token="wrong", db=db)
        assert failure.value.status_code == 403
        assert webhook(
            update, x_telegram_bot_api_secret_token="super-secret", db=db
        ) == {"ok": True}
        assert webhook(
            update, x_telegram_bot_api_secret_token="super-secret", db=db
        ) == {"ok": True}
        assert len(db.scalars(select(Outbox)).all()) == 1


def test_telegram_order_parser_uses_server_validated_checkout():
    from backend.app.extensions.telegram import parse_order

    data = parse_order("/buy 3 5 BUD 2026-12-10 8 9")
    assert data.items[0].flowers[0].variety_id == 3
    assert data.items[0].flowers[0].quantity == 5
    assert data.items[0].packaging_id == 8
    assert data.items[0].ribbon_id == 9
    assert data.fulfillment == "PICKUP"


def test_telegram_checkout_uses_shared_order_service(monkeypatch):
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from backend.app.extensions.models import TelegramLink
    from backend.app.extensions.telegram import webhook
    from backend.app.models import Customer, CutBatch, Order, User, Variety

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "secret")
    monkeypatch.setenv(
        "SECRET_KEY", "test-telegram-quote-secret-longer-than-32-characters"
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79991234567",
            name="Покупатель",
            password_hash="hash",
            role="BUYER",
            phone_verified=True,
        )
        variety = Variety(
            name="Пион",
            color="розовый",
            price=Decimal(100),
            description="",
            active=True,
        )
        db.add_all([user, variety])
        db.flush()
        db.add_all(
            [
                Customer(
                    phone=user.phone,
                    name=user.name,
                    user_id=user.id,
                    phone_verified=True,
                ),
                TelegramLink(user_id=user.id, telegram_id="111", chat_id="111"),
                CutBatch(
                    variety_id=variety.id,
                    stage="BUD",
                    cut_date=datetime.now(ZoneInfo("Asia/Irkutsk")).date(),
                    stock=10,
                    reserved=0,
                ),
            ]
        )
        db.commit()
        day = datetime.now(ZoneInfo("Asia/Irkutsk")).date().isoformat()

        def update(n, text):
            return {
                "update_id": n,
                "message": {
                    "from": {"id": 111},
                    "chat": {"id": 111, "type": "private"},
                    "text": text,
                },
            }

        webhook(
            update(1, f"/buy {variety.id} 5 BUD {day}"),
            x_telegram_bot_api_secret_token="secret",
            db=db,
        )
        webhook(update(2, "/confirm"), x_telegram_bot_api_secret_token="secret", db=db)
        webhook(update(2, "/confirm"), x_telegram_bot_api_secret_token="secret", db=db)
        orders = db.scalars(select(Order)).all()
        assert len(orders) == 1 and orders[0].channel == "TELEGRAM"
        assert db.scalar(select(CutBatch)).reserved == 5


def test_contact_request_delivery_has_native_telegram_keyboard():
    import json

    import httpx

    from backend.app.extensions.worker import deliver

    with setup_db() as db:
        event = enqueue(
            db,
            recipient="123",
            text="Подтвердите телефон",
            event_key="contact",
            request_contact=True,
        )
        db.commit()
        sent = []

        def handler(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            deliver(db, event.id, token="test", client=client)
        assert sent[0]["reply_markup"]["keyboard"][0][0]["request_contact"] is True


def test_telegram_orders_are_limited_to_linked_customer(monkeypatch):
    from datetime import date
    from decimal import Decimal

    from backend.app.extensions.models import TelegramLink
    from backend.app.extensions.telegram import webhook
    from backend.app.models import Customer, Order, User

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "secret")
    monkeypatch.setenv(
        "SECRET_KEY", "test-telegram-quote-secret-longer-than-32-characters"
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        first = User(
            phone="+79991111111",
            name="First",
            password_hash="x",
            role="BUYER",
            phone_verified=True,
        )
        second = User(
            phone="+79992222222",
            name="Second",
            password_hash="x",
            role="BUYER",
            phone_verified=True,
        )
        db.add_all([first, second])
        db.flush()
        c1 = Customer(
            phone=first.phone, name=first.name, user_id=first.id, phone_verified=True
        )
        c2 = Customer(
            phone=second.phone, name=second.name, user_id=second.id, phone_verified=True
        )
        db.add_all(
            [c1, c2, TelegramLink(user_id=first.id, telegram_id="111", chat_id="111")]
        )
        db.flush()

        def order(c, key):
            return Order(
                customer_id=c.id,
                idempotency_key=key,
                request_hash="x",
                status="NEW",
                resource_status="ALLOCATED",
                channel="WEB",
                fulfillment="PICKUP",
                desired_date=date(2026, 6, 1),
                flower_total=Decimal(100),
                goods_total=Decimal(100),
                total=Decimal(100),
                discount_amount=Decimal(0),
                discount_percent=Decimal(0),
                prepayment_required=Decimal(0),
            )

        a, b = order(c1, "a"), order(c2, "b")
        db.add_all([a, b])
        db.commit()
        webhook(
            {
                "update_id": 77,
                "message": {
                    "from": {"id": 111},
                    "chat": {"id": 111, "type": "private"},
                    "text": "/orders",
                },
            },
            x_telegram_bot_api_secret_token="secret",
            db=db,
        )
        outbox = db.scalar(
            select(Outbox).where(Outbox.event_key == "telegram-update:77")
        )
        assert f"№{a.id}" in outbox.text
        assert f"№{b.id}" not in outbox.text


def test_telegram_taxi_delivery_requires_verified_recipient_fields():
    import pytest

    from backend.app.extensions.telegram import delivery_payload

    payload = {
        "items": [
            {
                "kind": "STEMS",
                "source": "CATALOG",
                "flowers": [{"variety_id": 1, "quantity": 5, "stage": "BUD"}],
            }
        ],
        "fulfillment": "PICKUP",
        "desired_date": "2026-12-01",
    }
    taxi = delivery_payload(
        payload, '/taxi "Мария" +79990000001 "Иркутск, адрес для примера"'
    )
    assert taxi.fulfillment == "TAXI"
    assert taxi.recipient_name == "Мария"
    assert taxi.recipient_phone == "+79990000001"
    assert taxi.address == "Иркутск, адрес для примера"
    with pytest.raises(ValueError):
        delivery_payload(payload, '/taxi "Мария" bad "Иркутск"')


def test_telegram_ready_template_uses_persisted_composition():
    from datetime import date

    from backend.app.extensions.telegram import ready_payload
    from backend.app.models import BouquetTemplate, BouquetTemplateFlower, Variety

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        v = Variety(name="Демо", color="pink", price=100)
        template = BouquetTemplate(name="Демо букет")
        db.add_all([v, template])
        db.flush()
        db.add(
            BouquetTemplateFlower(
                template_id=template.id, variety_id=v.id, stage="OPEN", quantity=7
            )
        )
        db.commit()
        result = ready_payload(db, f"/ready {template.id} 2026-12-01")
        assert result.items[0].kind == "READY"
        assert result.items[0].flowers[0].quantity == 7
        assert result.desired_date == date(2026, 12, 1)


def test_telegram_checkout_rechecks_accepted_price_inside_service(monkeypatch):
    from decimal import Decimal
    from zoneinfo import ZoneInfo

    from backend.app.extensions.models import TelegramLink
    from backend.app.extensions.telegram import webhook
    from backend.app.models import Customer, CutBatch, Order, User, Variety

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "secret")
    monkeypatch.setenv(
        "SECRET_KEY", "test-telegram-quote-secret-longer-than-32-characters"
    )
    monkeypatch.setenv(
        "SECRET_KEY", "test-telegram-quote-secret-longer-than-32-characters"
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79991234567",
            name="Покупатель",
            password_hash="hash",
            role="BUYER",
            phone_verified=True,
        )
        variety = Variety(
            name="Пион",
            color="розовый",
            price=Decimal(100),
            description="",
            active=True,
        )
        db.add_all([user, variety])
        db.flush()
        db.add_all(
            [
                Customer(
                    phone=user.phone,
                    name=user.name,
                    user_id=user.id,
                    phone_verified=True,
                ),
                TelegramLink(user_id=user.id, telegram_id="111", chat_id="111"),
                CutBatch(
                    variety_id=variety.id,
                    stage="BUD",
                    cut_date=datetime.now(ZoneInfo("Asia/Irkutsk")).date(),
                    stock=10,
                    reserved=0,
                ),
            ]
        )
        db.commit()
        day = datetime.now(ZoneInfo("Asia/Irkutsk")).date().isoformat()

        def update(n, text):
            return {
                "update_id": n,
                "message": {
                    "from": {"id": 111},
                    "chat": {"id": 111, "type": "private"},
                    "text": text,
                },
            }

        webhook(
            update(1, f"/buy {variety.id} 5 BUD {day}"),
            x_telegram_bot_api_secret_token="secret",
            db=db,
        )
        from backend.app import order_service

        real_create = order_service.create_order

        def race_create(db, data, user, key, **kwargs):
            db.get(Variety, variety.id).price = Decimal(110)
            db.flush()
            return real_create(db, data, user, key, **kwargs)

        monkeypatch.setattr(order_service, "create_order", race_create)
        webhook(update(2, "/confirm"), x_telegram_bot_api_secret_token="secret", db=db)
        webhook(update(2, "/confirm"), x_telegram_bot_api_secret_token="secret", db=db)
        orders = db.scalars(select(Order)).all()
        assert orders == [], "An unaccepted new price must not create a Telegram order"
        assert db.scalar(select(CutBatch)).reserved == 0


def test_polling_offset_resumes_after_persisted_update():
    from backend.app.extensions.models import TelegramUpdate
    from backend.app.extensions.polling import next_offset

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        assert next_offset(db) == 0
        db.add(TelegramUpdate(id=42))
        db.commit()
        assert next_offset(db) == 43
