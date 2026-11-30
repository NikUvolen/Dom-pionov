import hashlib
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .events import dispatch, order_event, seller_event
from .models import (
    BouquetTemplate,
    BouquetTemplateFlower,
    Customer,
    CutBatch,
    FlowerReservation,
    HarvestForecast,
    LoyaltyRule,
    Material,
    MaterialNorm,
    MaterialReservation,
    Movement,
    Order,
    OrderFlower,
    OrderHistory,
    OrderItem,
    Payment,
    Recommendation,
    Setting,
    User,
    Variety,
)
from .rules import configured_discount, discount_percent, next_status
from .schemas import CheckoutInput

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def paid_total(db: Session, order_id: int) -> Decimal:
    payments = db.scalars(select(Payment).where(Payment.order_id == order_id)).all()
    return sum(
        (p.amount if p.kind == "PAYMENT" else -p.amount for p in payments), Decimal(0)
    )


def calculate(
    db: Session,
    data: CheckoutInput,
    user: User,
    customer_override: Customer | None = None,
) -> dict:
    customer = customer_override or db.scalar(
        select(Customer).where(Customer.user_id == user.id)
    )
    completed = (
        (
            db.scalar(
                select(func.count(Order.id)).where(
                    Order.customer_id == customer.id, Order.status == "COMPLETED"
                )
            )
            or 0
        )
        if customer
        else 0
    )
    loyalty = db.scalars(select(LoyaltyRule).order_by(LoyaltyRule.threshold)).all()
    verified = bool(customer and customer.phone_verified)
    percent = (
        configured_discount(
            completed, verified, [(r.threshold, r.percent) for r in loyalty]
        )
        if loyalty
        else discount_percent(completed, verified)
    )
    flowers_total = Decimal(0)
    decoration = Decimal(0)
    resolved = []
    for item in data.items:
        if item.kind == "READY":
            template = (
                db.get(BouquetTemplate, item.template_id) if item.template_id else None
            )
            if not template or not template.active:
                raise HTTPException(409, "Букет недоступен")
            components = db.scalars(
                select(BouquetTemplateFlower).where(
                    BouquetTemplateFlower.template_id == template.id
                )
            ).all()
            wanted = sorted((f.variety_id, f.stage, f.quantity) for f in item.flowers)
            actual = sorted((f.variety_id, f.stage, f.quantity) for f in components)
            if wanted != actual:
                raise HTTPException(409, "Состав готового букета изменился")
        entries = []
        for f in item.flowers:
            variety = db.get(Variety, f.variety_id)
            if not variety or not variety.active:
                raise HTTPException(409, "Сорт недоступен")
            flowers_total += variety.price * f.quantity
            entries.append((f, variety))
        mats = []
        for mid, expected in (
            (item.packaging_id, {"FILM", "PAPER"}),
            (item.ribbon_id, {"RIBBON"}),
        ):
            if mid is None:
                continue
            material = db.get(Material, mid)
            if not material or not material.active or material.kind not in expected:
                raise HTTPException(409, "Оформление недоступно")
            stems = sum(f.quantity for f in item.flowers)
            norm = db.scalar(
                select(MaterialNorm)
                .where(
                    MaterialNorm.kind == material.kind,
                    MaterialNorm.min_stems <= stems,
                    (
                        MaterialNorm.max_stems.is_(None)
                        | (MaterialNorm.max_stems >= stems)
                    ),
                )
                .order_by(MaterialNorm.min_stems.desc())
            )
            if not norm:
                raise HTTPException(409, "Не настроена норма расхода материала")
            quantity = norm.quantity + norm.increment_per_ten * max(
                0, (stems - 40 + 9) // 10
            )
            decoration += material.sale_price * quantity
            mats.append((material, quantity))
        resolved.append((item, entries, mats))
    flowers_total = money(flowers_total)
    discount = money(flowers_total * percent / 100)
    decoration = money(decoration)
    total = flowers_total - discount + decoration
    settings = db.get(Setting, 1)
    prepayment = settings.prepayment_percent if settings else Decimal(30)
    required = (
        money(total * prepayment / 100)
        if any(i.kind != "STEMS" for i in data.items)
        else Decimal(0)
    )
    return {
        "flower_total": flowers_total,
        "discount_percent": percent,
        "discount_amount": discount,
        "decoration_total": decoration,
        "goods_total": total,
        "taxi_total": Decimal(0),
        "total": total,
        "prepayment_required": required,
        "resolved": resolved,
    }


def create_order(
    db: Session,
    data: CheckoutInput,
    user: User,
    key: str,
    customer_override: Customer | None = None,
    channel: str = "WEB",
    commit: bool = True,
    quote_token: str | None = None,
) -> Order:
    digest = hashlib.sha256(
        (
            data.model_dump_json(exclude={"quote_token", "customer_id"}) + ":" + channel
        ).encode()
    ).hexdigest()
    # Serialise duplicate requests for this account even before an order row exists.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    customer = customer_override or db.scalar(
        select(Customer).where(Customer.user_id == user.id)
    )
    if not customer:
        if db.scalar(select(Customer).where(Customer.phone == user.phone)):
            raise HTTPException(
                403, "Подтвердите телефон у продавца для оформления заказа"
            )
        customer = Customer(
            phone=user.phone,
            name=user.name,
            user_id=user.id,
            phone_verified=user.phone_verified,
        )
        db.add(customer)
        db.flush()
    existing = db.scalar(
        select(Order).where(
            Order.customer_id == customer.id, Order.idempotency_key == key
        )
    )
    if existing:
        if existing.request_hash != digest:
            raise HTTPException(409, "Ключ уже использован для другого заказа")
        return existing
    if data.desired_date < datetime.now(ZoneInfo("Asia/Irkutsk")).date():
        raise HTTPException(422, "Дата заказа уже прошла")
    if quote_token:
        variety_ids = sorted(
            {flower.variety_id for item in data.items for flower in item.flowers}
        )
        db.scalars(
            select(Variety)
            .where(Variety.id.in_(variety_ids))
            .order_by(Variety.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    quote = calculate(db, data, user, customer)
    if quote_token:
        from .quote_token import verify_quote

        payload = data.model_dump(mode="json", exclude={"quote_token", "customer_id"})
        summary = {key: value for key, value in quote.items() if key != "resolved"}
        subject = -customer.id if customer_override else user.id
        if not verify_quote(quote_token, payload, summary, subject):
            raise HTTPException(409, "Цена изменилась, подтвердите новый расчёт")
    # Lock material rows before writing foreign keys: concurrent FK key-share
    # locks otherwise deadlock when both transactions upgrade to UPDATE.
    material_ids = sorted(
        {material.id for _, _, mats in quote["resolved"] for material, _ in mats}
    )
    if material_ids:
        db.scalars(
            select(Material)
            .where(Material.id.in_(material_ids))
            .order_by(Material.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    order = Order(
        customer_id=customer.id,
        idempotency_key=key,
        request_hash=digest,
        status="AWAITING_PREPAYMENT" if quote["prepayment_required"] else "CONFIRMED",
        resource_status="ALLOCATED",
        channel=channel,
        fulfillment=data.fulfillment,
        desired_date=data.desired_date,
        recipient_name=data.recipient_name,
        recipient_phone=data.recipient_phone,
        address=data.address,
        comment=data.comment,
        **{
            k: quote[k]
            for k in (
                "flower_total",
                "discount_percent",
                "discount_amount",
                "goods_total",
                "total",
                "prepayment_required",
            )
        },
    )
    db.add(order)
    db.flush()
    if data.recommendation_id is not None:
        recommendation = db.scalar(
            select(Recommendation)
            .where(Recommendation.id == data.recommendation_id)
            .with_for_update()
        )
        if (
            not recommendation
            or recommendation.user_id != user.id
            or recommendation.order_id is not None
        ):
            raise HTTPException(409, "Подбор недоступен")
        recommendation.order_id = order.id
    # Global stable ordering prevents deadlocks across mixed compositions.
    requirements = []
    mat_requirements = []
    for item, entries, mats in quote["resolved"]:
        oi = OrderItem(
            order_id=order.id,
            kind=item.kind,
            source=item.source,
            packaging_id=item.packaging_id,
            ribbon_id=item.ribbon_id,
        )
        db.add(oi)
        db.flush()
        for f, v in entries:
            of = OrderFlower(
                item_id=oi.id,
                variety_id=v.id,
                stage=f.stage,
                quantity=f.quantity,
                unit_price=v.price,
            )
            db.add(of)
            db.flush()
            requirements.append((v.id, f.stage, f.quantity, of.id))
        for mat, quantity in mats:
            mat_requirements.append((mat.id, quantity, oi.id))
    for variety_id, stage, quantity, flower_id in sorted(requirements):
        left = quantity
        batches = db.scalars(
            select(CutBatch)
            .where(
                CutBatch.variety_id == variety_id,
                CutBatch.stage == stage,
                CutBatch.cut_date <= data.desired_date,
            )
            .order_by(CutBatch.cut_date, CutBatch.id)
            .with_for_update()
        ).all()
        for batch in batches:
            use = min(left, batch.stock - batch.reserved)
            if use:
                batch.reserved += use
                left -= use
                db.add(
                    FlowerReservation(
                        order_id=order.id,
                        flower_id=flower_id,
                        batch_id=batch.id,
                        quantity=use,
                    )
                )
            if not left:
                break
        settings = db.get(Setting, 1)
        if (
            left
            and data.desired_date > datetime.now(ZoneInfo("Asia/Irkutsk")).date()
            and (not settings or settings.preorders_enabled)
        ):
            forecasts = db.scalars(
                select(HarvestForecast)
                .where(
                    HarvestForecast.variety_id == variety_id,
                    HarvestForecast.stage == stage,
                    HarvestForecast.start_date <= data.desired_date,
                    HarvestForecast.end_date >= data.desired_date,
                )
                .order_by(HarvestForecast.id)
                .with_for_update()
            ).all()
            for forecast in forecasts:
                use = min(left, forecast.quantity - forecast.reserved)
                if use:
                    forecast.reserved += use
                    left -= use
                    db.add(
                        FlowerReservation(
                            order_id=order.id,
                            flower_id=flower_id,
                            forecast_id=forecast.id,
                            quantity=use,
                        )
                    )
                    order.resource_status = "FORECAST_RESERVED"
                if not left:
                    break
        if left:
            raise HTTPException(409, "Недостаточно доступных цветов")
    for mat_id, quantity, item_id in sorted(mat_requirements):
        mat = db.scalar(
            select(Material)
            .where(Material.id == mat_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if mat.stock - mat.reserved < quantity:
            raise HTTPException(409, "Недостаточно материалов")
        mat.reserved += quantity
        db.add(
            MaterialReservation(
                order_id=order.id,
                item_id=item_id,
                material_id=mat_id,
                quantity=quantity,
            )
        )
    db.add(OrderHistory(order_id=order.id, status=order.status, actor_id=user.id))
    event_id = order_event(
        db, order, f"order:{order.id}:created", f"Создан заказ №{order.id}"
    )
    seller_event_id = seller_event(
        db,
        event_key=f"order:{order.id}:seller-created",
        text=f"Новый заказ №{order.id}",
    )
    if commit:
        db.commit()
        dispatch(event_id)
        dispatch(seller_event_id)
        db.refresh(order)
    else:
        db.flush()
    return order


def transition(
    db: Session,
    order: Order,
    target: str,
    actor: User,
    reason: str | None = None,
    has_photo: bool = False,
) -> Order:
    order = db.scalar(
        select(Order)
        .where(Order.id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    try:
        next_status(
            order.status,
            target,
            paid=paid_total(db, order.id),
            required=order.prepayment_required,
            allocated=order.resource_status == "ALLOCATED",
            has_photo=has_photo,
            total=order.total,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if (
        target == "COMPLETED"
        and order.fulfillment == "TAXI"
        and order.status != "IN_DELIVERY"
    ):
        raise HTTPException(409, "Заказ такси ещё не передан в доставку")
    if target in {"ASSEMBLING", "CANCELLED"} and order.status in {
        "NEW",
        "AWAITING_PREPAYMENT",
        "CONFIRMED",
    }:
        material_ids = db.scalars(
            select(MaterialReservation.material_id)
            .where(
                MaterialReservation.order_id == order.id,
                MaterialReservation.active.is_(True),
            )
            .order_by(MaterialReservation.material_id)
        ).all()
        if material_ids:
            db.scalars(
                select(Material)
                .where(Material.id.in_(material_ids))
                .order_by(Material.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            ).all()
        reservations = db.scalars(
            select(FlowerReservation)
            .where(
                FlowerReservation.order_id == order.id,
                FlowerReservation.active.is_(True),
            )
            .order_by(FlowerReservation.batch_id, FlowerReservation.id)
        ).all()
        for r in reservations:
            if r.batch_id:
                batch = db.scalar(
                    select(CutBatch)
                    .where(CutBatch.id == r.batch_id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                batch.reserved -= r.quantity
                if target == "ASSEMBLING":
                    batch.stock -= r.quantity
                    db.add(
                        Movement(
                            batch_id=batch.id,
                            order_id=order.id,
                            actor_id=actor.id,
                            kind="ASSEMBLY",
                            quantity=-r.quantity,
                        )
                    )
            else:
                forecast = db.scalar(
                    select(HarvestForecast)
                    .where(HarvestForecast.id == r.forecast_id)
                    .with_for_update()
                )
                forecast.reserved -= r.quantity
            r.active = False
        for r in db.scalars(
            select(MaterialReservation)
            .where(
                MaterialReservation.order_id == order.id,
                MaterialReservation.active.is_(True),
            )
            .order_by(MaterialReservation.material_id)
        ).all():
            mat = db.scalar(
                select(Material)
                .where(Material.id == r.material_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            mat.reserved -= r.quantity
            if target == "ASSEMBLING":
                mat.stock -= r.quantity
                db.add(
                    Movement(
                        material_id=mat.id,
                        order_id=order.id,
                        actor_id=actor.id,
                        kind="ASSEMBLY",
                        quantity=-r.quantity,
                        unit_cost=mat.unit_cost,
                    )
                )
            r.active = False
    order.status = target
    if target == "COMPLETED":
        order.completed_at = datetime.now(UTC)
    history = OrderHistory(
        order_id=order.id, status=target, actor_id=actor.id, reason=reason
    )
    db.add(history)
    db.flush()
    event_id = order_event(
        db,
        order,
        f"order:{order.id}:status:{history.id}",
        f"Статус заказа №{order.id}: {target}",
    )
    db.commit()
    dispatch(event_id)
    db.refresh(order)
    return order
