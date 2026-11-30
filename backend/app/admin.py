from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import csrf, require_seller
from .db import get_db
from .models import (
    Bush,
    CutBatch,
    HarvestForecast,
    Material,
    MaterialNorm,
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

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_seller)]
)


def obj(value):
    return {
        column.key: getattr(value, column.key) for column in value.__table__.columns
    }


def get_or_404(db, model, id):
    row = db.get(model, id)
    if not row:
        raise HTTPException(404, "Запись не найдена")
    return row


@router.get("/varieties")
def varieties(db: Session = Depends(get_db)):
    return [obj(v) for v in db.scalars(select(Variety).order_by(Variety.id)).all()]


@router.post("/varieties", dependencies=[Depends(csrf)], status_code=201)
def add_variety(data: VarietyInput, db: Session = Depends(get_db)):
    value = Variety(**data.model_dump())
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


@router.patch("/varieties/{id}", dependencies=[Depends(csrf)])
def change_variety(id: int, data: VarietyInput, db: Session = Depends(get_db)):
    value = get_or_404(db, Variety, id)
    for key, val in data.model_dump().items():
        setattr(value, key, val)
    db.commit()
    return obj(value)


@router.get("/plots")
def plots(db: Session = Depends(get_db)):
    return [obj(v) for v in db.scalars(select(Plot)).all()]


@router.post("/plots", dependencies=[Depends(csrf)], status_code=201)
def add_plot(data: PlotInput, db: Session = Depends(get_db)):
    value = Plot(**data.model_dump())
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


@router.get("/bushes")
def bushes(db: Session = Depends(get_db)):
    return [obj(v) for v in db.scalars(select(Bush)).all()]


@router.post("/bushes", dependencies=[Depends(csrf)], status_code=201)
def add_bush(data: BushInput, db: Session = Depends(get_db)):
    get_or_404(db, Plot, data.plot_id)
    get_or_404(db, Variety, data.variety_id)
    value = Bush(**data.model_dump())
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


@router.get("/forecasts")
def forecasts(db: Session = Depends(get_db)):
    return [obj(v) for v in db.scalars(select(HarvestForecast)).all()]


@router.post("/forecasts", dependencies=[Depends(csrf)], status_code=201)
def add_forecast(data: ForecastInput, db: Session = Depends(get_db)):
    if data.end_date < data.start_date:
        raise HTTPException(422, "Некорректный интервал")
    variety = db.scalar(
        select(Variety).where(Variety.id == data.variety_id).with_for_update()
    )
    if not variety:
        raise HTTPException(404, "Сорт не найден")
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


@router.get("/batches")
@router.get("/inventory")
def batches(db: Session = Depends(get_db)):
    return [
        {**obj(v), "available": v.stock - v.reserved}
        for v in db.scalars(select(CutBatch).order_by(CutBatch.id)).all()
    ]


@router.post("/batches", dependencies=[Depends(csrf)], status_code=201)
def add_batch(
    data: BatchInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    get_or_404(db, Variety, data.variety_id)
    if data.plot_id:
        get_or_404(db, Plot, data.plot_id)
    if data.bush_id:
        bush = get_or_404(db, Bush, data.bush_id)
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


@router.post("/batches/{id}/losses", dependencies=[Depends(csrf)])
def loss(
    id: int,
    data: LossInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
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


@router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return [obj(v) for v in db.scalars(select(Material)).all()]


@router.post("/materials", dependencies=[Depends(csrf)], status_code=201)
def add_material(data: MaterialInput, db: Session = Depends(get_db)):
    value = Material(**data.model_dump(), stock=0, reserved=0, unit_cost=0)
    db.add(value)
    db.commit()
    db.refresh(value)
    return obj(value)


@router.post("/materials/{id}/receipts", dependencies=[Depends(csrf)])
def receipt(
    id: int,
    data: ReceiptInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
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
    return obj(mat)


@router.get("/material-norms")
def norms(db: Session = Depends(get_db)):
    return [obj(v) for v in db.scalars(select(MaterialNorm)).all()]


@router.get("/customers")
def customers(db: Session = Depends(get_db)):
    from .models import Customer

    return [obj(v) for v in db.scalars(select(Customer)).all()]


@router.post("/users/{id}/verify-phone", dependencies=[Depends(csrf)])
def verify_phone(
    id: int,
    data: dict,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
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


@router.get("/bouquets")
def admin_bouquets(db: Session = Depends(get_db)):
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


@router.post("/bouquets", dependencies=[Depends(csrf)], status_code=201)
def add_bouquet(data: TemplateInput, db: Session = Depends(get_db)):
    for item in data.items:
        get_or_404(db, Variety, item.variety_id)
    b = BouquetTemplate(**data.model_dump(exclude={"items"}))
    db.add(b)
    db.flush()
    for item in data.items:
        db.add(BouquetTemplateFlower(template_id=b.id, **item.model_dump()))
    db.commit()
    return obj(b)


@router.post("/material-norms", dependencies=[Depends(csrf)], status_code=201)
def add_norm(data: NormInput, db: Session = Depends(get_db)):
    if data.max_stems is not None and data.max_stems < data.min_stems:
        raise HTTPException(422, "Некорректный диапазон")
    existing = db.scalar(
        select(MaterialNorm).where(
            MaterialNorm.kind == data.kind,
            (
                MaterialNorm.max_stems.is_(None)
                | (MaterialNorm.max_stems >= data.min_stems)
            ),
            (
                MaterialNorm.min_stems <= data.max_stems
                if data.max_stems is not None
                else True
            ),
        )
    )
    if existing:
        raise HTTPException(409, "Диапазоны норм пересекаются")
    norm = MaterialNorm(**data.model_dump())
    db.add(norm)
    db.commit()
    db.refresh(norm)
    return obj(norm)


from .models import Setting
from .schemas import SettingsInput


@router.get("/settings")
def settings(db: Session = Depends(get_db)):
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


@router.patch("/settings", dependencies=[Depends(csrf)])
def update_settings(data: SettingsInput, db: Session = Depends(get_db)):
    val = db.get(Setting, 1)
    if not val:
        val = Setting(id=1, **data.model_dump())
        db.add(val)
    else:
        for key, value in data.model_dump().items():
            setattr(val, key, value)
    db.commit()
    return obj(val)


@router.patch("/material-norms/{id}", dependencies=[Depends(csrf)])
def update_norm(id: int, data: NormInput, db: Session = Depends(get_db)):
    norm = get_or_404(db, MaterialNorm, id)
    if data.max_stems is not None and data.max_stems < data.min_stems:
        raise HTTPException(422, "Некорректный диапазон")
    existing = db.scalar(
        select(MaterialNorm).where(
            MaterialNorm.id != id,
            MaterialNorm.kind == data.kind,
            (
                MaterialNorm.max_stems.is_(None)
                | (MaterialNorm.max_stems >= data.min_stems)
            ),
            (
                MaterialNorm.min_stems <= data.max_stems
                if data.max_stems is not None
                else True
            ),
        )
    )
    if existing:
        raise HTTPException(409, "Диапазоны норм пересекаются")
    for key, value in data.model_dump().items():
        setattr(norm, key, value)
    db.commit()
    return obj(norm)


from .auth import normalize_phone
from .models import Customer
from .schemas import CustomerInput


@router.post("/customers", dependencies=[Depends(csrf)], status_code=201)
def add_customer(data: CustomerInput, db: Session = Depends(get_db)):
    phone = normalize_phone(data.phone)
    if db.scalar(select(Customer).where(Customer.phone == phone)):
        raise HTTPException(409, "Клиент уже существует")
    row = Customer(phone=phone, name=data.name, phone_verified=False)
    db.add(row)
    db.commit()
    db.refresh(row)
    return obj(row)


@router.post("/forecasts/{id}/close", dependencies=[Depends(csrf)])
def close_forecast(
    id: int, db: Session = Depends(get_db), actor: User = Depends(require_seller)
):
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


@router.get("/loyalty-rules")
def get_loyalty_rules(db: Session = Depends(get_db)):
    return [
        obj(rule)
        for rule in db.scalars(
            select(LoyaltyRule).order_by(LoyaltyRule.threshold)
        ).all()
    ]


@router.put("/loyalty-rules", dependencies=[Depends(csrf)])
def set_loyalty_rules(data: list[LoyaltyRuleInput], db: Session = Depends(get_db)):
    if not data or len({v.threshold for v in data}) != len(data):
        raise HTTPException(422, "Укажите неповторяющиеся пороги")
    for row in db.scalars(select(LoyaltyRule).with_for_update()).all():
        db.delete(row)
    db.flush()
    for row in data:
        db.add(LoyaltyRule(**row.model_dump()))
    db.commit()
    return [v.model_dump() for v in data]


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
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
    return {
        "revenue": str(revenue),
        "active_orders": active,
        "available_stems": stems,
        "low_materials": low,
        "tasks": {"shortages": shortage, "failed_notifications": failed},
    }


from .models import SeasonPlan
from .schemas import SeasonPlanInput


@router.get("/season-plans")
def season_plans(db: Session = Depends(get_db)):
    return [
        obj(row)
        for row in db.scalars(select(SeasonPlan).order_by(SeasonPlan.year.desc())).all()
    ]


@router.post("/season-plans", dependencies=[Depends(csrf)], status_code=201)
def approve_season_plan(data: SeasonPlanInput, db: Session = Depends(get_db)):
    from sqlalchemy import func

    if db.scalar(select(SeasonPlan).where(SeasonPlan.year == data.year)):
        raise HTTPException(409, "План сезона уже утверждён")
    count = db.scalar(select(func.count(Bush.id)).where(Bush.active.is_(True))) or 0
    row = SeasonPlan(year=data.year, bush_count=count, per_bush=data.per_bush)
    db.add(row)
    db.commit()
    db.refresh(row)
    return obj(row)


@router.patch("/bouquets/{id}", dependencies=[Depends(csrf)])
def update_bouquet(id: int, data: TemplateInput, db: Session = Depends(get_db)):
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
