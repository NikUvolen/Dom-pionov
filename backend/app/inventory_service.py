from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .inventory_lock import lock_inventory
from .models import Bush, CutBatch, HarvestForecast, Material, Movement, Plot, Variety
from .schemas import BushInput, ForecastInput, MaterialInput, PlotInput


def update_plot(db: Session, id: int, data: PlotInput) -> Plot:
    row = db.scalar(select(Plot).where(Plot.id == id).with_for_update())
    if not row:
        raise HTTPException(404, "Участок не найден")
    row.code, row.note = data.code, data.note
    if "active" in data.model_fields_set:
        row.active = data.active
    db.commit()
    return row


def update_bush(db: Session, id: int, data: BushInput) -> Bush:
    row = db.scalar(select(Bush).where(Bush.id == id).with_for_update())
    if not row:
        raise HTTPException(404, "Куст не найден")
    plot = db.get(Plot, data.plot_id)
    if not plot or not db.get(Variety, data.variety_id):
        raise HTTPException(404, "Участок или сорт не найден")
    if row.plot_id != data.plot_id and not plot.active:
        raise HTTPException(409, "Участок отключён")
    if (row.plot_id != data.plot_id or row.variety_id != data.variety_id) and db.scalar(
        select(CutBatch.id).where(CutBatch.bush_id == id).limit(1)
    ):
        raise HTTPException(
            409, "Нельзя менять участок или сорт куста с историей срезки"
        )
    for key, val in data.model_dump(exclude_unset=True).items():
        setattr(row, key, val)
    db.commit()
    return row


def update_material(db: Session, id: int, data: MaterialInput) -> Material:
    lock_inventory(db)
    row = db.scalar(
        select(Material)
        .where(Material.id == id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise HTTPException(404, "Материал не найден")
    if (row.kind != data.kind or row.unit != data.unit) and (
        row.stock != 0
        or db.scalar(select(Movement.id).where(Movement.material_id == id).limit(1))
    ):
        raise HTTPException(409, "Нельзя менять единицу или тип материала с историей")
    if row.kind != data.kind:
        row.kind_id = None
    if row.unit != data.unit:
        row.unit_id = None
    if row.color != data.color:
        row.color_id = None
    for key, val in data.model_dump(exclude_unset=True).items():
        setattr(row, key, val)
    db.commit()
    return row


def update_forecast(db: Session, id: int, data: ForecastInput) -> HarvestForecast:
    lock_inventory(db)
    row = db.get(HarvestForecast, id)
    if not row:
        raise HTTPException(404, "Прогноз не найден")
    ids = sorted({row.variety_id, data.variety_id})
    db.scalars(
        select(Variety)
        .where(Variety.id.in_(ids))
        .order_by(Variety.id)
        .with_for_update()
    ).all()
    row = db.scalar(
        select(HarvestForecast)
        .where(HarvestForecast.id == id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise HTTPException(404, "Прогноз не найден")
    if data.end_date < data.start_date or data.quantity < row.reserved:
        raise HTTPException(409, "Некорректный интервал или объём ниже резерва")
    if row.reserved and (
        row.variety_id,
        row.plot_id,
        row.stage,
        row.start_date,
        row.end_date,
    ) != (data.variety_id, data.plot_id, data.stage, data.start_date, data.end_date):
        raise HTTPException(409, "Нельзя менять состав прогноза с резервами")
    overlap = db.scalar(
        select(HarvestForecast.id).where(
            HarvestForecast.id != id,
            HarvestForecast.variety_id == data.variety_id,
            HarvestForecast.plot_id == data.plot_id,
            HarvestForecast.stage == data.stage,
            HarvestForecast.start_date <= data.end_date,
            HarvestForecast.end_date >= data.start_date,
        )
    )
    if overlap:
        raise HTTPException(409, "Прогнозы пересекаются")
    for key, val in data.model_dump().items():
        setattr(row, key, val)
    db.commit()
    return row
