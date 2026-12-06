"""Operational report rows derived from orders, reservations and saved selections."""

import json
from collections import defaultdict
from datetime import UTC
from decimal import Decimal

from sqlalchemy import or_, select

from backend.app.models import (
    CutBatch,
    FlowerReservation,
    HarvestForecast,
    Order,
    OrderFlower,
    OrderItem,
    Recommendation,
    SalesReturn,
    Variety,
)

from .reports import utc_interval
from .season_facts import local_day


def sold_by_plot(db, filters):
    lower, upper = utc_interval(filters["start"], filters["end"])
    return_ids = select(SalesReturn.order_flower_id).where(
        SalesReturn.created_at >= lower, SalesReturn.created_at < upper
    )
    query = (
        select(
            OrderFlower.id,
            OrderFlower.variety_id,
            OrderFlower.quantity,
            Order.completed_at,
        )
        .join(OrderItem, OrderItem.id == OrderFlower.item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.status == "COMPLETED",
            OrderItem.active.is_(True),
            Order.completed_at < upper,
            or_(Order.completed_at >= lower, OrderFlower.id.in_(return_ids)),
        )
    )
    if filters.get("variety_id"):
        query = query.where(OrderFlower.variety_id == filters["variety_id"])
    lines = {row[0]: row[1:] for row in db.execute(query)}
    allocations = defaultdict(lambda: defaultdict(int))
    for fid, pid, quantity in db.execute(
        select(
            FlowerReservation.flower_id, CutBatch.plot_id, FlowerReservation.quantity
        )
        .join(CutBatch, CutBatch.id == FlowerReservation.batch_id)
        .where(FlowerReservation.flower_id.in_(lines))
    ):
        allocations[fid][pid] += quantity
    grouped = defaultdict(Decimal)
    for fid, (vid, quantity, moment) in lines.items():
        by_plot = allocations[fid]
        remainder = quantity - sum(by_plot.values())
        if remainder > 0:
            by_plot[None] += remainder
        moment = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
        if lower <= moment < upper:
            for pid, assigned in by_plot.items():
                grouped[vid, pid] += assigned
    for ret in db.scalars(
        select(SalesReturn).where(
            SalesReturn.order_flower_id.in_(lines),
            SalesReturn.created_at >= lower,
            SalesReturn.created_at < upper,
        )
    ):
        vid, ordered, _ = lines[ret.order_flower_id]
        assigned = allocations[ret.order_flower_id]
        if ret.quantity == ordered:
            for pid, quantity in assigned.items():
                grouped[vid, pid] -= quantity
        else:
            pid = next(iter(assigned)) if len(assigned) == 1 else None
            grouped[vid, pid] -= ret.quantity
    return [
        {"variety_id": v, "plot_id": p, "sold": str(q)}
        for (v, p), q in grouped.items()
        if not filters.get("plot_id") or p == filters["plot_id"]
    ]


def _order_filters(stmt, filters):
    for key in ("status", "channel", "customer_id"):
        if filters.get(key) is not None:
            stmt = stmt.where(getattr(Order, key) == filters[key])
    return stmt


def preorder_recommendation_rows(db, filters):
    lower, upper = utc_interval(filters["start"], filters["end"])
    created = (Order.created_at >= lower, Order.created_at < upper)
    query = (
        select(Order, Variety.name, HarvestForecast.stage, FlowerReservation.quantity)
        .join(FlowerReservation, FlowerReservation.order_id == Order.id)
        .join(HarvestForecast, HarvestForecast.id == FlowerReservation.forecast_id)
        .join(Variety, Variety.id == HarvestForecast.variety_id)
        .join(OrderFlower, OrderFlower.id == FlowerReservation.flower_id)
        .join(OrderItem, OrderItem.id == OrderFlower.item_id)
        .where(*created, OrderItem.active.is_(True))
    )
    if filters.get("variety_id"):
        query = query.where(Variety.id == filters["variety_id"])
    if filters.get("plot_id"):
        query = query.where(HarvestForecast.plot_id == filters["plot_id"])
    if filters.get("kind"):
        query = query.where(OrderItem.kind == filters["kind"])

    def order_row(order, variety=None, stage=None, qty=None):
        return {
            "type": "Предзаказ",
            "order_id": order.id,
            "status": order.status,
            "created_date": local_day(order.created_at).isoformat(),
            "desired_date": order.desired_date.isoformat(),
            "variety": variety,
            "stage": stage,
            "quantity": qty,
            "suggestions": None,
        }

    rows = [
        order_row(o, name, stage, qty)
        for o, name, stage, qty in db.execute(_order_filters(query, filters))
    ]
    represented = {r["order_id"] for r in rows}
    if not filters.get("plot_id"):
        marked = select(Order).where(
            *created, Order.preordered.is_(True), Order.id.not_in(represented)
        )
        if filters.get("variety_id") or filters.get("kind"):
            items = (
                select(OrderItem.order_id)
                .join(OrderFlower, OrderFlower.item_id == OrderItem.id)
                .where(OrderItem.active.is_(True))
            )
            if filters.get("variety_id"):
                items = items.where(OrderFlower.variety_id == filters["variety_id"])
            if filters.get("kind"):
                items = items.where(OrderItem.kind == filters["kind"])
            marked = marked.where(Order.id.in_(items))
        rows.extend(order_row(o) for o in db.scalars(_order_filters(marked, filters)))
    if not any(
        filters.get(k)
        for k in ("variety_id", "plot_id", "status", "channel", "customer_id", "kind")
    ):
        for record in db.scalars(
            select(Recommendation).where(
                Recommendation.created_at >= lower, Recommendation.created_at < upper
            )
        ):
            results = json.loads(record.result)
            suggestions = len(results) if isinstance(results, list) else None
            rows.append(
                {
                    "type": "Подбор",
                    "order_id": record.order_id,
                    "status": "Заказ оформлен" if record.order_id else "Без заказа",
                    "created_date": local_day(record.created_at).isoformat(),
                    "desired_date": None,
                    "variety": None,
                    "stage": None,
                    "quantity": None,
                    "suggestions": suggestions,
                }
            )
    if len(rows) > 20000:
        raise ValueError("Слишком много предзаказов и подборов. Сузьте период.")
    return sorted(
        rows, key=lambda row: (row["created_date"], row["type"], row["order_id"] or 0)
    )
