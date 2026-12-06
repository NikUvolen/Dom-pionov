"""Shared reporting calculations."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from backend.app.rules import allocate_discount

from .models import LegacySale


def utc_interval(start: date, end: date) -> tuple[datetime, datetime]:
    if end < start:
        raise ValueError("End date precedes start date")
    local = ZoneInfo("Asia/Irkutsk")
    return (
        datetime.combine(start, time.min, local).astimezone(UTC),
        datetime.combine(end + timedelta(days=1), time.min, local).astimezone(UTC),
    )


def average_order(revenue: Decimal, count: int) -> Decimal | None:
    if count < 0:
        raise ValueError("Count must be non-negative")
    return (
        (revenue / count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if count
        else None
    )


def build_report(
    db,
    *,
    start,
    end,
    basis="completed",
    view="sales",
    group_by="day",
    channel=None,
    status=None,
    customer_id=None,
    variety_id=None,
    kind=None,
    plot_id=None,
    plan_id=None,
    version=None,
    subtract_returns=True,
):
    """Aggregate persisted rows; unsupported attribution is returned as unknown."""
    from collections import defaultdict

    from sqlalchemy import case, func, select

    from backend.app.models import (
        Customer,
        CutBatch,
        FlowerReservation,
        HarvestForecast,
        Material,
        Movement,
        Order,
        OrderFlower,
        OrderItem,
        Payment,
        SalesReturn,
        SeasonPlanVersion,
        Variety,
    )

    if (
        basis not in {"completed", "created", "paid"}
        or view not in {"sales", "orders", "payments", "plan"}
        or group_by not in {"day", "week", "month"}
    ):
        raise ValueError("Некорректный фильтр отчёта")
    if (end - start).days > 3660:
        raise ValueError("Слишком большой период")
    lower, upper = utc_interval(start, end)
    filters = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "basis": basis,
        "view": view,
        "group_by": group_by,
        "channel": channel,
        "status": status,
        "customer_id": customer_id,
        "variety_id": variety_id,
        "kind": kind,
        "plot_id": plot_id,
    }
    if (plan_id is None) != (version is None):
        raise ValueError("Укажите план и версию")
    if plan_id is not None:
        filters.update(plan_id=plan_id, version=version)
    stmt = select(Order)
    if view in {"sales", "plan"}:
        stmt = stmt.where(Order.status == "COMPLETED")
    if channel:
        stmt = stmt.where(Order.channel == channel)
    if status:
        stmt = stmt.where(Order.status == status)
    if customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)
    if plot_id:
        stmt = stmt.where(
            Order.id.in_(
                select(FlowerReservation.order_id)
                .join(CutBatch, CutBatch.id == FlowerReservation.batch_id)
                .join(OrderFlower, OrderFlower.id == FlowerReservation.flower_id)
                .join(OrderItem, OrderItem.id == OrderFlower.item_id)
                .where(CutBatch.plot_id == plot_id, OrderItem.active.is_(True))
            )
        )
    if kind:
        stmt = stmt.where(
            Order.id.in_(
                select(OrderItem.order_id).where(
                    OrderItem.kind == kind, OrderItem.active.is_(True)
                )
            )
        )
    if variety_id:
        stmt = stmt.where(
            Order.id.in_(
                select(OrderItem.order_id)
                .join(OrderFlower, OrderFlower.item_id == OrderItem.id)
                .where(OrderFlower.variety_id == variety_id, OrderItem.active.is_(True))
            )
        )
    order_ids = stmt.with_only_columns(Order.id).subquery()
    if view == "payments":
        stmt = stmt.where(
            Order.id.in_(
                select(Payment.order_id).where(
                    Payment.received_at >= lower, Payment.received_at < upper
                )
            )
        )
        unknown = 0
    elif basis in {"created", "completed"}:
        column = Order.created_at if basis == "created" else Order.completed_at
        unknown = (
            db.scalar(
                select(func.count()).select_from(
                    stmt.where(column.is_(None)).subquery()
                )
            )
            or 0
        )
        stmt = stmt.where(column >= lower, column < upper)
    else:
        running = (
            select(
                Payment.order_id.label("order_id"),
                Payment.received_at.label("received_at"),
                func.sum(
                    case(
                        (Payment.kind == "PAYMENT", Payment.amount),
                        else_=-Payment.amount,
                    )
                )
                .over(
                    partition_by=Payment.order_id,
                    order_by=(Payment.received_at, Payment.id),
                    rows=(None, 0),
                )
                .label("balance"),
            )
            .where(Payment.order_id.in_(select(order_ids.c.id)))
            .subquery()
        )
        settlements = (
            select(running.c.order_id, func.min(running.c.received_at).label("paid_at"))
            .join(Order, Order.id == running.c.order_id)
            .where(running.c.balance >= Order.total)
            .group_by(running.c.order_id)
            .subquery()
        )
        unknown = (
            db.scalar(
                select(func.count())
                .select_from(order_ids)
                .outerjoin(settlements, settlements.c.order_id == order_ids.c.id)
                .where(settlements.c.paid_at.is_(None))
            )
            or 0
        )
        stmt = stmt.join(settlements, settlements.c.order_id == Order.id).where(
            settlements.c.paid_at >= lower, settlements.c.paid_at < upper
        )
    orders = db.scalars(stmt.limit(10001)).all()
    if len(orders) > 10000:
        raise ValueError("Слишком много заказов: сузьте период или фильтры")
    payments = db.scalars(
        select(Payment)
        .where(Payment.order_id.in_([order.id for order in orders]))
        .order_by(Payment.received_at, Payment.id)
        .limit(50001)
    ).all()
    if len(payments) > 50000:
        raise ValueError("Слишком много платежей: сузьте период или фильтры")
    by_order = defaultdict(list)
    for p in payments:
        by_order[p.order_id].append(p)

    def aware(dt):
        return dt.replace(tzinfo=UTC) if dt and dt.tzinfo is None else dt

    def order_date(order):
        if basis == "created":
            return aware(order.created_at)
        if basis == "completed":
            return aware(order.completed_at)
        balance = Decimal(0)
        paid_at = None
        for payment in by_order[order.id]:
            previous = balance
            balance += payment.amount if payment.kind == "PAYMENT" else -payment.amount
            if paid_at is None and previous < order.total <= balance:
                paid_at = aware(payment.received_at)
        return paid_at

    selected = []
    for order in orders:
        moment = order_date(order)
        if moment is not None and lower <= moment < upper:
            selected.append((order, moment))
    ids = [o.id for o, _ in selected]
    item_rows = db.execute(
        select(OrderItem, OrderFlower, Variety)
        .join(OrderFlower, OrderFlower.item_id == OrderItem.id)
        .join(Variety, Variety.id == OrderFlower.variety_id)
        .where(OrderItem.order_id.in_(ids), OrderItem.active.is_(True))
        .limit(50001)
    ).all()
    if len(item_rows) > 50000:
        raise ValueError("Слишком много строк состава: сузьте период")
    all_item_rows = item_rows
    returns = (
        db.scalars(select(SalesReturn).where(SalesReturn.order_id.in_(ids))).all()
        if subtract_returns
        else []
    )
    returned_by_flower = defaultdict(lambda: [0, Decimal(0)])
    returned_by_order = defaultdict(Decimal)
    for ret in returns:
        returned_by_flower[ret.order_flower_id][0] += ret.quantity
        returned_by_flower[ret.order_flower_id][1] += ret.amount
        returned_by_order[ret.order_id] += ret.amount
    rows_by_order = defaultdict(list)
    for item, flower, variety in all_item_rows:
        rows_by_order[item.order_id].append((item, flower, variety))
    order_map = {o.id: o for o, _ in selected}
    line_amount = {}
    for oid, rows in rows_by_order.items():
        rows.sort(key=lambda row: row[1].id)
        order = order_map[oid]
        discounts = allocate_discount(
            [(flower.id, flower.quantity * flower.unit_price) for _, flower, _ in rows],
            order.discount_amount,
        )
        for _, flower, _ in rows:
            line_amount[flower.id] = (
                flower.quantity * flower.unit_price
                - discounts[flower.id]
                - returned_by_flower[flower.id][1]
            )
    plot_quantities = defaultdict(int)
    if plot_id:
        for reservation, batch in db.execute(
            select(FlowerReservation, CutBatch)
            .join(CutBatch, CutBatch.id == FlowerReservation.batch_id)
            .join(OrderFlower, OrderFlower.id == FlowerReservation.flower_id)
            .join(OrderItem, OrderItem.id == OrderFlower.item_id)
            .where(
                FlowerReservation.order_id.in_(ids),
                CutBatch.plot_id == plot_id,
                OrderItem.active.is_(True),
            )
        ):
            plot_quantities[reservation.flower_id] += reservation.quantity
        if any(returned_by_flower[fid][0] for fid in plot_quantities):
            raise ValueError(
                "Нельзя распределить возврат по участку без указания партии возврата"
            )
        for flower_id, quantity in plot_quantities.items():
            flower = next((f for _, f, _ in all_item_rows if f.id == flower_id), None)
            if flower:
                line_amount[flower_id] = (
                    line_amount[flower_id] * quantity / flower.quantity
                ).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    item_rows = [
        row
        for row in all_item_rows
        if (not variety_id or row.OrderFlower.variety_id == variety_id)
        and (not kind or row.OrderItem.kind == kind)
        and (not plot_id or plot_quantities[row.OrderFlower.id])
    ]
    filtered = bool(variety_id or kind or plot_id)
    flower_attribution = bool(variety_id or plot_id)
    decoration_by_order = defaultdict(Decimal)
    if not flower_attribution:
        matching_items = {item.id: item for item, _, _ in item_rows}
        for item in matching_items.values():
            decoration_by_order[item.order_id] += item.decoration_total or Decimal(0)
    order_revenue = {
        o.id: (
            sum(
                (
                    line_amount[f.id]
                    for item, f, _ in item_rows
                    if item.order_id == o.id
                ),
                Decimal(0),
            )
            + decoration_by_order[o.id]
            if filtered
            else o.goods_total - returned_by_order[o.id]
        )
        for o, _ in selected
    }
    revenue = sum(order_revenue.values(), Decimal(0))
    stems = sum(
        (plot_quantities[row.OrderFlower.id] if plot_id else row.OrderFlower.quantity)
        - returned_by_flower[row.OrderFlower.id][0]
        for row in item_rows
    )
    customers, varieties, bouquets, channels, series = {}, {}, {}, {}, {}
    orders_by_id = {o.id: o for o, _ in selected}
    for order, moment in selected:
        local_date = moment.astimezone(ZoneInfo("Asia/Irkutsk")).date()
        if group_by == "week":
            local_date -= timedelta(days=local_date.weekday())
        elif group_by == "month":
            local_date = local_date.replace(day=1)
        point = series.setdefault(
            local_date.isoformat(),
            {"date": local_date.isoformat(), "orders": 0, "revenue": Decimal(0)},
        )
        point["orders"] += 1
        point["revenue"] += order_revenue[order.id]
        customer = customers.setdefault(
            order.customer_id,
            {
                "customer_id": order.customer_id,
                "orders": 0,
                "revenue": Decimal(0),
                "stems": 0,
            },
        )
        customer["orders"] += 1
        customer["revenue"] += order_revenue[order.id]
        channels[order.channel] = channels.get(order.channel, 0) + 1
    point_by_order = {}
    for order, moment in selected:
        day = moment.astimezone(ZoneInfo("Asia/Irkutsk")).date()
        if group_by == "week":
            day -= timedelta(days=day.weekday())
        elif group_by == "month":
            day = day.replace(day=1)
        point_by_order[order.id] = day.isoformat()
    variety_orders, bouquet_orders = defaultdict(set), defaultdict(set)
    stem_series = {}
    favorites = defaultdict(lambda: defaultdict(int))
    item_ids = set()
    for item, flower, variety in item_rows:
        customer = customers[orders_by_id[item.order_id].customer_id]
        customer["stems"] += (
            plot_quantities[flower.id] if plot_id else flower.quantity
        ) - returned_by_flower[flower.id][0]
        entry = varieties.setdefault(
            variety.id, {"variety_id": variety.id, "name": variety.name, "stems": 0}
        )
        entry["stems"] += (
            plot_quantities[flower.id] if plot_id else flower.quantity
        ) - returned_by_flower[flower.id][0]
        entry["revenue"] = str(
            Decimal(entry.get("revenue", "0")) + line_amount[flower.id]
        )
        net_stems = (
            plot_quantities[flower.id] if plot_id else flower.quantity
        ) - returned_by_flower[flower.id][0]
        favorites[orders_by_id[item.order_id].customer_id][variety.name] += net_stems
        stem_point = stem_series.setdefault(
            (point_by_order[item.order_id], variety.id),
            {
                "date": point_by_order[item.order_id],
                "variety_id": variety.id,
                "name": variety.name,
                "stems": 0,
            },
        )
        stem_point["stems"] += net_stems
        variety_orders[variety.id].add(item.order_id)
        bouquet_orders[item.kind].add(item.order_id)
        point = series[point_by_order[item.order_id]]
        point["stems"] = point.get("stems", 0) + net_stems
        b = bouquets.setdefault(
            item.kind,
            {"kind": item.kind, "items": 0, "stems": 0, "revenue": Decimal(0)},
        )
        b["revenue"] += line_amount[flower.id]
        b["stems"] += (
            plot_quantities[flower.id] if plot_id else flower.quantity
        ) - returned_by_flower[flower.id][0]
        if item.id not in item_ids:
            b["items"] += 1
            item_ids.add(item.id)
            # New rows have immutable customer-facing decoration snapshots; old
            # rows without that information are explicitly marked as unknown.
            decoration = getattr(item, "decoration_total", None)
            if not flower_attribution and decoration is not None:
                b["revenue"] += decoration
            elif (
                not filtered
                and orders_by_id[item.order_id].goods_total
                != orders_by_id[item.order_id].flower_total
                - orders_by_id[item.order_id].discount_amount
            ):
                b["unknown_decoration_items"] = b.get("unknown_decoration_items", 0) + 1
    flower_revenue = sum(
        (Decimal(entry["revenue"]) for entry in varieties.values()), Decimal(0)
    )
    for vid, entry in varieties.items():
        entry["orders"] = len(variety_orders[vid])
        entry["share_percent"] = (
            str(
                (Decimal(entry["revenue"]) * 100 / flower_revenue).quantize(
                    Decimal(".01")
                )
            )
            if flower_revenue
            else None
        )
    for bouquet_kind, entry in bouquets.items():
        entry["orders"] = len(bouquet_orders[bouquet_kind])
        entry["average_bouquet"] = (
            str((entry["revenue"] / entry["items"]).quantize(Decimal(".01")))
            if entry["items"]
            else None
        )
        entry["revenue"] = str(entry["revenue"])
    channel_rows = [
        {
            "channel": channel,
            "orders": count,
            "revenue": str(
                sum(
                    (order_revenue[o.id] for o, _ in selected if o.channel == channel),
                    Decimal(0),
                )
            ),
            "custom_orders": len(
                {
                    item.order_id
                    for item, _, _ in item_rows
                    if item.kind == "CUSTOM"
                    and orders_by_id[item.order_id].channel == channel
                }
            ),
        }
        for channel, count in channels.items()
    ]
    relevant_payments = [
        p
        for p in payments
        if p.order_id in {o.id for o in orders}
        and lower <= aware(p.received_at) < upper
    ]
    received = sum(
        (p.amount for p in relevant_payments if p.kind == "PAYMENT"), Decimal(0)
    )
    refunded = sum(
        (p.amount for p in relevant_payments if p.kind == "REFUND"), Decimal(0)
    )
    customer_map = {
        c.id: c
        for c in db.scalars(select(Customer).where(Customer.id.in_(list(customers))))
    }
    for customer in customers.values():
        user = customer_map.get(customer["customer_id"])
        customer["name"] = user.name if user else None
        customer["average_order"] = str(
            average_order(customer["revenue"], customer["orders"])
        )
        counts = favorites[customer["customer_id"]]
        customer["favorite_variety"] = (
            min(counts, key=lambda name: (-counts[name], name))
            if counts and max(counts.values()) > 0
            else None
        )
        customer["revenue"] = str(customer["revenue"])
    for point in series.values():
        point["revenue"] = str(point["revenue"])
    plan_obj = None
    if plan_id is not None:
        plan_obj = db.get(SeasonPlanVersion, (plan_id, version))
        if plan_obj is None:
            raise ValueError("Версия плана не найдена")
    elif start.year == end.year:
        plan_obj = db.scalar(
            select(SeasonPlanVersion)
            .where(SeasonPlanVersion.year == end.year)
            .order_by(SeasonPlanVersion.version.desc())
            .limit(1)
        )
    plan_total = plan_obj.planned_revenue if plan_obj else None
    season_actual = None
    if plan_obj:
        season_start = plan_obj.start_date or date(plan_obj.year, 1, 1)
        season_end = min(end, plan_obj.end_date or date(plan_obj.year, 12, 31))
        year_start, _ = utc_interval(season_start, season_start)
        _, season_upper = utc_interval(season_end, season_end)
        season_orders = db.scalars(
            select(Order).where(
                Order.status == "COMPLETED",
                Order.completed_at >= year_start,
                Order.completed_at < season_upper,
            )
        ).all()
        season_actual = sum(
            (o.flower_total - o.discount_amount for o in season_orders), Decimal(0)
        )
        season_actual -= sum(
            (
                r.amount
                for r in db.scalars(
                    select(SalesReturn).where(
                        SalesReturn.order_id.in_([o.id for o in season_orders]),
                        SalesReturn.created_at < season_upper,
                    )
                )
            ),
            Decimal(0),
        )
    plan_percent = (
        (season_actual * 100 / plan_total).quantize(Decimal(".01"))
        if plan_total and season_actual is not None
        else None
    )
    plan_deviation = (
        season_actual - plan_total
        if plan_total is not None and season_actual is not None
        else None
    )
    movement_totals = db.execute(
        select(
            Movement.material_id,
            func.coalesce(
                func.sum(
                    case((Movement.created_at >= upper, Movement.quantity), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case((Movement.created_at < upper, Movement.quantity), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Movement.created_at >= lower)
                            & (Movement.created_at < upper)
                            & (Movement.kind == "RECEIPT"),
                            Movement.quantity,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Movement.created_at >= lower)
                            & (Movement.created_at < upper)
                            & (Movement.kind == "ASSEMBLY"),
                            -Movement.quantity,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Movement.created_at >= lower)
                            & (Movement.created_at < upper)
                            & (~Movement.kind.in_(["RECEIPT", "ASSEMBLY"])),
                            Movement.quantity,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Movement.created_at >= lower)
                            & (Movement.created_at < upper)
                            & (Movement.kind == "ASSEMBLY"),
                            -Movement.quantity * Movement.unit_cost,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case((Movement.created_at < lower, Movement.quantity), else_=0)
                ),
                0,
            ),
        )
        .where(Movement.material_id.is_not(None))
        .group_by(Movement.material_id)
    ).all()
    totals_by_material = {row[0]: row[1:] for row in movement_totals}
    material_report = []
    materials = db.scalars(select(Material).limit(10001)).all()
    if len(materials) > 10000:
        raise ValueError("Слишком много материалов")
    for material in materials:
        (
            later,
            before_end,
            material_received,
            consumed,
            adjustment,
            spent,
            before_start,
        ) = totals_by_material.get(material.id, (Decimal(0),) * 7)
        closing = material.stock - later
        opening = closing - (before_end - before_start)
        material_report.append(
            {
                "name": material.name,
                "unit": material.unit,
                "opening": str(opening),
                "received": str(material_received),
                "consumed": str(consumed),
                "adjustment": str(adjustment),
                "closing": str(closing),
                "reserved": str(material.reserved),
                "available": str(material.stock - material.reserved),
                "unit_cost": str(material.unit_cost),
                "spent": str(spent),
            }
        )
    harvest = [
        {
            "batch_id": b.id,
            "variety_id": b.variety_id,
            "plot_id": b.plot_id,
            "cut_date": b.cut_date.isoformat(),
            "stock": b.stock,
            "reserved": b.reserved,
        }
        for b in db.scalars(
            select(CutBatch).where(CutBatch.cut_date >= start, CutBatch.cut_date <= end)
        )
    ]
    forecasts = [
        {
            "id": f.id,
            "variety_id": f.variety_id,
            "start_date": f.start_date.isoformat(),
            "end_date": f.end_date.isoformat(),
            "quantity": f.quantity,
            "reserved": f.reserved,
        }
        for f in db.scalars(
            select(HarvestForecast).where(
                HarvestForecast.start_date <= end, HarvestForecast.end_date >= start
            )
        )
    ]
    legacy_summary = db.execute(
        select(
            func.coalesce(func.sum(LegacySale.quantity), 0),
            func.coalesce(func.sum(LegacySale.amount), 0),
            func.count(case((LegacySale.amount.is_(None), 1))),
        ).where(LegacySale.sold_on >= start, LegacySale.sold_on <= end)
    ).one()
    legacy = {
        "dated_stems": legacy_summary[0],
        "known_amount": str(legacy_summary[1]),
        "unknown_amount_records": legacy_summary[2],
        "unknown_date_records": db.scalar(
            select(func.count())
            .select_from(LegacySale)
            .where(LegacySale.sold_on.is_(None))
        )
        or 0,
        "note": "Исторические записи отдельно; неизвестные даты и суммы не подставляются.",
    }
    return {
        "filters": filters,
        "legacy": legacy,
        "attribution_note": "Выручка по сортам, типам и участкам включает только цветы после скидки; оформление и такси исключены."
        if flower_attribution
        else "Выручка товаров включает оформление, но не стоимость такси.",
        "summary": {
            "revenue": str(revenue.quantize(Decimal(".01")))
            if view in {"sales", "plan"}
            else None,
            "order_sum": str(revenue.quantize(Decimal(".01")))
            if view == "orders"
            else None,
            "stems": stems if view != "payments" else None,
            "orders": len(selected) if view != "payments" else None,
            "average_order": str(average_order(revenue, len(selected)))
            if selected and view in {"sales", "plan"}
            else None,
            "plan": str(plan_total) if plan_total is not None else None,
            "plan_actual": str(season_actual) if season_actual is not None else None,
            "plan_percent": str(plan_percent) if plan_percent is not None else None,
            "plan_deviation": str(plan_deviation)
            if plan_deviation is not None
            else None,
        },
        "series": sorted(series.values(), key=lambda point: point["date"])
        if view != "payments"
        else [],
        "stem_series": sorted(
            stem_series.values(), key=lambda point: (point["date"], point["variety_id"])
        )
        if view != "payments"
        else [],
        "customers": list(customers.values()) if view != "payments" else [],
        "varieties": list(varieties.values()) if view != "payments" else [],
        "bouquets": list(bouquets.values()) if view != "payments" else [],
        "materials": material_report,
        "harvest": harvest,
        "plan": [
            {
                "year": plan_obj.year,
                "version": plan_obj.version,
                "bush_count": plan_obj.bush_count,
                "per_bush": str(plan_obj.per_bush),
                "total": str(plan_total),
            }
        ]
        if plan_obj
        else [],
        "payments": [{"received": str(received), "refunded": str(refunded)}],
        "channels": channel_rows,
        "preorders": forecasts,
        "unknown_dates": unknown,
    }
