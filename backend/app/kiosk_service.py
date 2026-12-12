from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .models import (
    CutBatch,
    Material,
    MaterialMovement,
    Order,
    OrderItem,
    OrderItemFlower,
    OrderItemMaterial,
)

HELD = ("CREATED", "CONFIRMED")


def lock_inventory(db: Session):
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(726493710)"))


def held_flowers(db: Session):
    rows = db.execute(
        select(
            OrderItemFlower.variety_id,
            OrderItemFlower.stage,
            func.sum(OrderItemFlower.quantity),
        )
        .join(OrderItem, OrderItem.id == OrderItemFlower.item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.status.in_(HELD),
            ~((Order.is_preorder.is_(True)) & (Order.status == "CREATED")),
        )
        .group_by(OrderItemFlower.variety_id, OrderItemFlower.stage)
    ).all()
    return {(r[0], r[1]): int(r[2]) for r in rows}


def held_materials(db: Session):
    rows = db.execute(
        select(OrderItemMaterial.material_id, func.sum(OrderItemMaterial.quantity))
        .join(OrderItem, OrderItem.id == OrderItemMaterial.item_id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.status.in_(HELD),
            ~((Order.is_preorder.is_(True)) & (Order.status == "CREATED")),
        )
        .group_by(OrderItemMaterial.material_id)
    ).all()
    return {r[0]: Decimal(r[1]) for r in rows}


def available_flowers(db: Session):
    rows = db.execute(
        select(CutBatch.variety_id, CutBatch.stage, func.sum(CutBatch.stock)).group_by(
            CutBatch.variety_id, CutBatch.stage
        )
    ).all()
    held = held_flowers(db)
    return {(r[0], r[1]): max(0, int(r[2]) - held.get((r[0], r[1]), 0)) for r in rows}


def assert_available(db: Session, flowers: dict, materials: dict):
    availability = available_flowers(db)
    for key, quantity in flowers.items():
        if quantity > availability.get(key, 0):
            raise HTTPException(409, "Недостаточно цветов на складе")
    held = held_materials(db)
    for material_id, quantity in materials.items():
        material = db.get(Material, material_id)
        if not material or quantity > material.stock - held.get(
            material_id, Decimal(0)
        ):
            raise HTTPException(409, "Недостаточно материалов на складе")


def order_needs(db: Session, order_id: int):
    flowers: dict[tuple[int, str], int] = defaultdict(int)
    materials: dict[int, Decimal] = defaultdict(Decimal)
    for row in db.scalars(
        select(OrderItemFlower)
        .join(OrderItem, OrderItem.id == OrderItemFlower.item_id)
        .where(OrderItem.order_id == order_id)
    ):
        flowers[(row.variety_id, row.stage)] += row.quantity
    for material_row in db.scalars(
        select(OrderItemMaterial)
        .join(OrderItem, OrderItem.id == OrderItemMaterial.item_id)
        .where(OrderItem.order_id == order_id)
    ):
        materials[material_row.material_id] += material_row.quantity
    return flowers, materials


def consume(db: Session, order_id: int, actual=None):
    flowers, materials = order_needs(db, order_id)
    for (variety_id, stage), quantity in flowers.items():
        batches = db.scalars(
            select(CutBatch)
            .where(
                CutBatch.variety_id == variety_id,
                CutBatch.stage == stage,
                CutBatch.stock > 0,
            )
            .order_by(CutBatch.priority.desc(), CutBatch.cut_date, CutBatch.id)
            .with_for_update()
        ).all()
        for batch in batches:
            used = min(batch.stock, quantity)
            batch.stock -= used
            quantity -= used
            if not quantity:
                break
        if quantity:
            raise HTTPException(409, "Недостаточно цветов на складе")
    held = held_materials(db)
    if actual is not None and not isinstance(actual, dict):
        raise HTTPException(422, "Проверьте расход")
    for material_id, quantity in materials.items():
        booked = quantity
        if actual is not None and str(material_id) in actual:
            try:
                quantity = Decimal(str(actual[str(material_id)]))
                if (
                    not quantity.is_finite()
                    or quantity < 0
                    or quantity != quantity.quantize(Decimal(".001"))
                ):
                    raise ValueError()
            except ArithmeticError, ValueError:
                raise HTTPException(422, "Проверьте расход") from None
        if not quantity:
            continue
        material = db.scalar(
            select(Material).where(Material.id == material_id).with_for_update()
        )
        if (
            not material
            or material.stock - held.get(material_id, 0) + booked < quantity
        ):
            raise HTTPException(409, "Недостаточно материалов на складе")
        material.stock -= quantity
        db.add(
            MaterialMovement(
                material_id=material.id,
                operation_kind="OUT",
                quantity=quantity,
                moved_on=datetime.now(ZoneInfo("Asia/Irkutsk")).date(),
                comment=f"Заказ № {order_id}",
            )
        )
