import os
import secrets
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import csrf, current_user, normalize_phone, require_seller
from .catalog import materials_json, row, templates_json, varieties_json
from .daily import (
    Cut,
    Harvest,
    check_loss,
    confirm,
    cuts,
    once,
    preorder_checks,
    shortages,
    today,
)
from .db import get_db
from .kiosk_service import (
    available_flowers,
    consume,
    held_flowers,
    held_materials,
    lock_inventory,
)
from .models import (
    BouquetTemplate,
    BouquetTemplateFlower,
    BouquetTemplateMaterial,
    Bush,
    Customer,
    CutBatch,
    FlowerVariety,
    FlowerWriteOff,
    LoyaltyRule,
    Material,
    MaterialMovement,
    Order,
    Plot,
    User,
)
from .orders import order_json
from .telegram import notify_buyer

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_seller)]
)
media_router = APIRouter(tags=["media"])


def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(422, "Проверьте значения и уникальность полей") from None


def get(db, model, id):
    obj = db.get(model, id)
    if not obj:
        raise HTTPException(404, "Запись не найдена")
    return obj


def uploaded(file: UploadFile, private=False):
    payload = file.file.read(10_000_001)
    if len(payload) > 10_000_000:
        raise HTTPException(413, "Файл слишком большой")
    try:
        image = Image.open(BytesIO(payload))
        image.verify()
        if image.format not in ("JPEG", "PNG", "WEBP"):
            raise ValueError()
    except UnidentifiedImageError, OSError, ValueError:
        raise HTTPException(422, "Выберите изображение JPEG, PNG или WebP") from None
    root = Path(os.getenv("PRIVATE_MEDIA_DIR", "/tmp/dom-pionov-media")) / (
        "private" if private else "public"
    )
    root.mkdir(parents=True, exist_ok=True)
    key = (
        secrets.token_hex(32)
        + {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}[image.format]
    )
    (root / key).write_bytes(payload)
    return key


def media_path(key, private=False):
    if (
        len(key) not in (68, 69)
        or Path(key).name != key
        or not all(c in "0123456789abcdef" for c in key[:64])
        or key[64:] not in (".jpg", ".png", ".webp")
    ):
        raise HTTPException(404, "Файл не найден")
    path = (
        Path(os.getenv("PRIVATE_MEDIA_DIR", "/tmp/dom-pionov-media"))
        / ("private" if private else "public")
        / key
    )
    if not path.is_file():
        raise HTTPException(404, "Файл не найден")
    return path


@media_router.get("/media/public/{key}")
def public_media(key: str):
    return FileResponse(media_path(key))


@media_router.get("/media/orders/{id}")
def order_media(
    id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    order = get(db, Order, id)
    customer = db.get(Customer, order.customer_id) if order.customer_id else None
    if user.role != "SELLER" and (
        order.channel != "WEB" or not customer or customer.user_id != user.id
    ):
        raise HTTPException(403, "Недостаточно прав")
    if not order.photo_url:
        raise HTTPException(404, "Фото не найдено")
    return FileResponse(media_path(order.photo_url, True))


@router.post("/photo", dependencies=[Depends(csrf), Depends(once)])
def photo(file: UploadFile = File(...)):
    key = uploaded(file)
    return {"photo_url": "/api/v1/media/public/" + key}


@router.post("/orders/{id}/photo", dependencies=[Depends(csrf), Depends(once)])
def order_photo(id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    order = get(db, Order, id)
    order.photo_url = uploaded(file, True)
    commit(db)
    return {"photo_url": f"/api/v1/media/orders/{id}"}


@router.get("/state")
def state(db: Session = Depends(get_db)):
    held = held_flowers(db)
    batches = []
    for batch in db.scalars(
        select(CutBatch).order_by(
            CutBatch.priority.desc(), CutBatch.cut_date, CutBatch.id
        )
    ):
        key = (batch.variety_id, batch.stage)
        taken = min(batch.stock, held.get(key, 0))
        held[key] = held.get(key, 0) - taken
        batches.append({**row(batch), "available": batch.stock - taken})
    customers = []
    for c in db.scalars(select(Customer).order_by(Customer.name)):
        paid = db.scalar(
            select(func.count(Order.id)).where(
                Order.customer_id == c.id,
                Order.status == "COMPLETED",
                Order.is_paid.is_(True),
            )
        )
        total = db.scalar(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.customer_id == c.id,
                Order.status == "COMPLETED",
                Order.is_paid.is_(True),
            )
        )
        discount = db.scalar(
            select(LoyaltyRule.discount_percent)
            .where(LoyaltyRule.min_orders <= paid)
            .order_by(LoyaltyRule.min_orders.desc())
            .limit(1)
        )
        customers.append(
            {
                **row(c),
                "paid_orders": paid,
                "total": total,
                "discount": discount or 0,
            }
        )
    materials_rows = materials_json(db, True)
    purchases = []
    for m in materials_rows:
        minimum = Decimal(str(m.get("min_stock") or 0))
        available = Decimal(str(m["available"]))
        if minimum and available < minimum:
            purchases.append(
                {
                    **m,
                    "need": minimum - available,
                }
            )
    return {
        "plots": [row(x) for x in db.scalars(select(Plot).order_by(Plot.id))],
        "bushes": [row(x) for x in db.scalars(select(Bush).order_by(Bush.id))],
        "varieties": varieties_json(db, True),
        "batches": batches,
        "materials": materials_rows,
        "movements": [
            row(x)
            for x in db.scalars(
                select(MaterialMovement).order_by(
                    MaterialMovement.moved_on.desc(), MaterialMovement.id.desc()
                )
            )
        ],
        "templates": templates_json(db, True),
        "customers": customers,
        "loyalty": [
            row(x)
            for x in db.scalars(select(LoyaltyRule).order_by(LoyaltyRule.min_orders))
        ],
        "purchases": purchases,
        "preorder_checks": preorder_checks(db),
    }


@router.post("/harvest", dependencies=[Depends(csrf), Depends(once)])
def harvest(data: dict[str, Any], db: Session = Depends(get_db)):
    lock_inventory(db)
    bush = get(db, Bush, data.get("bush_id"))
    if (
        data.get("stage") not in ("BUD", "OPEN")
        or type(data.get("quantity")) is not int
        or data["quantity"] <= 0
    ):
        raise HTTPException(422, "Проверьте количество и стадию")
    try:
        args = {"buds" if data["stage"] == "BUD" else "opened": data["quantity"]}
        return cuts(
            Harvest(
                cut_date=data["cut_date"],
                rows=[Cut(variety_id=bush.variety_id, bush_id=bush.id, **args)],
            ),
            db,
        )
    except ValueError, KeyError:
        raise HTTPException(422, "Проверьте дату и количество") from None


@router.post("/write-offs", dependencies=[Depends(csrf), Depends(once)])
def write_off(data: dict[str, Any], db: Session = Depends(get_db)):
    lock_inventory(db)
    try:
        qty = int(data["quantity"])
        day = date.fromisoformat(data["write_off_date"])
        reason = str(data["reason"]).strip()
        if qty <= 0 or not reason:
            raise ValueError()
    except ValueError, TypeError, KeyError:
        raise HTTPException(422, "Проверьте дату, причину и количество") from None
    if type(data["quantity"]) is not int or day > today():
        raise HTTPException(422, "Проверьте дату и количество")
    if data.get("batch_id") is not None:
        batch = get(db, CutBatch, data["batch_id"])
        if day < batch.cut_date:
            raise HTTPException(422, "Проверьте дату и количество")
        check_loss(db, batch, qty, data.get("confirmed"))
        batch.stock -= qty
        entry = FlowerWriteOff(
            batch_id=batch.id, quantity=qty, reason=reason, write_off_date=day
        )
        db.add(entry)
        commit(db)
        return row(entry)
    variety_id = data.get("variety_id")
    stage = data.get("stage")
    if type(variety_id) is not int or stage not in ("BUD", "OPEN"):
        raise HTTPException(422, "Проверьте сорт и стадию")
    batches = list(
        db.scalars(
            select(CutBatch)
            .where(
                CutBatch.variety_id == variety_id,
                CutBatch.stage == stage,
                CutBatch.stock > 0,
                CutBatch.cut_date <= day,
            )
            .order_by(CutBatch.priority.desc(), CutBatch.cut_date, CutBatch.id)
        )
    )
    if qty > sum(batch.stock for batch in batches):
        raise HTTPException(409, "Недостаточно свободного остатка")
    if (
        qty > available_flowers(db).get((variety_id, stage), 0)
        and data.get("confirmed") is not True
    ):
        raise HTTPException(
            409,
            "Будут затронуты принятые заказы. Подтвердите изменение занятого остатка.",
        )
    remaining = qty
    for batch in batches:
        take = min(batch.stock, remaining)
        if take:
            batch.stock -= take
            db.add(
                FlowerWriteOff(
                    batch_id=batch.id,
                    quantity=take,
                    reason=reason,
                    write_off_date=day,
                )
            )
            remaining -= take
        if not remaining:
            break
    commit(db)
    return {"quantity": qty}


@router.post("/movements", dependencies=[Depends(csrf), Depends(once)])
def movement(data: dict[str, Any], db: Session = Depends(get_db)):
    lock_inventory(db)
    material = get(db, Material, data.get("material_id"))
    try:
        qty = Decimal(str(data["quantity"]))
        day = date.fromisoformat(data["moved_on"])
        kind = data["operation_kind"]
        price = (
            Decimal(str(data["purchase_price"]))
            if kind == "IN" and data.get("purchase_price") is not None
            else None
        )
        if price is not None and (not price.is_finite() or price < 0):
            raise ValueError()
        if (
            day > today()
            or not qty.is_finite()
            or qty <= 0
            or qty != qty.quantize(Decimal("0.001"))
            or kind not in ("IN", "OUT")
        ):
            raise ValueError()
    except ValueError, TypeError, KeyError, ArithmeticError:
        raise HTTPException(422, "Проверьте дату и количество") from None
    if kind == "OUT" and qty > material.stock - held_materials(db).get(material.id, 0):
        raise HTTPException(409, "Недостаточно свободного остатка")
    material.stock += qty if kind == "IN" else -qty
    entry = MaterialMovement(
        material_id=material.id,
        operation_kind=kind,
        quantity=qty,
        moved_on=day,
        purchase_price=price,
        comment=data.get("comment"),
    )
    db.add(entry)
    commit(db)
    return row(entry)


TRANSITIONS = {
    "CREATED": ("CONFIRMED", "CANCELLED"),
    "CONFIRMED": ("ASSEMBLING", "CANCELLED"),
    "ASSEMBLING": ("ASSEMBLED", "CANCELLED"),
    "ASSEMBLED": ("DELIVERY_PENDING", "COMPLETED", "CANCELLED"),
    "DELIVERY_PENDING": ("COMPLETED", "CANCELLED"),
    "COMPLETED": (),
    "CANCELLED": (),
}


@router.patch("/orders/{id}", dependencies=[Depends(csrf), Depends(once)])
def patch_order(
    id: int,
    data: dict[str, Any],
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    lock_inventory(db)
    order = get(db, Order, id)
    original = order.status
    if original in ("COMPLETED", "CANCELLED"):
        raise HTTPException(409, "Заказ уже закрыт")
    new = data.get("status", order.status)
    if new != order.status and new not in TRANSITIONS[order.status]:
        raise HTTPException(422, "Недопустимый переход статуса")
    if "paid_amount" in data:
        try:
            amount = Decimal(str(data["paid_amount"]))
            if (
                not amount.is_finite()
                or amount < 0
                or amount != amount.quantize(Decimal("0.01"))
                or amount > order.total
            ):
                raise ValueError()
        except ArithmeticError, ValueError, TypeError:
            raise HTTPException(422, "Проверьте полученную сумму") from None
        if amount < order.total and original in (
            "ASSEMBLING",
            "ASSEMBLED",
            "DELIVERY_PENDING",
        ):
            raise HTTPException(409, "Сборка уже началась")
        order.paid_amount = amount
        order.is_paid = amount >= order.total
    elif "is_paid" in data:
        if not isinstance(data["is_paid"], bool):
            raise HTTPException(422, "Некорректный признак оплаты")
        if order.status in ("COMPLETED", "CANCELLED"):
            raise HTTPException(422, "Нельзя изменить оплату завершённого заказа")
        if not data["is_paid"] and original in (
            "ASSEMBLING",
            "ASSEMBLED",
            "DELIVERY_PENDING",
        ):
            raise HTTPException(409, "Сборка уже началась")
        order.is_paid = data["is_paid"]
        order.paid_amount = order.total if data["is_paid"] else Decimal(0)
    if "desired_date" in data:
        try:
            day = date.fromisoformat(data["desired_date"])
            if day < today():
                raise ValueError()
            if day != order.desired_date and order.status != "CREATED":
                raise HTTPException(409, "Дату согласуют до подтверждения")
            order.desired_date = day
        except ValueError, TypeError:
            raise HTTPException(422, "Некорректная дата") from None
    if new == "CONFIRMED" and order.status == "CREATED" and order.is_preorder:
        confirm(db, order)
    if new == "ASSEMBLING" and order.status != new:
        if not order.is_paid:
            raise HTTPException(409, "Отметьте оплату перед сборкой")
        if order.id in shortages(db):
            raise HTTPException(
                409, "Не хватает цветов для сборки с учётом ближайших заказов"
            )
        consume(db, order.id, data.get("actual"))
    if new == "COMPLETED":
        if not order.is_paid:
            raise HTTPException(409, "Отметьте оплату заказа")
        order.completed_at = datetime.now(UTC)
    changed = new != original
    order.status = new
    commit(db)
    customer = db.get(Customer, order.customer_id) if order.customer_id else None
    buyer = db.get(User, customer.user_id) if customer and customer.user_id else None
    labels = {
        "CONFIRMED": "подтверждён",
        "ASSEMBLING": "собирается",
        "ASSEMBLED": "собран",
        "DELIVERY_PENDING": "готов к выдаче",
        "COMPLETED": "выполнен",
        "CANCELLED": "отменён",
    }
    if changed and buyer and buyer.telegram_id and buyer.is_active:
        background.add_task(
            notify_buyer,
            buyer.telegram_id,
            f"Заказ № {order.id} {labels.get(new, new)}.",
        )
    return order_json(db, order)


MODELS = {
    "plots": Plot,
    "bushes": Bush,
    "varieties": FlowerVariety,
    "materials": Material,
    "templates": BouquetTemplate,
    "loyalty": LoyaltyRule,
}
WRITABLE = {
    k: {c.name for c in v.__table__.columns} - {"id"} for k, v in MODELS.items()
}
PLOT_COLORS = (
    "#b23b5d",
    "#2f7d63",
    "#3c6ea5",
    "#b1762a",
    "#7a4f9e",
    "#2f8f90",
    "#a64b33",
    "#667a2b",
)


def next_plot_color(db):
    used = {color for color in db.scalars(select(Plot.color)) if color}
    for color in PLOT_COLORS:
        if color not in used:
            return color
    return PLOT_COLORS[db.scalar(select(func.count(Plot.id))) % len(PLOT_COLORS)]


def normalize_polygon(value):
    if value in (None, [], ()):
        return None
    if not isinstance(value, list) or not 3 <= len(value) <= 200:
        raise HTTPException(422, "Отметьте на карте минимум три точки участка")
    points = []
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise HTTPException(422, "Проверьте контур участка")
        try:
            x, y = float(point[0]), float(point[1])
        except TypeError, ValueError:
            raise HTTPException(422, "Проверьте контур участка") from None
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise HTTPException(422, "Контур участка выходит за границы карты")
        points.append([round(x, 6), round(y, 6)])
    return points


def polygon_area(points):
    return (
        abs(
            sum(
                points[i][0] * points[(i + 1) % len(points)][1]
                - points[(i + 1) % len(points)][0] * points[i][1]
                for i in range(len(points))
            )
        )
        / 2
    )


def point_in_polygon(x, y, points):
    inside = False
    j = len(points) - 1
    for i, (xi, yi) in enumerate(points):
        xj, yj = points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def plot_at(db, x, y):
    try:
        x, y = float(x), float(y)
    except TypeError, ValueError:
        return None
    matches = [
        plot
        for plot in db.scalars(select(Plot))
        if plot.points and len(plot.points) >= 3 and point_in_polygon(x, y, plot.points)
    ]
    return min(matches, key=lambda plot: polygon_area(plot.points)) if matches else None


def validate_resource(db, resource, vals, obj=None):
    if resource == "plots" and "points" in vals:
        vals["points"] = normalize_polygon(vals["points"])
    if resource == "plots" and "color" in vals:
        color = vals["color"]
        if (
            not isinstance(color, str)
            or len(color) != 7
            or color[0] != "#"
            or any(c not in "0123456789abcdefABCDEF" for c in color[1:])
        ):
            raise HTTPException(422, "Проверьте цвет участка")
    if resource == "bushes":
        year = vals.get("planted_year")
        if year is not None and (
            type(year) is not int or not 1800 <= year <= today().year
        ):
            raise HTTPException(422, "Проверьте год посадки")
        if vals.get("cut_status", "NONE") not in ("NONE", "PARTIAL", "DONE"):
            raise HTTPException(422, "Проверьте состояние срезки")
        if vals.get("is_active", getattr(obj, "is_active", True)):
            try:
                x, y = [
                    Decimal(str(vals.get(k, getattr(obj, k, None))))
                    for k in ("x_norm", "y_norm")
                ]
                if not 0 <= x <= 1 or not 0 <= y <= 1:
                    raise ValueError()
            except ArithmeticError, ValueError:
                raise HTTPException(422, "Выберите точку на карте") from None
            if db.scalar(
                select(Bush.id).where(
                    Bush.id != getattr(obj, "id", 0),
                    Bush.is_active.is_(True),
                    func.abs(Bush.x_norm - x) < Decimal(".018"),
                    func.abs(Bush.y_norm - y) < Decimal(".028"),
                )
            ):
                raise HTTPException(409, "Место уже занято")
    if resource == "materials" and vals.get("category") not in (
        None,
        "PAPER",
        "FILM",
        "RIBBON",
        "OTHER",
    ):
        raise HTTPException(422, "Укажите назначение материала")
    if resource == "varieties" and vals.get("expected_on") == "":
        vals["expected_on"] = None
    for field in ("name", "kind", "unit", "color_group", "code"):
        if field in vals and (
            not isinstance(vals[field], str) or not vals[field].strip()
        ):
            raise HTTPException(422, "Заполните обязательные поля")
    if vals.get("photo_url") and not str(vals["photo_url"]).startswith(
        ("/api/v1/media/public/", "/assets/")
    ):
        raise HTTPException(422, "Загрузите фотографию")
    for field in (
        "unit_price",
        "per_bouquet",
        "stock",
        "min_stock",
        "discount_percent",
        "expected_buds",
        "expected_open",
        "min_orders",
    ):
        if field in vals:
            try:
                num = Decimal(str(vals[field]))
                if (
                    not num.is_finite()
                    or num < 0
                    or (field == "per_bouquet" and not num)
                ):
                    raise ValueError()
                if (
                    field in ("expected_buds", "expected_open", "min_orders")
                    and int(num) != num
                ):
                    raise ValueError()
            except ValueError, ArithmeticError:
                raise HTTPException(422, "Проверьте числовые поля") from None


def apply_template(db, template, data):
    if "flowers" in data and not data["flowers"]:
        raise HTTPException(422, "Добавьте цветы в состав букета")
    if (
        template.published
        and "flowers" not in data
        and not db.scalar(
            select(BouquetTemplateFlower.id).where(
                BouquetTemplateFlower.template_id == template.id
            )
        )
    ):
        raise HTTPException(422, "Пустой букет нельзя опубликовать")
    if "flowers" in data:
        for x in db.scalars(
            select(BouquetTemplateFlower).where(
                BouquetTemplateFlower.template_id == template.id
            )
        ).all():
            db.delete(x)
        db.flush()
        for x in data["flowers"]:
            if (
                type(x["quantity"]) is not int
                or x["quantity"] <= 0
                or x["stage"] not in ("BUD", "OPEN")
            ):
                raise HTTPException(422, "Некорректный состав букета")
            db.add(
                BouquetTemplateFlower(
                    template_id=template.id,
                    variety_id=x["variety_id"],
                    stage=x["stage"],
                    quantity=x["quantity"],
                )
            )
    if "materials" in data:
        for x in db.scalars(
            select(BouquetTemplateMaterial).where(
                BouquetTemplateMaterial.template_id == template.id
            )
        ).all():
            db.delete(x)
        db.flush()
        for x in data["materials"]:
            if Decimal(str(x["quantity"])) <= 0:
                raise HTTPException(422, "Некорректный состав букета")
            db.add(
                BouquetTemplateMaterial(
                    template_id=template.id,
                    material_id=x["material_id"],
                    quantity=x["quantity"],
                )
            )


@router.post("/{resource}", dependencies=[Depends(csrf), Depends(once)])
def add(resource: str, data: dict[str, Any], db: Session = Depends(get_db)):
    model = MODELS.get(resource)
    if not model:
        raise HTTPException(404, "Раздел не найден")
    lock_inventory(db)
    vals = {k: v for k, v in data.items() if k in WRITABLE[resource]}
    if resource == "plots":
        vals["color"] = next_plot_color(db)
    if resource in ("plots", "bushes", "varieties", "materials") and not vals.get(
        "code"
    ):
        prefix = {"bushes": "К", "materials": "М", "plots": "У", "varieties": "С"}[
            resource
        ]
        num = (db.scalar(select(func.max(model.id))) or 0) + 1
        while db.scalar(select(model.id).where(model.code == f"{prefix}{num:03}")):
            num += 1
        vals["code"] = f"{prefix}{num:03}"
    validate_resource(db, resource, vals)
    if resource == "bushes" and vals.get("is_active", True):
        plot = plot_at(db, vals.get("x_norm"), vals.get("y_norm"))
        if plot:
            vals["plot_id"] = plot.id
    try:
        obj = model(**vals)
        db.add(obj)
        db.flush()
        if resource == "templates":
            apply_template(db, obj, data)
        commit(db)
        return row(obj)
    except TypeError, ValueError, KeyError, ArithmeticError, IntegrityError:
        db.rollback()
        raise HTTPException(422, "Проверьте заполнение полей") from None


@router.patch("/{resource}/{id}", dependencies=[Depends(csrf), Depends(once)])
def patch(resource: str, id: int, data: dict[str, Any], db: Session = Depends(get_db)):
    model = MODELS.get(resource)
    if not model:
        raise HTTPException(404, "Раздел не найден")
    lock_inventory(db)
    obj = get(db, model, id)
    validate_resource(db, resource, data, obj)
    if resource == "materials" and "stock" in data:
        raise HTTPException(422, "Изменяйте остаток через движение материалов")
    try:
        for k, v in data.items():
            if k in WRITABLE[resource]:
                setattr(obj, k, v)
        if resource == "bushes" and obj.is_active:
            plot = plot_at(
                db,
                data.get("x_norm", obj.x_norm),
                data.get("y_norm", obj.y_norm),
            )
            if plot:
                obj.plot_id = plot.id
        if resource == "templates":
            apply_template(db, obj, data)
        commit(db)
        return row(obj)
    except TypeError, ValueError, KeyError, ArithmeticError, IntegrityError:
        db.rollback()
        raise HTTPException(422, "Проверьте заполнение полей") from None


@router.delete("/loyalty/{id}", dependencies=[Depends(csrf), Depends(once)])
def delete_loyalty(id: int, db: Session = Depends(get_db)):
    db.delete(get(db, LoyaltyRule, id))
    commit(db)
    return {"ok": True}


@router.delete("/plots/{id}", dependencies=[Depends(csrf), Depends(once)])
def delete_plot(id: int, db: Session = Depends(get_db)):
    plot = get(db, Plot, id)
    if db.scalar(select(Bush.id).where(Bush.plot_id == id).limit(1)):
        raise HTTPException(
            409, "В участке есть кусты. Сначала перенесите их в другой участок"
        )
    db.delete(plot)
    commit(db)
    return {"ok": True}


@router.patch("/batches/{id}/edit", dependencies=[Depends(csrf), Depends(once)])
def update_batch(id: int, data: dict[str, Any], db: Session = Depends(get_db)):
    batch = get(db, CutBatch, id)
    if "expires_on" in data:
        try:
            day = date.fromisoformat(data["expires_on"]) if data["expires_on"] else None
        except TypeError, ValueError:
            raise HTTPException(422, "Проверьте срок хранения") from None
        if day is not None and day < batch.cut_date:
            raise HTTPException(422, "Срок не может быть раньше срезки")
        batch.expires_on = day
    if "priority" in data:
        if not isinstance(data["priority"], bool):
            raise HTTPException(422, "Проверьте приоритет")
        batch.priority = data["priority"]
    commit(db)
    return row(batch)


@router.post("/customers/new", dependencies=[Depends(csrf), Depends(once)])
def add_customer(data: dict[str, Any], db: Session = Depends(get_db)):
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 200:
        raise HTTPException(422, "Укажите имя")
    phone = normalize_phone(str(data.get("phone") or ""))
    if db.scalar(select(Customer).where(Customer.phone == phone)):
        raise HTTPException(409, "Клиент с таким телефоном уже есть")
    user = db.scalar(select(User).where(User.phone == phone))
    customer = Customer(
        name=name,
        phone=phone,
        user_id=user.id if user else None,
    )
    db.add(customer)
    try:
        commit(db)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Клиент с таким телефоном уже есть") from None
    return row(customer)


@router.patch("/customers/{id}/edit", dependencies=[Depends(csrf), Depends(once)])
def edit_customer(id: int, data: dict[str, Any], db: Session = Depends(get_db)):
    customer = get(db, Customer, id)
    name = str(data.get("name") or customer.name).strip()
    if not name or len(name) > 200:
        raise HTTPException(422, "Укажите имя")
    phone = normalize_phone(str(data.get("phone") or customer.phone))
    other = db.scalar(
        select(Customer).where(Customer.phone == phone, Customer.id != customer.id)
    )
    if other:
        raise HTTPException(409, "Клиент с таким телефоном уже есть")
    customer.name = name
    customer.phone = phone
    if customer.user_id:
        user = db.get(User, customer.user_id)
        if user:
            user.name = name
            user.phone = phone
    try:
        commit(db)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Клиент с таким телефоном уже есть") from None
    return row(customer)
