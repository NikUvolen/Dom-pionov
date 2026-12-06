"""Seller-managed historical coverage and archive records."""

from datetime import UTC, date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth import csrf, require_seller
from backend.app.db import get_db
from backend.app.models import Order, User, Variety

from .models import HistoricalSeason, HistoricalSeasonCoverage, LegacySale

router = APIRouter(prefix="/admin", dependencies=[Depends(require_seller)])
Metric = Literal["SOLD_STEMS", "FLOWER_REVENUE", "CUT_STEMS"]


class SeasonDates(BaseModel):
    start_date: date
    end_date: date


class SeasonInput(SeasonDates):
    year: int


class CoverageInput(BaseModel):
    confirmed: bool


class ArchivePatch(BaseModel):
    variety_id: int | None = None
    linked_order_id: int | None = None
    revenue_basis: Literal["UNKNOWN", "FLOWERS_ONLY", "TOTAL"] | None = None


def validate_dates(year, start, end):
    if start.year != year or end.year != year or start > end:
        raise HTTPException(422, "Проверьте даты сезона")


def get_season(db, year, lock=False):
    stmt = select(HistoricalSeason).where(HistoricalSeason.year == year)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, "Сезон не найден")
    return row


def season_dto(db, row):
    coverage = db.scalars(
        select(HistoricalSeasonCoverage).where(
            HistoricalSeasonCoverage.season_year == row.year
        )
    ).all()
    return {
        "year": row.year,
        "start_date": row.start_date,
        "end_date": row.end_date,
        "coverage": [
            {
                "metric": c.metric,
                "confirmed_by": c.confirmed_by,
                "confirmed_at": c.confirmed_at,
            }
            for c in coverage
        ],
    }


@router.get("/historical-seasons")
def list_seasons(db: Session = Depends(get_db)):
    return [
        season_dto(db, row)
        for row in db.scalars(
            select(HistoricalSeason).order_by(HistoricalSeason.year.desc())
        ).all()
    ]


@router.post("/historical-seasons", dependencies=[Depends(csrf)], status_code=201)
def create_season(data: SeasonInput, db: Session = Depends(get_db)):
    validate_dates(data.year, data.start_date, data.end_date)
    row = HistoricalSeason(**data.model_dump())
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Сезон уже существует") from exc
    return season_dto(db, row)


@router.patch("/historical-seasons/{year}", dependencies=[Depends(csrf)])
def edit_season(year: int, data: SeasonDates, db: Session = Depends(get_db)):
    validate_dates(year, data.start_date, data.end_date)
    row = get_season(db, year, True)
    if (row.start_date, row.end_date) != (data.start_date, data.end_date):
        db.execute(
            delete(HistoricalSeasonCoverage).where(
                HistoricalSeasonCoverage.season_year == year
            )
        )
        row.start_date, row.end_date = data.start_date, data.end_date
    db.commit()
    return season_dto(db, row)


@router.put(
    "/historical-seasons/{year}/coverage/{metric}", dependencies=[Depends(csrf)]
)
def coverage(
    year: int,
    metric: str,
    data: CoverageInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    if metric not in ("SOLD_STEMS", "FLOWER_REVENUE", "CUT_STEMS"):
        raise HTTPException(422, "Неизвестный показатель")
    season = get_season(db, year, True)
    row = db.get(HistoricalSeasonCoverage, (year, metric))
    if data.confirmed:
        if season.end_date >= datetime.now(ZoneInfo("Asia/Irkutsk")).date():
            raise HTTPException(422, "Сезон ещё не завершён")
        if row is None:
            row = HistoricalSeasonCoverage(
                season_year=year,
                metric=metric,
                confirmed_by=actor.id,
                confirmed_at=datetime.now(UTC),
            )
            db.add(row)
    elif row:
        db.delete(row)
        row = None
    db.commit()
    return {
        "season_year": year,
        "metric": metric,
        "confirmed": row is not None,
        "confirmed_by": row.confirmed_by if row else None,
        "confirmed_at": row.confirmed_at if row else None,
    }


def sale_dto(row):
    return {
        "id": row.id,
        "source": row.source,
        "source_id": row.source_id,
        "variety": row.variety,
        "quantity": row.quantity,
        "sold_on": row.sold_on,
        "amount": row.amount,
        "variety_id": row.variety_id,
        "linked_order_id": row.linked_order_id,
        "revenue_basis": row.revenue_basis,
    }


@router.get("/archive-sales")
def archive_sales(
    start: date | None = None,
    end: date | None = None,
    variety_id: int | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    if start and end and start > end:
        raise HTTPException(422, "Проверьте период")
    stmt = select(LegacySale)
    if start:
        stmt = stmt.where(LegacySale.sold_on >= start)
    if end:
        stmt = stmt.where(LegacySale.sold_on <= end)
    if variety_id:
        stmt = stmt.where(LegacySale.variety_id == variety_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    return {
        "items": [
            sale_dto(r)
            for r in db.scalars(
                stmt.order_by(LegacySale.id.desc()).limit(limit).offset(offset)
            ).all()
        ],
        "total": total,
    }


@router.patch("/archive-sales/{id}", dependencies=[Depends(csrf)])
def update_sale(id: int, data: ArchivePatch, db: Session = Depends(get_db)):
    row = db.scalar(select(LegacySale).where(LegacySale.id == id).with_for_update())
    if not row:
        raise HTTPException(404, "Запись не найдена")
    values = data.model_dump(exclude_unset=True)
    if values.get("variety_id") is not None and not db.get(
        Variety, values["variety_id"]
    ):
        raise HTTPException(422, "Сорт не найден")
    if values.get("linked_order_id") is not None and not db.get(
        Order, values["linked_order_id"]
    ):
        raise HTTPException(422, "Заказ не найден")
    if "revenue_basis" in values and values["revenue_basis"] is None:
        raise HTTPException(422, "Выберите состав выручки")
    for key, value in values.items():
        setattr(row, key, value)
    db.commit()
    return sale_dto(row)
