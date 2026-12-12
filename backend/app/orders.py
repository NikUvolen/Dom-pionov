from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import csrf, current_user, normalize_phone, optional_user
from .catalog import row
from .daily import once, shortages
from .db import get_db
from .kiosk_service import assert_available, lock_inventory
from .models import (
    BouquetTemplate,
    BouquetTemplateFlower,
    BouquetTemplateMaterial,
    Customer,
    FlowerVariety,
    LoyaltyRule,
    Material,
    Order,
    OrderItem,
    OrderItemFlower,
    OrderItemMaterial,
    User,
)

router = APIRouter(tags=["orders"])


class FlowerInput(BaseModel):
    variety_id: int
    stage: str
    quantity: int = Field(gt=0, le=10000)

    @model_validator(mode="after")
    def valid_stage(self):
        if self.stage not in ("BUD", "OPEN"):
            raise ValueError("Некорректная стадия")
        return self


class MaterialInput(BaseModel):
    material_id: int
    quantity: Decimal = Field(gt=0, le=10000, decimal_places=3)


class ItemInput(BaseModel):
    kind: str
    source: str
    template_id: int | None = None
    flowers: list[FlowerInput] = []
    materials: list[MaterialInput] = []
    packaging_id: int | None = None
    ribbon_id: int | None = None


class OrderInput(BaseModel):
    items: list[ItemInput] = Field(min_length=1, max_length=100)
    fulfillment: str
    desired_date: date
    recipient_name: str | None = None
    recipient_phone: str | None = None
    comment: str | None = None
    is_preorder: bool = False
    channel: str = "WEB"
    expected_total: Decimal | None = None

    @model_validator(mode="after")
    def valid(self):
        if self.fulfillment not in ("PICKUP", "TAXI"):
            raise ValueError("Некорректный способ получения")
        if self.desired_date < datetime.now(ZoneInfo("Asia/Irkutsk")).date():
            raise ValueError("Дата заказа уже прошла")
        return self


def customer_for(db: Session, user: User | None, data: OrderInput, create=False):
    if not user:
        return None
    if user.role == "BUYER":
        customer = db.scalar(select(Customer).where(Customer.user_id == user.id))
        if not customer and create:
            customer = Customer(user_id=user.id, name=user.name, phone=user.phone)
            db.add(customer)
            db.flush()
        return customer
    if not data.recipient_phone:
        if create:
            raise HTTPException(422, "Укажите номер клиента")
        return None
    phone = normalize_phone(data.recipient_phone)
    customer = db.scalar(select(Customer).where(Customer.phone == phone))
    if not customer and create:
        customer = Customer(phone=phone, name=data.recipient_name or "Покупатель")
        db.add(customer)
        db.flush()
    return customer


def calculate(db: Session, data: OrderInput, customer: Customer | None):
    flowers_total = Decimal(0)
    materials_total = Decimal(0)
    result = []
    need_f: dict[tuple[int, str], int] = defaultdict(int)
    need_m: dict[int, Decimal] = defaultdict(Decimal)
    for item in data.items:
        if item.kind not in ("STEMS", "READY", "CUSTOM") or item.source not in (
            "CATALOG",
            "QUIZ",
            "CONSTRUCTOR",
            "MANUAL",
        ):
            raise HTTPException(422, "Некорректный состав заказа")
        template = None
        flowers = item.flowers
        materials = list(item.materials)
        if item.kind == "READY":
            template = (
                db.get(BouquetTemplate, item.template_id) if item.template_id else None
            )
            if not template or not template.published:
                raise HTTPException(422, "Букет недоступен")
            flowers = [
                FlowerInput(variety_id=x.variety_id, stage=x.stage, quantity=x.quantity)
                for x in db.scalars(
                    select(BouquetTemplateFlower).where(
                        BouquetTemplateFlower.template_id == template.id
                    )
                )
            ]
            materials = [
                MaterialInput(material_id=x.material_id, quantity=x.quantity)
                for x in db.scalars(
                    select(BouquetTemplateMaterial).where(
                        BouquetTemplateMaterial.template_id == template.id
                    )
                )
            ]
        else:
            for id in (item.packaging_id, item.ribbon_id):
                if id and not any(m.material_id == id for m in materials):
                    mat = db.get(Material, id)
                    if not mat:
                        raise HTTPException(422, "Материал недоступен")
                    materials.append(
                        MaterialInput(material_id=id, quantity=mat.per_bouquet)
                    )
        if not flowers:
            raise HTTPException(422, "Добавьте цветы в букет")
        ff = []
        mm = []
        for f in flowers:
            v = db.get(FlowerVariety, f.variety_id)
            if not v or not v.active:
                raise HTTPException(422, "Сорт недоступен")
            need_f[(v.id, f.stage)] += f.quantity
            flowers_total += v.unit_price * f.quantity
            ff.append(
                {
                    "variety_id": v.id,
                    "stage": f.stage,
                    "quantity": f.quantity,
                    "unit_price_snapshot": v.unit_price,
                }
            )
        for m in materials:
            material = db.get(Material, m.material_id)
            if not material or not material.active:
                raise HTTPException(422, "Материал недоступен")
            need_m[material.id] += m.quantity
            materials_total += material.unit_price * m.quantity
            mm.append(
                {
                    "material_id": material.id,
                    "quantity": m.quantity,
                    "unit_price_snapshot": material.unit_price,
                }
            )
        result.append((item, template, ff, mm))
    count = (
        db.scalar(
            select(func.count(Order.id)).where(
                Order.customer_id == customer.id,
                Order.status == "COMPLETED",
                Order.is_paid.is_(True),
            )
        )
        if customer
        else 0
    )
    discount = db.scalar(
        select(LoyaltyRule.discount_percent)
        .where(LoyaltyRule.min_orders <= count)
        .order_by(LoyaltyRule.min_orders.desc())
        .limit(1)
    ) or Decimal(0)
    materials_total = materials_total.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
    discount_amount = (flowers_total * discount / 100).quantize(
        Decimal(".01"), rounding=ROUND_HALF_UP
    )
    totals = {
        "flower_total": flowers_total,
        "material_total": materials_total,
        "discount_amount": discount_amount,
        "discount_percent": discount,
        "total": flowers_total + materials_total - discount_amount,
    }
    return totals, result, need_f, need_m


def order_json(db: Session, order: Order):
    items = []
    for item in db.scalars(
        select(OrderItem).where(OrderItem.order_id == order.id).order_by(OrderItem.id)
    ):
        flowers = []
        materials = []
        for f in db.scalars(
            select(OrderItemFlower).where(OrderItemFlower.item_id == item.id)
        ):
            v = db.get(FlowerVariety, f.variety_id)
            flowers.append({**row(f), "name": v.name if v else ""})
        for m in db.scalars(
            select(OrderItemMaterial).where(OrderItemMaterial.item_id == item.id)
        ):
            material = db.get(Material, m.material_id)
            materials.append({**row(m), "name": material.name if material else ""})
        items.append({**row(item), "flowers": flowers, "materials": materials})
    customer = db.get(Customer, order.customer_id) if order.customer_id else None
    return {
        **row(order),
        "photo_url": f"/api/v1/media/orders/{order.id}" if order.photo_url else None,
        "items": items,
        "customer_name": customer.name if customer else None,
        "customer_phone": customer.phone if customer else None,
    }


@router.post("/orders/quote")
def quote(
    data: OrderInput,
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
):
    totals, _, _, _ = calculate(db, data, customer_for(db, user, data))
    return totals


@router.post("/orders", dependencies=[Depends(csrf), Depends(once)])
def create(
    data: OrderInput, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if (
        data.fulfillment == "TAXI"
        and not (data.comment or "").strip().removeprefix("Адрес доставки:").strip()
    ):
        raise HTTPException(422, "Укажите адрес для такси")
    if data.recipient_phone:
        data.recipient_phone = normalize_phone(data.recipient_phone)
    if user.role == "BUYER" and any(
        it.materials for it in data.items if it.kind != "READY"
    ):
        raise HTTPException(422, "Выберите оформление в конструкторе")
    lock_inventory(db)
    customer = customer_for(db, user, data, True)
    totals, items, need_f, need_m = calculate(db, data, customer)
    if data.expected_total is not None and data.expected_total != totals["total"]:
        raise HTTPException(409, "Стоимость изменилась. Проверьте сумму ещё раз.")
    if not data.is_preorder:
        assert_available(db, need_f, need_m)
    channel = (
        ("MESSENGER" if data.channel == "MESSENGER" else "PHONE")
        if user.role == "SELLER"
        else "WEB"
    )
    order = Order(
        customer_id=customer.id if customer else None,
        status="CREATED",
        is_paid=False,
        is_preorder=data.is_preorder,
        channel=channel,
        fulfillment=data.fulfillment,
        desired_date=data.desired_date,
        recipient_name=data.recipient_name,
        recipient_phone=data.recipient_phone,
        comment=data.comment,
        discount_percent=totals["discount_percent"],
        discount_amount=totals["discount_amount"],
        total=totals["total"],
    )
    db.add(order)
    db.flush()
    for item, template, flowers, materials in items:
        entry = OrderItem(
            order_id=order.id,
            kind=item.kind,
            source=item.source,
            template_id=template.id if template else None,
            title_snapshot=template.name
            if template
            else ("Пионы" if item.kind == "STEMS" else "Букет"),
        )
        db.add(entry)
        db.flush()
        for f in flowers:
            db.add(OrderItemFlower(item_id=entry.id, **f))
        for m in materials:
            db.add(OrderItemMaterial(item_id=entry.id, **m))
    db.commit()
    return order_json(db, order)


@router.get("/orders")
def orders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = select(Order).order_by(Order.created_at.desc(), Order.id.desc())
    if user.role != "SELLER":
        customer = db.scalar(select(Customer).where(Customer.user_id == user.id))
        if not customer:
            return []
        stmt = stmt.where(Order.customer_id == customer.id)
        stmt = stmt.where(Order.channel == "WEB")
    missing = shortages(db)
    return [
        {**order_json(db, o), "missing": missing.get(o.id, [])}
        for o in db.scalars(stmt)
    ]
