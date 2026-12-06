"""Comparable, dated operational and archival facts used by season reports."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import TypedDict
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from backend.app.models import (
    CutBatch,
    FlowerReservation,
    Movement,
    Order,
    OrderFlower,
    OrderItem,
    SalesReturn,
    SeasonPlanVersion,
    Variety,
)
from backend.app.rules import allocate_discount

from .models import HistoricalSeason, LegacySale
from .reports import utc_interval

IRKUTSK = ZoneInfo("Asia/Irkutsk")
CENT = Decimal(".01")


class Attribution(TypedDict, total=False):
    order_id: int
    customer_id: int
    channel: str
    is_return: bool


@dataclass(frozen=True)
class Fact:
    date: date
    variety_id: int | None
    variety_name: str
    value: Decimal
    order_id: int | None = None
    customer_id: int | None = None
    channel: str | None = None
    kind: str | None = None
    item_id: int | None = None
    is_return: bool = False
    discount: Decimal = Decimal(0)
    decoration: Decimal = Decimal(0)


def local_day(moment: datetime) -> date:
    return (
        (moment if moment.tzinfo else moment.replace(tzinfo=UTC))
        .astimezone(IRKUTSK)
        .date()
    )


def season_ranges(db: Session, years: list[int]) -> dict[int, tuple[date, date]]:
    ranges = {}
    versions = db.scalars(
        select(SeasonPlanVersion)
        .where(SeasonPlanVersion.year.in_(years))
        .order_by(SeasonPlanVersion.year, SeasonPlanVersion.version.desc())
    )
    seen = set()
    for row in versions:
        if row.year not in seen and row.start_date and row.end_date:
            ranges[row.year] = (row.start_date, row.end_date)
        seen.add(row.year)
    for season in db.scalars(
        select(HistoricalSeason).where(HistoricalSeason.year.in_(years))
    ):
        ranges[season.year] = (season.start_date, season.end_date)
    return ranges


def load_season_facts(
    db: Session,
    *,
    start: date,
    end: date,
    metric: str,
    variety_id: int | None = None,
    plot_id: int | None = None,
    include_archive: bool = True,
    customer_id: int | None = None,
    channel: str | None = None,
    kind: str | None = None,
) -> list[Fact]:
    if start > end:
        return []
    lower, upper = utc_interval(start, end)
    if metric == "CUT_STEMS":
        cuts = (
            select(CutBatch.cut_date, Variety, Movement.quantity)
            .join(CutBatch, CutBatch.id == Movement.batch_id)
            .join(Variety, Variety.id == CutBatch.variety_id)
            .where(
                Movement.kind == "HARVEST",
                CutBatch.cut_date >= start,
                CutBatch.cut_date <= end,
            )
        )
        if variety_id is not None:
            cuts = cuts.where(CutBatch.variety_id == variety_id)
        if plot_id is not None:
            cuts = cuts.where(CutBatch.plot_id == plot_id)
        return [
            Fact(moment, v.id, v.name_ru or v.name, Decimal(quantity))
            for moment, v, quantity in db.execute(cuts)
        ]

    if metric not in {"FLOWER_REVENUE", "SOLD_STEMS"}:
        raise ValueError("Неизвестный показатель")
    refunds_stmt = select(SalesReturn).where(
        SalesReturn.created_at >= lower, SalesReturn.created_at < upper
    )
    stmt = select(Order).where(
        Order.status == "COMPLETED",
        Order.completed_at < upper,
        or_(
            Order.completed_at >= lower,
            Order.id.in_(refunds_stmt.with_only_columns(SalesReturn.order_id)),
        ),
    )
    if customer_id is not None:
        stmt = stmt.where(Order.customer_id == customer_id)
    if channel is not None:
        stmt = stmt.where(Order.channel == channel)
    orders = {o.id: o for o in db.scalars(stmt.limit(10001))}
    if len(orders) > 10000:
        raise ValueError("Слишком много заказов. Сузьте период.")
    lines = defaultdict(list)
    by_flower = {}
    line_rows = db.execute(
        select(OrderItem, OrderFlower, Variety)
        .join(OrderFlower, OrderFlower.item_id == OrderItem.id)
        .join(Variety, Variety.id == OrderFlower.variety_id)
        .where(OrderItem.order_id.in_(orders), OrderItem.active.is_(True))
        .order_by(OrderFlower.id)
        .limit(50001)
    ).all()
    if len(line_rows) > 50000:
        raise ValueError("Слишком много позиций заказов. Сузьте период.")
    for item, flower, v in line_rows:
        lines[item.order_id].append((item, flower, v))
        by_flower[flower.id] = (item, flower, v)
    plot_qty = {}
    if plot_id is not None:
        plot_qty = dict(
            db.execute(
                select(
                    FlowerReservation.flower_id, func.sum(FlowerReservation.quantity)
                )
                .join(CutBatch, CutBatch.id == FlowerReservation.batch_id)
                .where(
                    FlowerReservation.flower_id.in_(by_flower),
                    CutBatch.plot_id == plot_id,
                )
                .group_by(FlowerReservation.flower_id)
            ).all()
        )

    def matches(item, variety):
        return (variety_id is None or variety.id == variety_id) and (
            kind is None or item.kind == kind
        )

    result = []
    for order in orders.values():
        if order.completed_at is None:
            continue
        day = local_day(order.completed_at)
        if day < start:
            continue
        rows = lines[order.id]
        attribution: Attribution = {
            "order_id": order.id,
            "customer_id": order.customer_id,
            "channel": order.channel,
        }
        whole_order = variety_id is None and plot_id is None and kind is None
        order_decoration = (
            order.goods_total - order.flower_total + order.discount_amount
        )
        if not rows and whole_order:
            result.append(
                Fact(
                    day,
                    None,
                    "Без указания сорта",
                    order.flower_total - order.discount_amount
                    if metric == "FLOWER_REVENUE"
                    else Decimal(0),
                    **attribution,
                    discount=order.discount_amount,
                    decoration=order_decoration,
                )
            )
        discount = allocate_discount(
            [(f.id, f.quantity * f.unit_price) for _, f, _ in rows],
            order.discount_amount,
        )
        counted_items = set()
        decoration = Decimal(0)
        for item, flower, v in rows:
            if not matches(item, v):
                continue
            qty = flower.quantity if plot_id is None else plot_qty.get(flower.id, 0)
            if qty == 0:
                continue
            value = Decimal(qty)
            allocated = (discount[flower.id] * qty / flower.quantity).quantize(
                CENT, rounding=ROUND_HALF_UP
            )
            wrapping = Decimal(0)
            if variety_id is None and plot_id is None and item.id not in counted_items:
                wrapping = item.decoration_total or Decimal(0)
                decoration += wrapping
                counted_items.add(item.id)
            if metric == "FLOWER_REVENUE":
                amount = flower.quantity * flower.unit_price - discount[flower.id]
                value = (amount * qty / flower.quantity).quantize(
                    CENT, rounding=ROUND_HALF_UP
                )
            result.append(
                Fact(
                    day,
                    v.id,
                    v.name_ru or v.name,
                    value,
                    **attribution,
                    item_id=item.id,
                    kind=item.kind,
                    discount=allocated,
                    decoration=wrapping,
                )
            )
        if (
            rows
            and whole_order
            and metric == "FLOWER_REVENUE"
            and decoration != order_decoration
        ):
            result.append(
                Fact(
                    day,
                    None,
                    "Без указания сорта",
                    Decimal(0),
                    **attribution,
                    decoration=order_decoration - decoration,
                )
            )

    for refund in db.scalars(refunds_stmt.where(SalesReturn.order_id.in_(orders))):
        order = orders[refund.order_id]
        attribution = {
            "order_id": order.id,
            "customer_id": order.customer_id,
            "channel": order.channel,
            "is_return": True,
        }
        match = by_flower.get(refund.order_flower_id)
        if match is None:
            if (
                metric == "FLOWER_REVENUE"
                and variety_id is None
                and plot_id is None
                and kind is None
            ):
                result.append(
                    Fact(
                        local_day(refund.created_at),
                        None,
                        "Без указания сорта",
                        -refund.amount,
                        **attribution,
                    )
                )
            continue
        item, flower, v = match
        if not matches(item, v):
            continue
        if plot_id is not None:
            qty = plot_qty.get(flower.id, 0)
            # A return of the entire line may be allocated exactly by quantity.
            # An ambiguous partial return remains on the unassigned farm total.
            if not qty or (
                qty != flower.quantity and refund.quantity != flower.quantity
            ):
                continue
        value = (
            refund.amount if metric == "FLOWER_REVENUE" else Decimal(refund.quantity)
        )
        if plot_id is not None and qty != flower.quantity:
            value = (
                Decimal(qty)
                if metric == "SOLD_STEMS"
                else (refund.amount * qty / flower.quantity).quantize(
                    CENT, rounding=ROUND_HALF_UP
                )
            )
        result.append(
            Fact(
                local_day(refund.created_at),
                v.id,
                v.name_ru or v.name,
                -value,
                **attribution,
                item_id=item.id,
                kind=item.kind,
            )
        )

    if (
        include_archive
        and plot_id is None
        and customer_id is None
        and channel is None
        and kind is None
    ):
        legacy = (
            select(LegacySale, Variety)
            .outerjoin(Variety, Variety.id == LegacySale.variety_id)
            .outerjoin(Order, Order.id == LegacySale.linked_order_id)
            .where(
                LegacySale.sold_on >= start,
                LegacySale.sold_on <= end,
                or_(Order.id.is_(None), Order.status != "COMPLETED"),
            )
        )
        if variety_id is not None:
            legacy = legacy.where(LegacySale.variety_id == variety_id)
        if metric == "FLOWER_REVENUE":
            legacy = legacy.where(
                LegacySale.revenue_basis == "FLOWERS_ONLY",
                LegacySale.amount.is_not(None),
            )
        for sale, v in db.execute(legacy):
            if sale.sold_on is None:
                continue
            archived_value = (
                sale.amount if metric == "FLOWER_REVENUE" else Decimal(sale.quantity)
            )
            if archived_value is not None:
                result.append(
                    Fact(
                        sale.sold_on,
                        sale.variety_id,
                        (v.name_ru or v.name) if v else sale.variety,
                        archived_value,
                    )
                )

    return result
