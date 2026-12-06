import hashlib
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .events import dispatch, order_event, seller_event
from .inventory_lock import lock_inventory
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
    SalesReturn,
    Setting,
    User,
    Variety,
)
from .rules import configured_discount, discount_percent, material_quantity, next_status
from .schemas import CheckoutInput

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def paid_total(db: Session, order_id: int) -> Decimal:
    payments = db.scalars(select(Payment).where(Payment.order_id == order_id)).all()
    return sum(
        (p.amount if p.kind == "PAYMENT" else -p.amount for p in payments), Decimal(0)
    )


def resolve_material_quantity(
    db: Session,
    kind: str,
    stems: int,
    unit_id: int | None = None,
    legacy_norm_allowed: bool = False,
) -> Decimal:
    """Resolve material consumption per bouquet from DB norms or default TЗ rules."""
    norm = db.scalar(
        select(MaterialNorm)
        .where(
            MaterialNorm.kind == kind,
            MaterialNorm.active.is_(True),
            MaterialNorm.unit_id == unit_id,
            MaterialNorm.min_stems <= stems,
            MaterialNorm.max_stems.is_(None) | (MaterialNorm.max_stems >= stems),
        )
        .order_by(MaterialNorm.min_stems.desc())
    )
    if norm:
        return norm.quantity + norm.increment_per_ten * max(0, (stems - 40 + 9) // 10)
    inactive = db.scalar(
        select(MaterialNorm.id)
        .where(
            MaterialNorm.kind == kind,
            MaterialNorm.active.is_(False),
            MaterialNorm.unit_id == unit_id,
            MaterialNorm.min_stems <= stems,
            MaterialNorm.max_stems.is_(None) | (MaterialNorm.max_stems >= stems),
        )
        .limit(1)
    )
    if inactive:
        raise HTTPException(409, "Норма расхода отключена")
    if unit_id is not None and legacy_norm_allowed:
        return resolve_material_quantity(db, kind, stems)
    if unit_id is not None:
        raise HTTPException(409, "Не настроена норма расхода для единицы материала")
    return material_quantity(kind, stems)


def calculate(
    db: Session,
    data: CheckoutInput,
    user: User | None,
    customer_override: Customer | None = None,
) -> dict:
    customer = customer_override or (
        db.scalar(select(Customer).where(Customer.user_id == user.id)) if user else None
    )
    # A qualifying prior purchase is completed, still has goods after product
    # returns, and its remaining collectible total is fully paid (including taxi).
    net_paid = (
        select(
            func.coalesce(
                func.sum(
                    case(
                        (Payment.kind == "PAYMENT", Payment.amount),
                        (Payment.kind == "REFUND", -Payment.amount),
                        else_=0,
                    )
                ),
                0,
            )
        )
        .where(Payment.order_id == Order.id)
        .correlate(Order)
        .scalar_subquery()
    )
    goods_returned = (
        select(func.coalesce(func.sum(SalesReturn.amount), 0))
        .where(SalesReturn.order_id == Order.id)
        .correlate(Order)
        .scalar_subquery()
    )
    completed = (
        (
            db.scalar(
                select(func.count(Order.id)).where(
                    Order.customer_id == customer.id,
                    Order.status == "COMPLETED",
                    Order.goods_total - goods_returned > 0,
                    net_paid > 0,
                    net_paid >= Order.total - goods_returned,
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
            quantity = resolve_material_quantity(
                db, material.kind, stems, material.unit_id, material.legacy_norm_allowed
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


def verify_availability(db: Session, data: CheckoutInput, resolved: list) -> None:
    """Validate desired_date, flower stocks/forecasts, and materials before quote."""
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    if data.desired_date < today:
        raise HTTPException(422, "Дата заказа уже прошла")
    flower_needed: dict[tuple[int, str], int] = {}
    material_needed: dict[int, Decimal] = {}
    for _, entries, mats in resolved:
        for f, variety in entries:
            key = (variety.id, f.stage)
            flower_needed[key] = flower_needed.get(key, 0) + f.quantity
        for material, quantity in mats:
            material_needed[material.id] = (
                material_needed.get(material.id, Decimal(0)) + quantity
            )
    settings = db.get(Setting, 1)
    preorders_enabled = not settings or settings.preorders_enabled
    for (variety_id, stage), needed in flower_needed.items():
        stock = int(
            db.scalar(
                select(
                    func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
                ).where(
                    CutBatch.variety_id == variety_id,
                    CutBatch.stage == stage,
                    CutBatch.cut_date <= data.desired_date,
                )
            )
            or 0
        )
        left = max(0, needed - stock)
        if left and data.desired_date > today and preorders_enabled:
            forecast = int(
                db.scalar(
                    select(
                        func.coalesce(
                            func.sum(
                                HarvestForecast.quantity - HarvestForecast.reserved
                            ),
                            0,
                        )
                    ).where(
                        HarvestForecast.variety_id == variety_id,
                        HarvestForecast.stage == stage,
                        HarvestForecast.start_date <= data.desired_date,
                        HarvestForecast.end_date >= data.desired_date,
                    )
                )
                or 0
            )
            left = max(0, left - forecast)
        if left:
            raise HTTPException(409, "Недостаточно доступных цветов")
    for mat_id, needed_qty in material_needed.items():
        mat = db.get(Material, mat_id)
        if mat is None:
            raise HTTPException(409, "Материал недоступен")
        if mat.stock - mat.reserved < needed_qty:
            raise HTTPException(409, "Недостаточно материалов")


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
    lock_inventory(db)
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
        preordered=False,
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
            or (
                recommendation.user_id is not None and recommendation.user_id != user.id
            )
            or recommendation.order_id is not None
        ):
            raise HTTPException(409, "Подбор недоступен")
        recommendation.order_id = order.id
    allocate_composition(db, data, quote, order)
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


def allocate_composition(
    db: Session, data: CheckoutInput, quote: dict, order: Order
) -> None:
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
            decoration_total=money(
                sum((mat.sale_price * amount for mat, amount in mats), Decimal(0))
            ),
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
                    order.preordered = True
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
        if mat is None:
            raise HTTPException(409, "Материал недоступен")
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


def transition(
    db: Session,
    order: Order,
    target: str,
    actor: User,
    reason: str | None = None,
    has_photo: bool = False,
) -> Order:
    lock_inventory(db)
    locked_order = db.scalar(
        select(Order)
        .where(Order.id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if locked_order is None:
        raise HTTPException(404, "Заказ не найден")
    order = locked_order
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
                if batch is None:
                    raise HTTPException(409, "Партия не найдена")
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
                if forecast is None:
                    raise HTTPException(409, "Прогноз не найден")
                forecast.reserved -= r.quantity
            r.active = False
        for reservation in db.scalars(
            select(MaterialReservation)
            .where(
                MaterialReservation.order_id == order.id,
                MaterialReservation.active.is_(True),
            )
            .order_by(MaterialReservation.material_id)
        ).all():
            mat = db.scalar(
                select(Material)
                .where(Material.id == reservation.material_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if mat is None:
                raise HTTPException(409, "Материал недоступен")
            mat.reserved -= reservation.quantity
            if target == "ASSEMBLING":
                mat.stock -= reservation.quantity
                db.add(
                    Movement(
                        material_id=mat.id,
                        order_id=order.id,
                        actor_id=actor.id,
                        kind="ASSEMBLY",
                        quantity=-reservation.quantity,
                        unit_cost=mat.unit_cost,
                    )
                )
            reservation.active = False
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


def replace_composition(
    db: Session, order_id: int, data: CheckoutInput, actor: User, key: str
) -> Order:
    lock_inventory(db)
    from .models import OrderChange
    from .quote_token import verify_quote

    if data.edit_order_id != order_id or not data.quote_token:
        raise HTTPException(422, "Подтвердите расчёт изменения заказа")
    order = db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not order:
        raise HTTPException(404, "Заказ не найден")
    digest = hashlib.sha256(
        data.model_dump_json(exclude={"quote_token", "customer_id"}).encode()
    ).hexdigest()
    previous = db.scalar(
        select(OrderChange).where(
            OrderChange.order_id == order_id, OrderChange.idempotency_key == key
        )
    )
    if previous:
        if previous.request_hash != digest:
            raise HTTPException(409, "Ключ уже использован")
        return order
    if order.status not in {"NEW", "AWAITING_PREPAYMENT", "CONFIRMED"}:
        raise HTTPException(409, "Состав можно изменить только до сборки")
    if data.desired_date < datetime.now(ZoneInfo("Asia/Irkutsk")).date():
        raise HTTPException(422, "Дата заказа уже прошла")
    customer = db.get(Customer, order.customer_id)
    if not customer:
        raise HTTPException(409, "Покупатель не найден")
    ids = sorted({flower.variety_id for item in data.items for flower in item.flowers})
    db.scalars(
        select(Variety)
        .where(Variety.id.in_(ids))
        .order_by(Variety.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    quote = calculate(db, data, actor, customer)
    payload = data.model_dump(mode="json", exclude={"quote_token", "customer_id"})
    summary = {k: v for k, v in quote.items() if k != "resolved"}
    if not verify_quote(data.quote_token, payload, summary, -customer.id):
        raise HTTPException(409, "Цена изменилась, подтвердите новый расчёт")
    paid = paid_total(db, order.id)
    if quote["total"] < paid:
        raise HTTPException(409, "Сначала оформите возврат излишне полученной суммы")
    old_mats = db.scalars(
        select(MaterialReservation)
        .where(
            MaterialReservation.order_id == order.id,
            MaterialReservation.active.is_(True),
        )
        .order_by(MaterialReservation.material_id)
    ).all()
    mat_ids = sorted(
        {r.material_id for r in old_mats}
        | {m.id for _, _, mats in quote["resolved"] for m, _ in mats}
    )
    db.scalars(
        select(Material)
        .where(Material.id.in_(mat_ids))
        .order_by(Material.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    for reservation in old_mats:
        mat = db.get(Material, reservation.material_id)
        if not mat:
            raise HTTPException(409, "Материал не найден")
        mat.reserved -= reservation.quantity
        reservation.active = False
    old_flowers = db.scalars(
        select(FlowerReservation)
        .where(
            FlowerReservation.order_id == order.id, FlowerReservation.active.is_(True)
        )
        .order_by(FlowerReservation.batch_id, FlowerReservation.id)
    ).all()
    for flower_reservation in old_flowers:
        if flower_reservation.batch_id is not None:
            batch = db.scalar(
                select(CutBatch)
                .where(CutBatch.id == flower_reservation.batch_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if not batch:
                raise HTTPException(409, "Партия не найдена")
            batch.reserved -= flower_reservation.quantity
        else:
            forecast = db.scalar(
                select(HarvestForecast)
                .where(HarvestForecast.id == flower_reservation.forecast_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if not forecast:
                raise HTTPException(409, "Прогноз не найден")
            forecast.reserved -= flower_reservation.quantity
        flower_reservation.active = False
    for old_item in db.scalars(
        select(OrderItem).where(
            OrderItem.order_id == order.id, OrderItem.active.is_(True)
        )
    ).all():
        old_item.active = False
    for field in (
        "flower_total",
        "discount_percent",
        "discount_amount",
        "goods_total",
        "total",
        "prepayment_required",
    ):
        setattr(order, field, quote[field])
    for field in (
        "fulfillment",
        "desired_date",
        "recipient_name",
        "recipient_phone",
        "address",
        "comment",
    ):
        setattr(order, field, getattr(data, field))
    order.resource_status = "ALLOCATED"
    order.status = (
        "CONFIRMED" if paid >= order.prepayment_required else "AWAITING_PREPAYMENT"
    )
    db.flush()
    allocate_composition(db, data, quote, order)
    db.add(
        OrderChange(
            order_id=order.id,
            idempotency_key=key,
            request_hash=digest,
            actor_id=actor.id,
        )
    )
    db.add(
        OrderHistory(
            order_id=order.id,
            status=order.status,
            actor_id=actor.id,
            reason="Изменён состав заказа",
        )
    )
    db.commit()
    db.refresh(order)
    return order
