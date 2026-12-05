from fastapi import HTTPException
from sqlalchemy import select, true
from sqlalchemy.orm import Session

from .inventory_lock import lock_inventory
from .models import (
    Bush,
    Color,
    CutBatch,
    HarvestForecast,
    Material,
    MaterialKind,
    MaterialNorm,
    MeasurementUnit,
    Movement,
    Plot,
    User,
    Variety,
)
from .schemas import (
    BatchInput,
    BushInput,
    ForecastInput,
    LossInput,
    MaterialInput,
    PlotInput,
    ReceiptInput,
    VarietyInput,
)

_NEW_FIELDS = {
    Material: {"kind_id", "color_id", "unit_id"},
    MaterialNorm: {"kind_id"},
}


def obj(value):
    hidden = _NEW_FIELDS.get(type(value), set())
    result = {
        column.key: getattr(value, column.key)
        for column in value.__table__.columns
        if column.key not in hidden
    }
    if isinstance(value, Variety):
        result.update(
            nameRu=value.name_ru or value.name,
            originalName=value.original_name,
            visualProfileId=value.visual_profile_id,
            visualProfile=value.visual_profile,
        )
    return result


def get_or_404(db, model, id):
    row = db.get(model, id)
    if not row:
        raise HTTPException(404, "Запись не найдена")
    return row


def varieties(db: Session):
    return [obj(v) for v in db.scalars(select(Variety).order_by(Variety.id)).all()]


def validate_visual_pair(profile_id, profile):
    if (profile_id is None) != (profile is None) or (
        profile is not None and profile_id != profile.get("id")
    ):
        raise HTTPException(422, "Идентификатор профиля и профиль должны совпадать")


def add_variety(data: VarietyInput, db: Session):
    values = data.model_dump()
    validate_visual_pair(values["visual_profile_id"], values["visual_profile"])
    values["name_ru"] = values["name_ru"] or values["name"]
    values["name"] = values["name_ru"]
    value = Variety(**values)
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


def change_variety(id: int, data: VarietyInput, db: Session):
    value = get_or_404(db, Variety, id)
    values = data.model_dump()
    for key in (
        "name_ru",
        "original_name",
        "visual_profile_id",
        "visual_profile",
        "shade",
        "flower_form",
        "fragrance_intensity",
        "fragrance_description",
        "bud_diameter_min_cm",
        "bud_diameter_max_cm",
        "bloom_diameter_min_cm",
        "bloom_diameter_max_cm",
        "stem_length_min_cm",
        "stem_length_max_cm",
    ):
        if key not in data.model_fields_set:
            values.pop(key)
    validate_visual_pair(
        values.get("visual_profile_id", value.visual_profile_id),
        values.get("visual_profile", value.visual_profile),
    )
    values["name_ru"] = values.get("name_ru") or values["name"]
    values["name"] = values["name_ru"]
    for key, val in values.items():
        setattr(value, key, val)
    db.commit()
    return obj(value)


def plots(db: Session):
    return [obj(v) for v in db.scalars(select(Plot)).all()]


def add_plot(data: PlotInput, db: Session):
    value = Plot(**data.model_dump())
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


def bushes(db: Session, plot_id=None, variety_id=None, active=None):
    stmt = select(Bush)
    if plot_id is not None:
        stmt = stmt.where(Bush.plot_id == plot_id)
    if variety_id is not None:
        stmt = stmt.where(Bush.variety_id == variety_id)
    if active is not None:
        stmt = stmt.where(Bush.active == active)
    return [obj(v) for v in db.scalars(stmt).all()]


def add_bush(data: BushInput, db: Session):
    if not get_or_404(db, Plot, data.plot_id).active:
        raise HTTPException(409, "Участок отключён")
    get_or_404(db, Variety, data.variety_id)
    value = Bush(**data.model_dump())
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


def forecasts(db: Session):
    return [obj(v) for v in db.scalars(select(HarvestForecast)).all()]


def add_forecast(data: ForecastInput, db: Session):
    lock_inventory(db)
    if data.end_date < data.start_date:
        raise HTTPException(422, "Некорректный интервал")
    variety = db.scalar(
        select(Variety).where(Variety.id == data.variety_id).with_for_update()
    )
    if not variety:
        raise HTTPException(404, "Сорт не найден")
    if data.plot_id and not get_or_404(db, Plot, data.plot_id).active:
        raise HTTPException(409, "Участок отключён")
    overlap = db.scalar(
        select(HarvestForecast).where(
            HarvestForecast.variety_id == data.variety_id,
            HarvestForecast.stage == data.stage,
            HarvestForecast.plot_id == data.plot_id,
            HarvestForecast.start_date <= data.end_date,
            HarvestForecast.end_date >= data.start_date,
        )
    )
    if overlap:
        raise HTTPException(409, "Прогнозы пересекаются")
    value = HarvestForecast(**data.model_dump(), reserved=0)
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


def batches(db: Session):
    return [
        {**obj(v), "available": v.stock - v.reserved}
        for v in db.scalars(select(CutBatch).order_by(CutBatch.id)).all()
    ]


def add_batch(data: BatchInput, db: Session, actor: User):
    lock_inventory(db)
    get_or_404(db, Variety, data.variety_id)
    if data.plot_id and not get_or_404(db, Plot, data.plot_id).active:
        raise HTTPException(409, "Участок отключён")
    if data.bush_id:
        bush = get_or_404(db, Bush, data.bush_id)
        if not get_or_404(db, Plot, bush.plot_id).active:
            raise HTTPException(409, "Участок отключён")
        if bush.variety_id != data.variety_id or (
            data.plot_id and bush.plot_id != data.plot_id
        ):
            raise HTTPException(422, "Куст не соответствует участку или сорту")
    values = data.model_dump(exclude={"quantity"})
    value = CutBatch(**values, stock=data.quantity, reserved=0)
    db.add(value)
    db.flush()
    db.add(
        Movement(
            batch_id=value.id, actor_id=actor.id, kind="HARVEST", quantity=data.quantity
        )
    )
    from .models import FlowerReservation, Order

    forecasts = db.scalars(
        select(HarvestForecast)
        .where(
            HarvestForecast.variety_id == data.variety_id,
            HarvestForecast.stage == data.stage,
            HarvestForecast.start_date <= data.cut_date,
            HarvestForecast.end_date >= data.cut_date,
            HarvestForecast.plot_id == data.plot_id,
        )
        .order_by(HarvestForecast.id)
        .with_for_update()
    ).all()
    remaining_harvest = data.quantity
    affected = set()
    shortage_orders = set()
    for forecast in forecasts:
        consumed = min(forecast.quantity, remaining_harvest)
        remaining_harvest -= consumed
        allocations = db.scalars(
            select(FlowerReservation)
            .where(
                FlowerReservation.forecast_id == forecast.id,
                FlowerReservation.active.is_(True),
            )
            .order_by(FlowerReservation.id)
            .with_for_update()
        ).all()
        can_allocate = min(consumed, value.stock - value.reserved)
        for allocation in allocations:
            affected.add(allocation.order_id)
            used = min(allocation.quantity, can_allocate)
            if used:
                value.reserved += used
                forecast.reserved -= used
                can_allocate -= used
                db.add(
                    FlowerReservation(
                        order_id=allocation.order_id,
                        flower_id=allocation.flower_id,
                        batch_id=value.id,
                        quantity=used,
                    )
                )
                allocation.quantity -= used
                if allocation.quantity == 0:
                    db.delete(allocation)
        forecast.quantity -= consumed
        overflow = max(0, forecast.reserved - forecast.quantity)
        for allocation in reversed(allocations):
            if not overflow:
                break
            if allocation.quantity <= 0:
                continue
            lost = min(overflow, allocation.quantity)
            allocation.quantity -= lost
            forecast.reserved -= lost
            overflow -= lost
            shortage_orders.add(allocation.order_id)
            if allocation.quantity == 0:
                db.delete(allocation)
        if not remaining_harvest:
            break
    db.flush()
    for order_id in affected:
        order = db.get(Order, order_id)
        if order:
            pending = db.scalar(
                select(FlowerReservation.id)
                .where(
                    FlowerReservation.order_id == order.id,
                    FlowerReservation.forecast_id.is_not(None),
                    FlowerReservation.active.is_(True),
                )
                .limit(1)
            )
            if order_id in shortage_orders:
                order.resource_status = "SHORTAGE"
            elif order.resource_status != "SHORTAGE":
                order.resource_status = (
                    "PARTIALLY_ALLOCATED" if pending else "ALLOCATED"
                )
    db.commit()
    db.refresh(value)
    return obj(value)


def loss(id: int, data: LossInput, db: Session, actor: User):
    lock_inventory(db)
    batch = db.scalar(select(CutBatch).where(CutBatch.id == id).with_for_update())
    if not batch:
        raise HTTPException(404, "Партия не найдена")
    if batch.stock - batch.reserved < data.quantity:
        raise HTTPException(
            409, "Недостаточно свободных цветов; перераспределите резерв"
        )
    batch.stock -= data.quantity
    db.add(
        Movement(
            batch_id=id,
            actor_id=actor.id,
            kind="LOSS",
            quantity=-data.quantity,
            reason=data.reason,
        )
    )
    db.commit()
    return obj(batch)


def material_dto(db: Session, value: Material):
    result = {
        column.key: getattr(value, column.key) for column in value.__table__.columns
    }
    for key, model in (
        ("kind", MaterialKind),
        ("unit", MeasurementUnit),
        ("color", Color),
    ):
        ref = (
            db.get(model, getattr(value, f"{key}_id"))
            if getattr(value, f"{key}_id")
            else None
        )
        result[f"{key}_ref"] = obj(ref) if ref else None
    result["available"] = value.stock - value.reserved
    return result


def materials(db: Session):
    return [material_dto(db, v) for v in db.scalars(select(Material)).all()]


def material_values(db: Session, data: MaterialInput, row: Material | None = None):
    values = data.model_dump(exclude_unset=True)
    for key, model, field in (
        ("kind", MaterialKind, "code"),
        ("unit", MeasurementUnit, "symbol"),
        ("color", Color, "name"),
    ):
        id_key = f"{key}_id"
        if id_key in values:
            ref = db.get(model, values[id_key]) if values[id_key] is not None else None
            if values[id_key] is not None and (not ref or not ref.active):  # type: ignore[attr-defined]
                raise HTTPException(422, "Значение справочника недоступно")
            if ref:
                values[key] = getattr(ref, field)
            elif key == "color":
                values[key] = None
        elif key in values and row and values[key] != getattr(row, key):
            values[id_key] = None
    if any(
        key in values and values[key] is None
        for key in ("name", "kind", "unit", "sale_price", "active")
    ):
        raise HTTPException(422, "Заполните обязательные поля")
    if row is None and (
        any(not values.get(key) for key in ("name", "kind", "unit"))
        or values.get("sale_price") is None
    ):
        raise HTTPException(422, "Заполните обязательные поля")
    kind = values.get("kind", row.kind if row else None)
    unit_id = values.get("unit_id", row.unit_id if row else None)
    unit = db.get(MeasurementUnit, unit_id) if unit_id else None
    if any(key in data.model_fields_set for key in ("kind_id", "unit_id")):
        kind_id = values.get("kind_id", row.kind_id if row else None)
        if not kind_id or not unit_id:
            raise HTTPException(422, "Выберите вид и единицу")
    if unit and (
        kind not in {"RIBBON", "FILM", "PAPER", "OTHER"}
        or unit.code
        not in (
            {"M"}
            if kind in {"RIBBON", "FILM"}
            else {"M", "PCS"}
            if kind == "PAPER"
            else {"M", "PCS", "G"}
        )
    ):
        raise HTTPException(422, "Единица не подходит виду материала")
    if (
        row
        and (values.get("unit", row.unit) != row.unit or kind != row.kind)
        and (
            row.stock != 0
            or db.scalar(
                select(Movement.id).where(Movement.material_id == row.id).limit(1)
            )
        )
    ):
        raise HTTPException(409, "Нельзя менять единицу или тип материала с историей")
    return values


def add_material(data: MaterialInput, db: Session):
    values = material_values(db, data)
    value = Material(**values, stock=0, reserved=0, unit_cost=0)
    db.add(value)
    db.commit()
    db.refresh(value)
    return material_dto(db, value)


def receipt(id: int, data: ReceiptInput, db: Session, actor: User):
    lock_inventory(db)
    mat = db.scalar(select(Material).where(Material.id == id).with_for_update())
    if not mat:
        raise HTTPException(404, "Материал не найден")
    mat.unit_cost = (mat.stock * mat.unit_cost + data.quantity * data.unit_cost) / (
        mat.stock + data.quantity
    )
    mat.stock += data.quantity
    db.add(
        Movement(
            material_id=id,
            actor_id=actor.id,
            kind="RECEIPT",
            quantity=data.quantity,
            unit_cost=data.unit_cost,
        )
    )
    db.commit()
    return material_dto(db, mat)


def material_movements(db: Session, id, start, end, limit, offset):
    from datetime import UTC, datetime, time, timedelta
    from zoneinfo import ZoneInfo

    from sqlalchemy import func

    get_or_404(db, Material, id)
    if start and end and start > end:
        raise HTTPException(422, "Некорректный период")
    stmt = select(Movement).where(Movement.material_id == id)
    zone = ZoneInfo("Asia/Irkutsk")
    if start:
        stmt = stmt.where(
            Movement.created_at
            >= datetime.combine(start, time.min, zone).astimezone(UTC)
        )
    if end:
        stmt = stmt.where(
            Movement.created_at
            < datetime.combine(end + timedelta(days=1), time.min, zone).astimezone(UTC)
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(
        stmt.order_by(Movement.created_at.desc(), Movement.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [
            {
                **obj(row),
                "actor_name": actor.name
                if (actor := db.get(User, row.actor_id))
                else None,
                "basis": f"Заказ №{row.order_id}" if row.order_id else row.reason,
            }
            for row in rows
        ],
        "total": total,
    }


def norm_dto(value):
    return {**obj(value), "kind_id": value.kind_id, "unit_id": value.unit_id}


def norms(db: Session):
    return [norm_dto(v) for v in db.scalars(select(MaterialNorm)).all()]


def customers(db: Session):
    from .models import Customer

    return [obj(v) for v in db.scalars(select(Customer)).all()]


def verify_phone(id: int, data: dict, db: Session, actor: User):
    from .models import Customer

    if not str(data.get("reason", "")).strip():
        raise HTTPException(422, "Укажите основание проверки")
    user = get_or_404(db, User, id)
    customer = db.scalar(
        select(Customer).where(Customer.phone == user.phone).with_for_update()
    )
    if customer and customer.user_id not in (None, user.id):
        raise HTTPException(409, "Телефон уже связан с другим аккаунтом")
    if customer is None:
        customer = Customer(
            phone=user.phone, name=user.name, user_id=user.id, phone_verified=True
        )
        db.add(customer)
    else:
        customer.user_id = user.id
        customer.phone_verified = True
    user.phone_verified = True
    db.commit()
    return {"id": user.id, "phone_verified": True}


from .models import BouquetTemplate, BouquetTemplateFlower
from .schemas import NormInput, TemplateInput


def admin_bouquets(db: Session):
    return [
        {
            **obj(b),
            "items": [
                obj(f)
                for f in db.scalars(
                    select(BouquetTemplateFlower).where(
                        BouquetTemplateFlower.template_id == b.id
                    )
                ).all()
            ],
        }
        for b in db.scalars(select(BouquetTemplate)).all()
    ]


def add_bouquet(data: TemplateInput, db: Session):
    for item in data.items:
        get_or_404(db, Variety, item.variety_id)
    b = BouquetTemplate(**data.model_dump(exclude={"items"}))
    db.add(b)
    db.flush()
    for item in data.items:
        db.add(BouquetTemplateFlower(template_id=b.id, **item.model_dump()))
    db.commit()
    return obj(b)


def norm_kind(db: Session, data: NormInput):
    if data.kind_id is not None:
        unit = db.get(MeasurementUnit, data.unit_id) if data.unit_id else None
        if not unit or not unit.active:
            raise HTTPException(422, "Выберите единицу нормы")
        kind = db.get(MaterialKind, data.kind_id)
        if (
            not kind
            or not kind.active
            or kind.code not in {"RIBBON", "FILM", "PAPER", "OTHER"}
        ):
            raise HTTPException(422, "Вид материала недоступен")
        allowed = (
            {"M"}
            if kind.code in {"RIBBON", "FILM"}
            else {"M", "PCS"}
            if kind.code == "PAPER"
            else {"M", "PCS", "G"}
        )
        if unit.code not in allowed:
            raise HTTPException(422, "Единица не подходит виду материала")
        if data.kind is not None and data.kind != kind.code:
            raise HTTPException(422, "Вид материала не совпадает")
        return kind.code
    if not data.kind:
        raise HTTPException(422, "Выберите вид материала")
    return data.kind


def add_norm(data: NormInput, db: Session):
    lock_inventory(db)
    kind = norm_kind(db, data)
    if data.max_stems is not None and data.max_stems < data.min_stems:
        raise HTTPException(422, "Некорректный диапазон")
    existing = db.scalar(
        select(MaterialNorm).where(
            MaterialNorm.kind == kind,
            MaterialNorm.active.is_(True),
            MaterialNorm.unit_id == data.unit_id,
            MaterialNorm.max_stems.is_(None)
            | (MaterialNorm.max_stems >= data.min_stems),
            MaterialNorm.min_stems <= data.max_stems
            if data.max_stems is not None
            else true(),
        )
    )
    if existing and data.active:
        raise HTTPException(409, "Диапазоны норм пересекаются")
    values = data.model_dump(exclude_unset=True)
    values["kind"] = kind
    norm = MaterialNorm(**values)
    db.add(norm)
    db.commit()
    db.refresh(norm)
    return norm_dto(norm)


from .models import Setting
from .schemas import SettingsInput


def settings(db: Session):
    val = db.get(Setting, 1)
    return (
        obj(val)
        if val
        else {
            "prepayment_percent": "30.00",
            "reservation_hours": 24,
            "preorders_enabled": True,
            "plan_per_bush": "5000.00",
        }
    )


def update_settings(data: SettingsInput, db: Session):
    val = db.get(Setting, 1)
    if not val:
        val = Setting(id=1, **data.model_dump())
        db.add(val)
    else:
        for key, value in data.model_dump().items():
            setattr(val, key, value)
    db.commit()
    return obj(val)


def update_norm(id: int, data: NormInput, db: Session):
    lock_inventory(db)
    norm = get_or_404(db, MaterialNorm, id)
    kind = norm_kind(db, data)
    if data.max_stems is not None and data.max_stems < data.min_stems:
        raise HTTPException(422, "Некорректный диапазон")
    existing = db.scalar(
        select(MaterialNorm).where(
            MaterialNorm.id != id,
            MaterialNorm.kind == kind,
            MaterialNorm.active.is_(True),
            MaterialNorm.unit_id == data.unit_id,
            MaterialNorm.max_stems.is_(None)
            | (MaterialNorm.max_stems >= data.min_stems),
            MaterialNorm.min_stems <= data.max_stems
            if data.max_stems is not None
            else true(),
        )
    )
    if existing and data.active:
        raise HTTPException(409, "Диапазоны норм пересекаются")
    if norm.kind != kind:
        norm.kind_id = None
    values = data.model_dump(exclude_unset=True)
    values["kind"] = kind
    for key, value in values.items():
        setattr(norm, key, value)
    db.commit()
    return norm_dto(norm) if data.kind_id is not None else obj(norm)


from .auth import normalize_phone
from .models import Customer
from .schemas import CustomerInput


def add_customer(data: CustomerInput, db: Session):
    phone = normalize_phone(data.phone)
    if db.scalar(select(Customer).where(Customer.phone == phone)):
        raise HTTPException(409, "Клиент уже существует")
    row = Customer(phone=phone, name=data.name, phone_verified=False)
    db.add(row)
    db.commit()
    db.refresh(row)
    return obj(row)


def close_forecast(id: int, db: Session, actor: User):
    lock_inventory(db)
    from .models import FlowerReservation, Order

    forecast = db.scalar(
        select(HarvestForecast).where(HarvestForecast.id == id).with_for_update()
    )
    if not forecast:
        raise HTTPException(404, "Прогноз не найден")
    allocations = db.scalars(
        select(FlowerReservation)
        .where(FlowerReservation.forecast_id == id, FlowerReservation.active.is_(True))
        .with_for_update()
    ).all()
    for allocation in allocations:
        order = db.scalar(
            select(Order).where(Order.id == allocation.order_id).with_for_update()
        )
        if order:
            order.resource_status = "SHORTAGE"
        forecast.reserved -= allocation.quantity
        allocation.active = False
    forecast.quantity = 0
    from .events import dispatch, seller_event

    event_id = (
        seller_event(
            db,
            event_key=f"forecast:{id}:closed-shortage",
            text=f"Прогноз №{id} закрыт; заказов с дефицитом: {len({a.order_id for a in allocations})}",
        )
        if allocations
        else None
    )
    db.commit()
    dispatch(event_id)
    return {"id": id, "shortage_orders": len({a.order_id for a in allocations})}


from .models import LoyaltyRule
from .schemas import LoyaltyRuleInput


def get_loyalty_rules(db: Session):
    return [
        obj(rule)
        for rule in db.scalars(
            select(LoyaltyRule).order_by(LoyaltyRule.threshold)
        ).all()
    ]


def set_loyalty_rules(data: list[LoyaltyRuleInput], db: Session):
    if not data or len({v.threshold for v in data}) != len(data):
        raise HTTPException(422, "Укажите неповторяющиеся пороги")
    for row in db.scalars(select(LoyaltyRule).with_for_update()).all():
        db.delete(row)
    db.flush()
    for item in data:
        db.add(LoyaltyRule(**item.model_dump()))
    db.commit()
    return [v.model_dump() for v in data]


def dashboard(db: Session):
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from sqlalchemy import func

    from .extensions.models import Outbox
    from .models import Order

    now = datetime.now(ZoneInfo("Asia/Irkutsk"))
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(
        UTC
    )
    revenue = db.scalar(
        select(func.coalesce(func.sum(Order.goods_total), 0)).where(
            Order.status == "COMPLETED", Order.completed_at >= start
        )
    )
    active = db.scalar(
        select(func.count(Order.id)).where(
            Order.status.not_in(["COMPLETED", "CANCELLED"])
        )
    )
    stems = db.scalar(
        select(func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0))
    )
    low = db.scalar(
        select(func.count(Material.id)).where(
            Material.active.is_(True), Material.stock <= Material.reserved
        )
    )
    shortage = db.scalar(
        select(func.count(Order.id)).where(
            Order.resource_status == "SHORTAGE",
            Order.status.not_in(["COMPLETED", "CANCELLED"]),
        )
    )
    failed = db.scalar(select(func.count(Outbox.id)).where(Outbox.status == "FAILED"))
    from datetime import time, timedelta
    from decimal import Decimal

    plan = db.scalar(
        select(SeasonPlanVersion)
        .where(SeasonPlanVersion.year == now.year)
        .order_by(SeasonPlanVersion.version.desc())
        .limit(1)
    )
    zone = ZoneInfo("Asia/Irkutsk")
    start_date = (
        plan.start_date
        if plan and plan.start_date
        else now.date().replace(month=1, day=1)
    )
    end_date = (
        plan.end_date
        if plan and plan.end_date
        else now.date().replace(month=12, day=31)
    )
    start_at = datetime.combine(start_date, time.min, zone).astimezone(UTC)
    end_at = datetime.combine(end_date + timedelta(days=1), time.min, zone).astimezone(
        UTC
    )
    completed = db.scalars(
        select(Order)
        .where(
            Order.status == "COMPLETED",
            Order.completed_at >= start_at,
            Order.completed_at < end_at,
            Order.completed_at <= now.astimezone(UTC),
        )
        .order_by(Order.completed_at, Order.id)
    ).all()
    cumulative = Decimal(0)
    flowers = Decimal(0)
    daily = {}
    for order in completed:
        cumulative += order.goods_total
        flowers += order.flower_total - order.discount_amount
        assert order.completed_at is not None
        day = order.completed_at.astimezone(zone).date().isoformat()
        daily[day] = str(cumulative)
    upcoming = db.scalars(
        select(Order)
        .where(
            Order.status.not_in(["COMPLETED", "CANCELLED"]),
            Order.desired_date >= now.date(),
        )
        .order_by(Order.desired_date, Order.id)
        .limit(10)
    ).all()
    awaiting = db.scalar(
        select(func.count(Order.id)).where(Order.status == "AWAITING_PREPAYMENT")
    )
    season = {
        "year": now.year,
        "revenue": str(cumulative),
        "plan_percent": str(flowers * 100 / plan.planned_revenue)
        if plan and plan.planned_revenue
        else None,
    }
    return {
        "revenue": str(revenue),
        "season": season,
        "awaiting_prepayment": awaiting,
        "revenue_series": [
            {"date": day, "cumulative": amount} for day, amount in daily.items()
        ],
        "upcoming_orders": [
            {"id": order.id, "desired_date": order.desired_date, "status": order.status}
            for order in upcoming
        ],
        "active_orders": active,
        "available_stems": stems,
        "low_materials": low,
        "tasks": {"shortages": shortage, "failed_notifications": failed},
    }


from .models import SeasonPlan, SeasonPlanVersion
from .schemas import SeasonPlanInput


def _legacy_season_plan(row: SeasonPlan | SeasonPlanVersion):
    return {
        "id": row.plan_id if isinstance(row, SeasonPlanVersion) else row.id,
        "year": row.year,
        "bush_count": row.bush_count,
        "per_bush": row.per_bush,
        "approved_at": row.approved_at,
    }


def season_plans(db: Session):
    from sqlalchemy import func

    latest = (
        select(
            SeasonPlanVersion.plan_id,
            func.max(SeasonPlanVersion.version).label("version"),
        )
        .group_by(SeasonPlanVersion.plan_id)
        .subquery()
    )
    return [
        _legacy_season_plan(row)
        for row in db.scalars(
            select(SeasonPlanVersion)
            .join(
                latest,
                (latest.c.plan_id == SeasonPlanVersion.plan_id)
                & (latest.c.version == SeasonPlanVersion.version),
            )
            .order_by(SeasonPlanVersion.year.desc())
        )
    ]


def approve_season_plan(data: SeasonPlanInput, db: Session, actor: User | None = None):
    from sqlalchemy import func

    if db.scalar(select(SeasonPlan).where(SeasonPlan.year == data.year)):
        raise HTTPException(409, "План сезона уже утверждён")
    active_bushes = db.execute(
        select(Variety.id, Variety.name_ru, Variety.name, func.count(Bush.id))
        .join(Bush, Bush.variety_id == Variety.id)
        .where(Bush.active.is_(True))
        .group_by(Variety.id, Variety.name_ru, Variety.name)
        .order_by(Variety.id)
    ).all()
    count = sum(bush_count for _, _, _, bush_count in active_bushes)
    row = SeasonPlan(year=data.year, bush_count=count, per_bush=data.per_bush)
    db.add(row)
    db.flush()
    assert row.approved_at is not None
    db.add(
        SeasonPlanVersion(
            plan_id=row.id,
            version=1,
            year=row.year,
            bush_count=count,
            per_bush=row.per_bush,
            planned_revenue=count * row.per_bush,
            variety_snapshot=[
                {
                    "variety_id": variety_id,
                    "variety_name": name_ru or name,
                    "bush_count": bush_count,
                    "opening_stems": None,
                    "planned_cut_stems": None,
                    "planned_sold_stems": None,
                    "revenue_override": None,
                    "planned_revenue": format(bush_count * row.per_bush, ".2f"),
                }
                for variety_id, name_ru, name, bush_count in active_bushes
            ],
            approved_at=row.approved_at,
            approved_by=actor.id if actor else None,
        )
    )
    db.commit()
    db.refresh(row)
    return _legacy_season_plan(row)


def update_bouquet(id: int, data: TemplateInput, db: Session):
    bouquet = db.scalar(
        select(BouquetTemplate).where(BouquetTemplate.id == id).with_for_update()
    )
    if not bouquet:
        raise HTTPException(404, "Букет не найден")
    for item in data.items:
        get_or_404(db, Variety, item.variety_id)
    for key, value in data.model_dump(exclude={"items"}).items():
        setattr(bouquet, key, value)
    for row in db.scalars(
        select(BouquetTemplateFlower).where(BouquetTemplateFlower.template_id == id)
    ).all():
        db.delete(row)
    db.flush()
    for item in data.items:
        db.add(BouquetTemplateFlower(template_id=id, **item.model_dump()))
    db.commit()
    return obj(bouquet)


from . import inventory_service


def edit_plot(id: int, data: PlotInput, db: Session):
    return obj(inventory_service.update_plot(db, id, data))


def edit_bush(id: int, data: BushInput, db: Session):
    return obj(inventory_service.update_bush(db, id, data))


def edit_forecast(id: int, data: ForecastInput, db: Session):
    return obj(inventory_service.update_forecast(db, id, data))


def edit_material(id: int, data: MaterialInput, db: Session):
    lock_inventory(db)
    row = db.scalar(select(Material).where(Material.id == id).with_for_update())
    if row is None:
        raise HTTPException(404, "Материал не найден")
    values = material_values(db, data, row)
    if (
        values.get("kind", row.kind) != row.kind
        or values.get("unit", row.unit) != row.unit
        or values.get("unit_id", row.unit_id) != row.unit_id
        or values.get("kind_id", row.kind_id) != row.kind_id
    ):
        row.legacy_norm_allowed = False
    for key, value in values.items():
        setattr(row, key, value)
    db.commit()
    return material_dto(db, row)
