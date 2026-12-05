from datetime import UTC, date, datetime
from decimal import Decimal

from backend.app.extensions.reports import average_order, utc_interval


def test_irkutsk_period_is_half_open_utc():
    assert utc_interval(date(2026, 6, 1), date(2026, 6, 2)) == (
        datetime(2026, 5, 31, 16, tzinfo=UTC),
        datetime(2026, 6, 2, 16, tzinfo=UTC),
    )


def test_average_order_unknown_when_no_orders():
    assert average_order(Decimal(0), 0) is None
    assert average_order(Decimal(10), 3) == Decimal("3.33")


def test_xlsx_uses_same_summary_and_period_as_payload():
    from io import BytesIO

    from openpyxl import load_workbook

    from backend.app.extensions.exports import export_xlsx

    payload = {
        "filters": {"start": "2026-06-01", "end": "2026-06-30"},
        "summary": {"revenue": "123.45", "orders": 2},
        "varieties": [{"name": "Пион", "stems": 5}],
    }
    book = load_workbook(BytesIO(export_xlsx(payload)), data_only=True)
    assert book["Обзор"]["B2"].value.date() == date(2026, 6, 1)
    assert book["Обзор"]["B4"].value == 123.45
    assert book["Сорта"]["A2"].value == "Пион"


def test_pdf_is_generated_from_report_payload():
    from backend.app.extensions.exports import export_pdf

    result = export_pdf(
        {
            "filters": {"start": "2026-06-01", "end": "2026-06-30"},
            "summary": {"revenue": "123.45"},
        }
    )
    assert result.startswith(b"%PDF-")
    assert len(result) > 1000


def test_sales_report_excludes_new_orders_and_uses_completed_date():
    from datetime import UTC, datetime

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import Order, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000000",
            name="Тест",
            password_hash="hash",
            role="BUYER",
            phone_verified=False,
        )
        db.add(user)
        db.flush()
        for status, total in [("COMPLETED", "100"), ("NEW", "300")]:
            db.add(
                Order(
                    customer_id=user.id,
                    idempotency_key=status,
                    request_hash="x",
                    status=status,
                    resource_status="ALLOCATED",
                    channel="WEB",
                    fulfillment="PICKUP",
                    desired_date=date(2026, 6, 1),
                    flower_total=Decimal(total),
                    goods_total=Decimal(total),
                    total=Decimal(total),
                    discount_amount=Decimal(0),
                    discount_percent=Decimal(0),
                    prepayment_required=Decimal(0),
                    completed_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
                )
            )
        db.commit()
        report = build_report(
            db,
            start=date(2026, 6, 1),
            end=date(2026, 6, 1),
            basis="completed",
            view="sales",
        )
        assert report["summary"]["orders"] == 1
        assert report["summary"]["revenue"] == "100.00"


def test_cash_report_does_not_treat_prepayment_as_sales():
    from datetime import UTC, datetime

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import Customer, Order, Payment, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        u = User(
            phone="+79990000001",
            name="Seller",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        c = Customer(phone="+79990000002", name="Client", phone_verified=False)
        db.add_all([u, c])
        db.flush()
        o = Order(
            customer_id=c.id,
            idempotency_key="1",
            request_hash="x",
            status="AWAITING_PREPAYMENT",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            flower_total=Decimal(100),
            goods_total=Decimal(100),
            total=Decimal(100),
            discount_amount=Decimal(0),
            discount_percent=Decimal(0),
            prepayment_required=Decimal(30),
        )
        db.add(o)
        db.flush()
        db.add(
            Payment(
                order_id=o.id,
                amount=Decimal(30),
                kind="PAYMENT",
                method="CASH",
                actor_id=u.id,
                idempotency_key="payment",
                received_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
            )
        )
        db.commit()
        report = build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 1), view="payments"
        )
        assert report["summary"]["revenue"] is None
        assert report["payments"][0]["received"] == "30.00"


def test_season_plan_and_material_movements():
    from datetime import UTC, datetime

    from sqlalchemy import create_engine, null
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import (
        Customer,
        Material,
        Movement,
        Order,
        SeasonPlan,
        SeasonPlanVersion,
        User,
    )

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        u = User(
            phone="+79990000011",
            name="Seller",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        c = Customer(phone="+79990000012", name="Client", phone_verified=False)
        m = Material(
            name="Лента",
            kind="RIBBON",
            unit="м",
            sale_price=Decimal(0),
            unit_cost=Decimal(10),
            stock=Decimal(7),
            reserved=Decimal(0),
            active=True,
        )
        plan = SeasonPlan(
            year=2026,
            bush_count=99,
            per_bush=Decimal(9),
            status="DRAFT",
            approved_at=null(),
        )
        db.add_all([u, c, m, plan])
        db.flush()
        for version, total in ((1, 180000), (2, 200000)):
            db.add(
                SeasonPlanVersion(
                    plan_id=plan.id,
                    version=version,
                    year=2026,
                    bush_count=40,
                    per_bush=Decimal(5000),
                    planned_revenue=Decimal(total),
                    approved_at=datetime(2026, 5, 1, tzinfo=UTC),
                )
            )
        db.add(
            Order(
                customer_id=c.id,
                idempotency_key="plan",
                request_hash="x",
                status="COMPLETED",
                resource_status="ALLOCATED",
                channel="WEB",
                fulfillment="PICKUP",
                desired_date=date(2026, 6, 1),
                flower_total=Decimal(150000),
                goods_total=Decimal(150000),
                total=Decimal(150000),
                discount_amount=Decimal(0),
                discount_percent=Decimal(0),
                prepayment_required=Decimal(0),
                completed_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
            )
        )
        db.add_all(
            [
                Movement(
                    material_id=m.id,
                    actor_id=u.id,
                    kind="RECEIPT",
                    quantity=Decimal(10),
                    unit_cost=Decimal(10),
                    created_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
                ),
                Movement(
                    material_id=m.id,
                    actor_id=u.id,
                    kind="ASSEMBLY",
                    quantity=Decimal(-3),
                    unit_cost=Decimal(10),
                    created_at=datetime(2026, 6, 2, 4, tzinfo=UTC),
                ),
            ]
        )
        db.commit()
        r = build_report(db, start=date(2026, 6, 1), end=date(2026, 6, 30))
        assert Decimal(r["summary"]["plan"]) == Decimal(200000)
        previous = build_report(
            db,
            start=date(2026, 6, 1),
            end=date(2026, 6, 30),
            view="plan",
            plan_id=plan.id,
            version=1,
        )
        assert Decimal(previous["summary"]["plan"]) == Decimal(180000)
        assert previous["plan"][0]["version"] == 1
        assert Decimal(r["summary"]["plan_actual"]) == Decimal(150000)
        assert Decimal(r["summary"]["plan_percent"]) == Decimal(75)
        assert Decimal(r["summary"]["plan_deviation"]) == Decimal(-50000)
        mat = r["materials"][0]
        assert [
            Decimal(mat[k])
            for k in ("opening", "received", "consumed", "closing", "spent")
        ] == [Decimal(0), Decimal(10), Decimal(3), Decimal(7), Decimal(30)]


def test_variety_filter_allocates_discount_and_deducts_goods_return():
    from datetime import UTC, datetime

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import (
        Customer,
        Order,
        OrderFlower,
        OrderItem,
        SalesReturn,
        User,
        Variety,
    )

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        u = User(
            phone="+79990000021",
            name="Seller",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        c = Customer(phone="+79990000022", name="Buyer", phone_verified=False)
        a = Variety(
            name="A", color="pink", price=Decimal(100), description="", active=True
        )
        b = Variety(
            name="B", color="white", price=Decimal(100), description="", active=True
        )
        db.add_all([u, c, a, b])
        db.flush()
        order = Order(
            customer_id=c.id,
            idempotency_key="sale",
            request_hash="x",
            status="COMPLETED",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            flower_total=Decimal(200),
            discount_amount=Decimal(20),
            discount_percent=Decimal(10),
            goods_total=Decimal(180),
            total=Decimal(180),
            prepayment_required=Decimal(0),
            completed_at=datetime(2026, 6, 1, 4, tzinfo=UTC),
        )
        db.add(order)
        db.flush()
        item = OrderItem(order_id=order.id, kind="STEMS", source="CATALOG")
        db.add(item)
        db.flush()
        flower = OrderFlower(
            item_id=item.id,
            variety_id=a.id,
            stage="BUD",
            quantity=1,
            unit_price=Decimal(100),
        )
        db.add_all(
            [
                flower,
                OrderFlower(
                    item_id=item.id,
                    variety_id=b.id,
                    stage="BUD",
                    quantity=1,
                    unit_price=Decimal(100),
                ),
            ]
        )
        db.flush()
        db.add(
            SalesReturn(
                order_id=order.id,
                order_flower_id=flower.id,
                quantity=1,
                amount=Decimal(90),
                actor_id=u.id,
                reason="Возврат",
                idempotency_key="return",
            )
        )
        db.commit()
        report = build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 30), variety_id=a.id
        )
        assert Decimal(report["summary"]["revenue"]) == 0
        assert report["summary"]["stems"] == 0
        full = build_report(db, start=date(2026, 6, 1), end=date(2026, 6, 30))
        assert Decimal(full["customers"][0]["average_order"]) == 90
        assert full["customers"][0]["favorite_variety"] == "B"
        assert Decimal(full["bouquets"][0]["revenue"]) == 90
        assert Decimal(full["bouquets"][0]["average_bouquet"]) == 90
        assert full["varieties"][1]["orders"] == 1
        assert Decimal(full["varieties"][1]["share_percent"]) == 100
        assert full["series"][0]["stems"] == 1
        assert sum(row["stems"] for row in full["stem_series"]) == 1
        assert (
            next(row["stems"] for row in full["stem_series"] if row["name"] == "B") == 1
        )
        assert Decimal(full["channels"][0]["revenue"]) == 90


def test_discount_allocation_never_overallocates_and_is_deterministic():
    from backend.app.extensions.reports import allocate_discount

    lines = [(1, Decimal("0.01")), (2, Decimal("0.01")), (3, Decimal("0.01"))]
    assert allocate_discount(lines, Decimal("0.02")) == {
        1: Decimal("0.01"),
        2: Decimal("0.01"),
        3: Decimal("0.00"),
    }


def test_legacy_sales_are_visible_without_inventing_unknown_date_or_price():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.imports import import_rows
    from backend.app.extensions.reports import build_report

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        import_rows(
            db,
            "тетрадь",
            [
                {
                    "source_id": "1",
                    "variety": "Пион",
                    "quantity": 5,
                    "sold_on": "2026-06-01",
                },
                {"source_id": "2", "variety": "Пион", "quantity": 3},
            ],
        )
        db.commit()
        result = build_report(db, start=date(2026, 6, 1), end=date(2026, 6, 30))
        assert result["legacy"]["dated_stems"] == 5
        assert result["legacy"]["unknown_date_records"] == 1
        assert result["legacy"]["unknown_amount_records"] == 1


def test_xlsx_filters_dates_are_typed_and_formula_text_is_escaped():
    from datetime import datetime
    from io import BytesIO

    from openpyxl import load_workbook

    from backend.app.extensions.exports import export_xlsx

    report = {
        "filters": {"start": "2026-06-01"},
        "summary": {},
        "customers": [{"name": '=HYPERLINK("evil")'}],
    }
    workbook = load_workbook(BytesIO(export_xlsx(report)))
    assert isinstance(workbook["Обзор"]["B2"].value, datetime)
    assert workbook["Покупатели"]["A2"].data_type != "f"


def test_material_receipt_does_not_change_payment_total():
    from datetime import UTC, datetime

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import Customer, Material, Movement, Order, Payment, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            phone="+79990000101",
            name="Seller",
            password_hash="x",
            role="SELLER",
            phone_verified=True,
        )
        customer = Customer(phone="+79990000102", name="Buyer", phone_verified=False)
        material = Material(
            name="Плёнка",
            kind="FILM",
            unit="м",
            sale_price=Decimal(0),
            unit_cost=Decimal(10),
            stock=Decimal(30),
            reserved=Decimal(0),
            active=True,
        )
        db.add_all([user, customer, material])
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="cash",
            request_hash="x",
            status="NEW",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            flower_total=Decimal(1000),
            goods_total=Decimal(1000),
            total=Decimal(1000),
            discount_amount=Decimal(0),
            discount_percent=Decimal(0),
            prepayment_required=Decimal(0),
        )
        db.add(order)
        db.flush()
        moment = datetime(2026, 6, 1, 4, tzinfo=UTC)
        db.add_all(
            [
                Payment(
                    order_id=order.id,
                    amount=Decimal(1000),
                    kind="PAYMENT",
                    method="CASH",
                    actor_id=user.id,
                    idempotency_key="pay",
                    received_at=moment,
                ),
                Movement(
                    material_id=material.id,
                    actor_id=user.id,
                    kind="RECEIPT",
                    quantity=Decimal(30),
                    unit_cost=Decimal(10),
                    created_at=moment,
                ),
            ]
        )
        db.commit()
        r = build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 30), view="payments"
        )
        assert Decimal(r["payments"][0]["received"]) == 1000
        assert Decimal(r["materials"][0]["received"]) == 30


def test_report_uses_shared_discount_rule():
    from backend.app.extensions.reports import allocate_discount
    from backend.app.rules import allocate_discount as shared

    assert allocate_discount is shared


def test_report_filters_order_dates_in_sql_and_batches_material_query():
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import Material

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                Material(
                    name=f"m{i}",
                    kind="RIBBON",
                    unit="м",
                    sale_price=0,
                    unit_cost=0,
                    stock=0,
                    reserved=0,
                    active=True,
                )
                for i in range(5)
            ]
        )
        db.commit()
        sql = []

        @event.listens_for(engine, "before_cursor_execute")
        def capture(conn, cursor, statement, parameters, context, executemany):
            sql.append(statement.lower())

        build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 30), basis="completed"
        )
        order_selects = [
            s for s in sql if "from orders" in s and s.lstrip().startswith("select")
        ]
        assert any(
            "completed_at >=" in s and "completed_at <" in s for s in order_selects
        )
        movement_selects = [
            s
            for s in sql
            if "from inventory_movements" in s and s.lstrip().startswith("select")
        ]
        assert len(movement_selects) <= 1


def test_export_lock_rejects_parallel_export_and_releases():
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine

    from backend.app.extensions.export_lock import export_guard

    engine = create_engine("sqlite://")
    with export_guard(engine):
        with pytest.raises(HTTPException) as exc, export_guard(engine):
            pass
        assert exc.value.status_code == 429
    with export_guard(engine):
        pass


def test_postgresql_export_lock_is_shared_between_connections():
    import os

    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine

    from backend.app.extensions.export_lock import export_guard

    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL required for cross-connection lock")
    engine = create_engine(url)
    assert (engine.url.database or "").endswith("_test")
    with export_guard(engine):
        with pytest.raises(HTTPException) as caught, export_guard(engine):
            pass
        assert caught.value.status_code == 429
    with export_guard(engine):
        pass
    engine.dispose()


def test_paid_basis_keeps_original_settlement_date_after_cash_refund():
    from datetime import UTC, datetime

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import Customer, Order, Payment, User

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(phone="+79990000001", name="Демо", password_hash="x", role="SELLER")
        db.add(user)
        db.flush()
        customer = Customer(phone=user.phone, name="Демо", user_id=user.id)
        db.add(customer)
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="paid-refund",
            request_hash="h",
            status="COMPLETED",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            flower_total=100,
            discount_amount=0,
            discount_percent=0,
            goods_total=100,
            total=100,
            prepayment_required=0,
            created_at=datetime(2026, 6, 1, tzinfo=UTC),
            completed_at=datetime(2026, 6, 1, tzinfo=UTC),
        )
        db.add(order)
        db.flush()
        db.add_all(
            [
                Payment(
                    order_id=order.id,
                    amount=100,
                    method="CASH",
                    kind="PAYMENT",
                    actor_id=user.id,
                    idempotency_key="p",
                    received_at=datetime(2026, 6, 1, tzinfo=UTC),
                ),
                Payment(
                    order_id=order.id,
                    amount=10,
                    method="CASH",
                    kind="REFUND",
                    actor_id=user.id,
                    idempotency_key="r",
                    reason="Демо возврат",
                    received_at=datetime(2026, 6, 2, tzinfo=UTC),
                ),
            ]
        )
        db.commit()
        report = build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 1), basis="paid"
        )
        assert report["summary"]["orders"] == 1


def test_export_material_receipts_have_quantity_units_not_rubles():
    from io import BytesIO

    from openpyxl import load_workbook

    from backend.app.extensions.exports import export_xlsx

    payload = {
        "filters": {},
        "summary": {"plan_actual": "150000.00"},
        "materials": [{"name": "Демо лента", "unit": "м", "received": "30"}],
        "payments": [{"received": "1000"}],
    }
    book = load_workbook(BytesIO(export_xlsx(payload)))
    assert book["Расходники"].cell(1, 3).value == "Приход, в единицах материала"
    assert book["Платежи"].cell(1, 1).value == "Получено, руб."
    assert book["Обзор"].cell(2, 1).value == "Факт сезона, руб."


def test_pdf_chart_preserves_total_when_period_has_many_points():
    from backend.app.extensions.exports import chart_points

    points = [{"date": f"2026-06-{i:02d}", "revenue": "10.00"} for i in range(1, 31)]
    plotted = chart_points(points)
    assert len(plotted) <= 12
    assert sum(Decimal(p["revenue"]) for p in plotted) == 300
    assert plotted[-1]["date"].endswith("2026-06-30")


def test_kind_only_report_includes_decoration_snapshot():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from backend.app.db import Base
    from backend.app.extensions.reports import build_report
    from backend.app.models import Customer, Order, OrderFlower, OrderItem, Variety

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        customer = Customer(phone="+79990000001", name="Демо")
        variety = Variety(name="Демо", color="pink", price=100)
        db.add_all([customer, variety])
        db.flush()
        order = Order(
            customer_id=customer.id,
            idempotency_key="decor",
            request_hash="h",
            status="COMPLETED",
            resource_status="ALLOCATED",
            channel="WEB",
            fulfillment="PICKUP",
            desired_date=date(2026, 6, 1),
            flower_total=1500,
            goods_total=1600,
            total=1600,
            discount_amount=0,
            discount_percent=0,
            prepayment_required=480,
            completed_at=datetime(2026, 6, 1, tzinfo=UTC),
        )
        db.add(order)
        db.flush()
        item = OrderItem(
            order_id=order.id, kind="CUSTOM", source="CONSTRUCTOR", decoration_total=100
        )
        db.add(item)
        db.flush()
        db.add(
            OrderFlower(
                item_id=item.id,
                variety_id=variety.id,
                stage="BUD",
                quantity=15,
                unit_price=100,
            )
        )
        db.commit()
        whole = build_report(db, start=date(2026, 6, 1), end=date(2026, 6, 30))
        by_kind = build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 30), kind="CUSTOM"
        )
        by_variety = build_report(
            db, start=date(2026, 6, 1), end=date(2026, 6, 30), variety_id=variety.id
        )
        assert Decimal(whole["summary"]["revenue"]) == 1600
        assert Decimal(by_kind["summary"]["revenue"]) == 1600
        assert Decimal(by_kind["bouquets"][0]["revenue"]) == 1600
        assert Decimal(by_variety["summary"]["revenue"]) == 1500
