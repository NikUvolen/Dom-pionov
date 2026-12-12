"""Transactional daily operations and date-based allocation for a small kiosk."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .auth import csrf, current_user, require_seller
from .db import get_db
from .kiosk_service import (
    assert_available,
    available_flowers,
    lock_inventory,
    order_needs,
)
from .models import (
    Bush,
    CutBatch,
    FlowerVariety,
    Operation,
    Order,
    OrderItem,
    OrderItemFlower,
    User,
)


def today():
    return datetime.now(ZoneInfo("Asia/Irkutsk")).date()


def once(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    x_operation: UUID | None = Header(None),
):
    if x_operation:
        result = db.scalar(
            insert(Operation)
            .values(user_id=user.id, token=str(x_operation))
            .on_conflict_do_nothing()
            .returning(Operation.id)
        )
        if not result:
            raise HTTPException(409, "Эта операция уже выполнена. Обновите журнал.")


router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(require_seller), Depends(csrf), Depends(once)],
)


class Cut(BaseModel):
    variety_id: int
    bush_id: int | None = None
    buds: int = Field(default=0, ge=0, le=100000, strict=True)
    opened: int = Field(default=0, ge=0, le=100000, strict=True)


class Harvest(BaseModel):
    cut_date: date
    rows: list[Cut] = Field(min_length=1, max_length=100)


@router.post("/cuts")
def cuts(data: Harvest, db: Session = Depends(get_db)):
    lock_inventory(db)
    if data.cut_date > today():
        raise HTTPException(422, "Дата срезки ещё не наступила")
    for line in data.rows:
        v = db.get(FlowerVariety, line.variety_id)
        bush = db.get(Bush, line.bush_id) if line.bush_id is not None else None
        if (
            not v
            or not v.active
            or (
                line.bush_id is not None
                and (not bush or not bush.is_active or bush.variety_id != v.id)
            )
        ):
            raise HTTPException(422, "Проверьте сорт и куст")
        if not line.buds + line.opened:
            raise HTTPException(422, "Укажите количество срезанных цветов")
        for stage, qty in (("BUD", line.buds), ("OPEN", line.opened)):
            if qty:
                db.add(
                    CutBatch(
                        variety_id=v.id,
                        bush_id=line.bush_id,
                        stage=stage,
                        initial_qty=qty,
                        stock=qty,
                        cut_date=data.cut_date,
                        expires_on=data.cut_date + timedelta(days=10),
                    )
                )
        if line.bush_id and bush and bush.cut_status == "NONE":
            bush.cut_status = "PARTIAL"
        v.expected_buds = max(0, v.expected_buds - line.buds)
        v.expected_open = max(0, v.expected_open - line.opened)
    db.commit()
    return {"count": len(data.rows)}


def check_loss(db, batch, qty, confirmed):
    if qty <= 0 or qty > batch.stock:
        raise HTTPException(409, "Недостаточно свободного остатка")
    if (
        qty > available_flowers(db).get((batch.variety_id, batch.stage), 0)
        and confirmed is not True
    ):
        raise HTTPException(
            409,
            "Будут затронуты принятые заказы. Подтвердите изменение занятого остатка.",
        )


class Opening(BaseModel):
    batch_id: int | None = None
    variety_id: int | None = None
    quantity: int = Field(gt=0, strict=True)
    confirmed: bool = False


def opened_batch(batch, quantity, db):
    if batch.initial_qty == quantity:
        batch.stage = "OPEN"
    else:
        batch.initial_qty -= quantity
        batch.stock -= quantity
        db.add(
            CutBatch(
                variety_id=batch.variety_id,
                bush_id=batch.bush_id,
                stage="OPEN",
                cut_date=batch.cut_date,
                stock=quantity,
                initial_qty=quantity,
                expires_on=batch.expires_on,
                priority=batch.priority,
            )
        )


@router.post("/opening")
def opening(data: Opening, db: Session = Depends(get_db)):
    lock_inventory(db)
    if data.batch_id is not None:
        batch = db.get(CutBatch, data.batch_id)
        if not batch or batch.stage != "BUD":
            raise HTTPException(422, "Выберите партию бутонов")
        check_loss(db, batch, data.quantity, data.confirmed)
        opened_batch(batch, data.quantity, db)
        db.commit()
        return {"quantity": data.quantity}
    if data.variety_id is None:
        raise HTTPException(422, "Выберите партию бутонов")
    batches = list(
        db.scalars(
            select(CutBatch)
            .where(
                CutBatch.variety_id == data.variety_id,
                CutBatch.stage == "BUD",
                CutBatch.stock > 0,
            )
            .order_by(CutBatch.priority.desc(), CutBatch.cut_date, CutBatch.id)
        )
    )
    if data.quantity > sum(batch.stock for batch in batches):
        raise HTTPException(409, "Недостаточно свободного остатка")
    if (
        data.quantity > available_flowers(db).get((data.variety_id, "BUD"), 0)
        and data.confirmed is not True
    ):
        raise HTTPException(
            409,
            "Будут затронуты принятые заказы. Подтвердите изменение занятого остатка.",
        )
    remaining = data.quantity
    for batch in batches:
        take = min(batch.stock, remaining)
        if take:
            opened_batch(batch, take, db)
            remaining -= take
        if not remaining:
            break
    db.commit()
    return {"quantity": data.quantity}


def shortages(db: Session, projected=False):
    """Allocate each physical stem once, in pickup order. Future supply is for confirmation only."""
    balances = {
        (v, s): int(q)
        for v, s, q in db.execute(
            select(
                CutBatch.variety_id, CutBatch.stage, func.sum(CutBatch.stock)
            ).group_by(CutBatch.variety_id, CutBatch.stage)
        )
    }
    forecasts = {}
    if projected:
        for v in db.scalars(
            select(FlowerVariety).where(FlowerVariety.expected_on >= today())
        ):
            forecasts[(v.id, "BUD")] = (v.expected_on, v.expected_buds)
            forecasts[(v.id, "OPEN")] = (v.expected_on, v.expected_open)
    missing: dict[int, list[str]] = defaultdict(list)
    for oid, day, vid, stage, qty, name in db.execute(
        select(
            Order.id,
            Order.desired_date,
            OrderItemFlower.variety_id,
            OrderItemFlower.stage,
            OrderItemFlower.quantity,
            FlowerVariety.name,
        )
        .select_from(Order)
        .join(OrderItem)
        .join(OrderItemFlower)
        .join(FlowerVariety)
        .where(
            (Order.status == "CONFIRMED")
            | ((Order.status == "CREATED") & Order.is_preorder.is_(False))
        )
        .order_by(Order.desired_date, Order.id)
    ):
        k = (vid, stage)
        if k in forecasts and forecasts[k][0] <= day:
            balances[k] = balances.get(k, 0) + forecasts.pop(k)[1]
        left = balances.get(k, 0) - qty
        if left < 0:
            label = "бутоны" if stage == "BUD" else "раскрытые"
            missing[oid].append(f"{name}, {label} — {min(qty, -left)} шт.")
        balances[k] = left
    return missing


def confirm(db, order):
    _, materials = order_needs(db, order.id)
    assert_available(db, {}, materials)
    before = shortages(db, True)
    order.status = "CONFIRMED"
    db.flush()
    after = shortages(db, True)
    if order.id in after or any(before.get(k) != v for k, v in after.items()):
        raise HTTPException(
            409, "К дате получения не хватает цветов с учётом других заказов"
        )


def preorder_checks(db):
    """Expected supply versus every unconfirmed preorder, allocated in pickup order."""
    balances = {
        (v, s): int(q)
        for v, s, q in db.execute(
            select(
                CutBatch.variety_id, CutBatch.stage, func.sum(CutBatch.stock)
            ).group_by(CutBatch.variety_id, CutBatch.stage)
        )
    }
    forecasts = {}
    for v in db.scalars(
        select(FlowerVariety).where(FlowerVariety.expected_on >= today())
    ):
        forecasts[(v.id, "BUD")] = (v.expected_on, v.expected_buds)
        forecasts[(v.id, "OPEN")] = (v.expected_on, v.expected_open)
    preorders = {}
    missing = defaultdict(list)
    for oid, day, name, is_preorder, status, vid, stage, qty, variety in db.execute(
        select(
            Order.id,
            Order.desired_date,
            Order.recipient_name,
            Order.is_preorder,
            Order.status,
            OrderItemFlower.variety_id,
            OrderItemFlower.stage,
            OrderItemFlower.quantity,
            FlowerVariety.name,
        )
        .select_from(Order)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .join(OrderItemFlower, OrderItemFlower.item_id == OrderItem.id)
        .join(FlowerVariety, FlowerVariety.id == OrderItemFlower.variety_id)
        .where(Order.status.in_(("CREATED", "CONFIRMED")))
        .order_by(Order.desired_date, Order.id)
    ):
        if is_preorder and status == "CREATED":
            row = preorders.setdefault(
                oid,
                {
                    "order_id": oid,
                    "desired_date": day,
                    "recipient_name": name or "Покупатель",
                    "quantity": 0,
                },
            )
            row["quantity"] += qty
        key = (vid, stage)
        if key in forecasts and forecasts[key][0] <= day:
            balances[key] = balances.get(key, 0) + forecasts.pop(key)[1]
        left = balances.get(key, 0) - qty
        if left < 0:
            label = "бутоны" if stage == "BUD" else "раскрытые"
            missing[oid].append(f"{variety}, {label} — {min(qty, -left)} шт.")
        balances[key] = left
    return [
        {
            **row,
            "missing": missing.get(row["order_id"], []),
            "ready": not missing.get(row["order_id"], []),
        }
        for row in preorders.values()
    ]
