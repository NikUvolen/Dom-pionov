from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.extensions.analytics_report import build_analytics


def test_analytics_views_and_zero_filled_cumulative():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        filters = {
            "start": date(2026, 6, 1),
            "end": date(2026, 6, 3),
            "view": "SALES",
            "mode": "CUMULATIVE",
        }
        data = build_analytics(db, filters, date(2026, 6, 3))
        assert [
            Decimal(p["value"]) for p in data["charts"][0]["series"][0]["points"]
        ] == [0, 0, 0]
        for view in (
            "VARIETIES",
            "CUSTOMERS",
            "BOUQUETS",
            "MATERIALS",
            "HARVEST",
            "PAYMENTS",
            "CHANNELS",
            "PREORDERS_RECOMMENDATIONS",
        ):
            data = build_analytics(db, {**filters, "view": view}, date(2026, 6, 3))
            assert data["tables"][0]["columns"]


def test_comparison_respects_alignment_and_stops_at_today():
    from backend.app.extensions.analytics_report import _comparison
    from backend.app.extensions.models import HistoricalSeason

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                HistoricalSeason(
                    year=2025, start_date=date(2025, 6, 1), end_date=date(2025, 6, 4)
                ),
                HistoricalSeason(
                    year=2026, start_date=date(2026, 6, 5), end_date=date(2026, 6, 9)
                ),
            ]
        )
        db.commit()
        chart = _comparison(
            db,
            {
                "comparison": {
                    "years": [2025, 2026],
                    "metric": "SOLD_STEMS",
                    "alignment": "SEASON_DAY",
                }
            },
            date(2026, 6, 6),
        )
        assert [p["x"] for p in chart["series"][1]["points"]] == [1, 2]
        assert chart["series"][0]["points"][-1]["x"] == 4


def test_materials_include_physical_reserves():
    from backend.app.models import Material

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(
            Material(
                name="Лента",
                kind="RIBBON",
                unit="м",
                stock=10,
                reserved=3,
                sale_price=2,
                unit_cost=1,
            )
        )
        db.commit()
        report = build_analytics(
            db,
            {"start": date(2026, 6, 1), "end": date(2026, 6, 3), "view": "MATERIALS"},
            date(2026, 6, 3),
        )
        row = report["tables"][0]["rows"][0]
        assert Decimal(row["reserved"]) == 3
        assert Decimal(row["available"]) == 7


def test_harvest_distinguishes_cut_and_losses():
    from datetime import UTC, datetime

    from backend.app.models import CutBatch, Movement, Plot, User, Variety

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        v = Variety(name="Сорт", color="Белый", price=1)
        plot = Plot(code="P")
        actor = User(phone="1", name="Продавец", role="SELLER", password_hash="x")
        db.add_all([v, plot, actor])
        db.flush()
        batch = CutBatch(
            variety_id=v.id,
            plot_id=plot.id,
            stage="BUD",
            cut_date=date(2026, 6, 1),
            stock=8,
            reserved=0,
        )
        db.add(batch)
        db.flush()
        moment = datetime(2026, 6, 1, 4, tzinfo=UTC)
        db.add_all(
            [
                Movement(
                    batch_id=batch.id,
                    actor_id=actor.id,
                    kind="HARVEST",
                    quantity=10,
                    created_at=moment,
                ),
                Movement(
                    batch_id=batch.id,
                    actor_id=actor.id,
                    kind="LOSS",
                    quantity=-2,
                    created_at=moment,
                ),
            ]
        )
        db.commit()
        result = build_analytics(
            db,
            {"start": date(2026, 6, 1), "end": date(2026, 6, 2), "view": "HARVEST"},
            date(2026, 6, 2),
        )
        row = result["tables"][0]["rows"][0]
        assert row["cut"] == "10.0000"
        assert row["losses"] == "2.0000"


def test_sales_returns_are_recorded_on_return_day():
    from datetime import UTC, datetime

    from backend.app.models import (
        Customer,
        Order,
        OrderFlower,
        OrderItem,
        Payment,
        SalesReturn,
        Variety,
    )

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        customer = Customer(phone="123", name="Покупатель")
        variety = Variety(name="Сорт", color="Белый", price=100)
        db.add_all([customer, variety])
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="1",
            request_hash="1",
            status="COMPLETED",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            flower_total=100,
            goods_total=110,
            total=110,
            discount_amount=0,
            discount_percent=0,
            prepayment_required=0,
            completed_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
            created_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
        )
        db.add(order)
        db.flush()
        item = OrderItem(
            order_id=order.id, kind="STEMS", source="CATALOG", decoration_total=10
        )
        db.add(item)
        db.flush()
        flower = OrderFlower(
            item_id=item.id,
            variety_id=variety.id,
            stage="BUD",
            quantity=1,
            unit_price=100,
        )
        db.add(flower)
        db.flush()
        db.add(
            SalesReturn(
                actor_id=1,
                order_id=order.id,
                order_flower_id=flower.id,
                quantity=1,
                amount=100,
                reason="возврат",
                idempotency_key="r",
                created_at=datetime(2026, 6, 3, 4, tzinfo=UTC),
            )
        )
        pending = Order(
            customer_id=customer.id,
            idempotency_key="pending",
            request_hash="2",
            status="AWAITING_PREPAYMENT",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 8),
            created_at=datetime(2026, 6, 2, 4, tzinfo=UTC),
            flower_total=250,
            goods_total=250,
            total=250,
        )
        db.add(pending)
        db.flush()
        db.add(
            Payment(
                order_id=pending.id,
                amount=50,
                method="CASH",
                actor_id=1,
                idempotency_key="deposit",
                received_at=datetime(2026, 6, 2, 4, tzinfo=UTC),
            )
        )
        db.commit()
        data = build_analytics(
            db,
            {
                "start": date(2026, 6, 1),
                "end": date(2026, 6, 3),
                "view": "SALES",
                "mode": "PER_PERIOD",
                "basis": "completed",
            },
            date(2026, 6, 3),
        )
        points = data["charts"][0]["series"][0]["points"]
        assert [Decimal(p["value"]) for p in points] == [110, 0, -100]
        assert (
            Decimal(next(m["value"] for m in data["metrics"] if m["key"] == "revenue"))
            == 10
        )

        filters = {"start": date(2026, 6, 1), "end": date(2026, 6, 3), "view": "SALES"}
        created = build_analytics(db, {**filters, "basis": "created"}, filters["end"])
        assert (
            Decimal(
                next(m["value"] for m in created["metrics"] if m["key"] == "order_sum")
            )
            == 360
        )
        payments = build_analytics(
            db, {**filters, "view": "PAYMENTS", "basis": "paid"}, filters["end"]
        )
        assert (
            Decimal(
                next(m["value"] for m in payments["metrics"] if m["key"] == "received")
            )
            == 50
        )
        return_only = build_analytics(
            db,
            {**filters, "view": "CUSTOMERS", "start": date(2026, 6, 3)},
            filters["end"],
        )
        assert Decimal(return_only["tables"][0]["rows"][0]["revenue"]) == -100
        assert return_only["tables"][0]["rows"][0]["orders"] == 0
