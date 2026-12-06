from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from uuid import UUID

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.extensions.models import (
    HistoricalSeason,
    HistoricalSeasonCoverage,
    LegacySale,
)
from backend.app.extensions.report_runs import PlanActualInput, owned_run, save_report
from backend.app.extensions.season_facts import load_season_facts
from backend.app.extensions.snapshot_exports import snapshot_xlsx
from backend.app.models import (
    Customer,
    Order,
    OrderFlower,
    OrderItem,
    SalesReturn,
    SeasonPlan,
    SeasonPlanVersion,
    User,
    Variety,
)


def test_season_run_nets_dated_returns_and_keeps_confirmed_archive_comparable():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seller = User(name="Продавец", phone="1", password_hash="x", role="SELLER")
        other = User(name="Другой", phone="2", password_hash="x", role="SELLER")
        variety = Variety(name="Пион", color="Белый", price=100)
        extra = Variety(name="Новый сорт", color="Белый", price=100)
        customer = Customer(name="Клиент", phone="3")
        plan = SeasonPlan(year=2026, bush_count=10, per_bush=90)
        db.add_all([seller, other, variety, extra, customer, plan])
        db.flush()
        db.add(
            SeasonPlanVersion(
                plan_id=plan.id,
                version=1,
                year=2026,
                bush_count=10,
                per_bush=90,
                planned_revenue=80,
                start_date=date(2026, 6, 1),
                end_date=date(2026, 6, 4),
                variety_snapshot=[
                    {
                        "variety_id": variety.id,
                        "variety_name": "Пион",
                        "planned_revenue": "80.00",
                        "planned_sold_stems": 0,
                    }
                ],
                approved_at=datetime(2026, 5, 1, tzinfo=UTC),
            )
        )
        order = Order(
            customer_id=customer.id,
            idempotency_key="order",
            request_hash="hash",
            status="COMPLETED",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            completed_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
            flower_total=200,
            discount_amount=20,
            goods_total=220,
            total=220,
        )
        db.add(order)
        db.flush()
        item = OrderItem(
            order_id=order.id, kind="CUSTOM", source="CONSTRUCTOR", decoration_total=40
        )
        db.add(item)
        db.flush()
        flowers = [
            OrderFlower(
                item_id=item.id,
                variety_id=v.id,
                stage="OPEN",
                quantity=1,
                unit_price=100,
            )
            for v in (variety, extra)
        ]
        db.add_all(flowers)
        db.flush()
        db.add(
            SalesReturn(
                order_id=order.id,
                order_flower_id=flowers[0].id,
                quantity=1,
                amount=90,
                actor_id=seller.id,
                reason="Возврат",
                idempotency_key="return",
                created_at=datetime(2026, 6, 2, 4, tzinfo=UTC),
            )
        )
        for year in (2023, 2024):
            db.add(
                HistoricalSeason(
                    year=year, start_date=date(year, 6, 1), end_date=date(year, 6, 4)
                )
            )
        db.flush()
        for year in (2023, 2024):
            db.add(
                HistoricalSeasonCoverage(
                    season_year=year, metric="FLOWER_REVENUE", confirmed_by=seller.id
                )
            )
            for day, amount in ((1, 40), (4, 60)):
                db.add(
                    LegacySale(
                        source="Тетрадь",
                        source_id=f"{year}-{day}",
                        variety="Пион",
                        variety_id=variety.id,
                        quantity=1,
                        amount=amount,
                        sold_on=date(year, 6, day),
                        revenue_basis="FLOWERS_ONLY",
                    )
                )
            db.add(
                LegacySale(
                    source="Тетрадь",
                    source_id=f"{year}-общая",
                    variety="Пион",
                    quantity=1,
                    amount=1000,
                    sold_on=date(year, 6, 2),
                    revenue_basis="TOTAL",
                )
            )
        db.add(
            LegacySale(
                source="Тетрадь",
                source_id="дубль",
                variety="Пион",
                variety_id=variety.id,
                quantity=50,
                amount=5000,
                sold_on=date(2026, 6, 1),
                linked_order_id=order.id,
                revenue_basis="FLOWERS_ONLY",
            )
        )
        db.commit()

        refund_facts = load_season_facts(
            db, start=date(2026, 6, 2), end=date(2026, 6, 2), metric="FLOWER_REVENUE"
        )
        assert [f.value for f in refund_facts] == [Decimal(-90)]
        data = PlanActualInput(
            type="PLAN_ACTUAL",
            plan_id=plan.id,
            version=1,
            as_of=date(2026, 6, 2),
            metric="FLOWER_REVENUE",
        )
        payload = save_report(
            db, owner_id=seller.id, data=data, now=datetime(2026, 6, 2, 5, tzinfo=UTC)
        )
        metrics = {m["key"]: m["value"] for m in payload["metrics"]}
        assert metrics == {
            "plan": "80.00",
            "actual": "90.00",
            "deviation": "10.00",
            "execution_percent": "112.50",
            "forecast": "225.00",
            "forecast_deviation": "145.00",
        }
        assert payload["forecast_details"]["cohort_years"] == [2023, 2024]
        assert payload["charts"][0]["series"][-1]["points"][0]["value"] == "90.00"
        assert payload["charts"][0]["series"][-1]["points"][-1]["value"] == "225.00"
        assert payload["tables"][0]["rows"][0]["name"] == "Новый сорт"
        assert payload["tables"][0]["rows"][0]["plan"] is None
        assert payload["tables"][0]["totals"]["actual"] == "90.00"
        assert (
            load_workbook(BytesIO(snapshot_xlsx(payload)))["1. Показатели"]["B3"].value
            == 90
        )

        stems = save_report(
            db,
            owner_id=seller.id,
            data=data.model_copy(update={"metric": "SOLD_STEMS"}),
            now=datetime(2026, 6, 2, 5, tzinfo=UTC),
        )
        stem_metrics = {m["key"]: m["value"] for m in stems["metrics"]}
        assert stem_metrics["plan"] == 0
        assert stem_metrics["actual"] == 1
        assert stem_metrics["execution_percent"] is None
        assert stem_metrics["forecast"] is None
        cut = save_report(
            db,
            owner_id=seller.id,
            data=data.model_copy(update={"metric": "CUT_STEMS"}),
            now=datetime(2026, 6, 2, 5, tzinfo=UTC),
        )
        assert cut["metrics"][1]["value"] == 0

        current = save_report(db, owner_id=seller.id, data=data, now=datetime.now(UTC))
        assert owned_run(db, UUID(current["id"]), seller.id) == current
        for run, owner in ((payload, seller.id), (current, other.id)):
            with pytest.raises(HTTPException) as error:
                owned_run(db, UUID(run["id"]), owner)
            assert error.value.status_code == 404
