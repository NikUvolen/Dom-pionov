"""Transactional season planning and immutable approvals."""

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, null, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import csrf, require_seller
from .db import get_db
from .models import (
    Bush,
    CutBatch,
    SeasonPlan,
    SeasonPlanVariety,
    SeasonPlanVersion,
    User,
    Variety,
)

router = APIRouter(
    prefix="/admin/planning/seasons",
    tags=["planning"],
    dependencies=[Depends(require_seller)],
)


class PlanRow(BaseModel):
    variety_id: int = Field(gt=0)
    opening_stems: int = Field(ge=0, le=2147483647)
    planned_cut_stems: int = Field(ge=0, le=2147483647)
    planned_sold_stems: int = Field(ge=0, le=2147483647)
    revenue_override: Decimal | None = Field(
        default=None, ge=0, max_digits=24, decimal_places=2
    )


class PlanCreate(BaseModel):
    year: int = Field(ge=2000, le=2100)
    start_date: date
    end_date: date
    per_bush: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class PlanPatch(BaseModel):
    draft_token: str
    start_date: date | None = None
    end_date: date | None = None
    per_bush: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )
    rows: list[PlanRow] | None = None


class TokenInput(BaseModel):
    draft_token: str


class RevisionInput(BaseModel):
    base_version: int = Field(gt=0)


def get_plan(db, id, lock=False):
    stmt = select(SeasonPlan).where(SeasonPlan.id == id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    plan = db.scalar(stmt)
    if plan is None:
        raise HTTPException(404, "План не найден")
    return plan


def latest(db, id):
    return db.scalar(
        select(func.max(SeasonPlanVersion.version)).where(
            SeasonPlanVersion.plan_id == id
        )
    )


def active_varieties(db):
    return db.execute(
        select(Variety.id, Variety.name_ru, Variety.name, func.count(Bush.id))
        .outerjoin(Bush, (Bush.variety_id == Variety.id) & Bush.active.is_(True))
        .where(or_(Variety.active.is_(True), Bush.id.is_not(None)))
        .group_by(Variety.id, Variety.name_ru, Variety.name)
        .order_by(Variety.id)
    ).all()


def validate_dates(start, end, year):
    if (
        start is None
        or end is None
        or start > end
        or start.year != year
        or end.year != year
    ):
        raise HTTPException(422, "Проверьте даты сезона")


def row_values(db, plan):
    rows = db.execute(
        select(SeasonPlanVariety, Variety)
        .join(Variety, Variety.id == SeasonPlanVariety.variety_id)
        .where(SeasonPlanVariety.plan_id == plan.id)
        .order_by(SeasonPlanVariety.variety_id)
    ).all()
    active = {
        vid: (name_ru or name, count)
        for vid, name_ru, name, count in active_varieties(db)
    }
    result = {}
    for r, v in rows:
        count = active.get(r.variety_id, (None, 0))[1]
        result[r.variety_id] = {
            "variety_id": r.variety_id,
            "variety_name": v.name_ru or v.name,
            "bush_count": count,
            "opening_stems": r.opening_stems,
            "planned_cut_stems": r.planned_cut_stems,
            "planned_sold_stems": r.planned_sold_stems,
            "revenue_override": str(r.revenue_override)
            if r.revenue_override is not None
            else None,
            "planned_revenue": str(
                r.revenue_override
                if r.revenue_override is not None
                else count * plan.per_bush
            ),
        }
    for vid, (name, count) in active.items():
        if vid not in result:
            result[vid] = {
                "variety_id": vid,
                "variety_name": name,
                "bush_count": count,
                "opening_stems": 0,
                "planned_cut_stems": 0,
                "planned_sold_stems": 0,
                "revenue_override": None,
                "planned_revenue": str(count * plan.per_bush),
            }
    return [result[vid] for vid in sorted(result)]


def token(plan, rows):
    payload = [
        plan.id,
        plan.year,
        str(plan.start_date),
        str(plan.end_date),
        str(plan.per_bush),
        rows,
    ]
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode()
    ).hexdigest()


def snapshot(version):
    return {
        "plan_id": version.plan_id,
        "version": version.version,
        "year": version.year,
        "start_date": version.start_date,
        "end_date": version.end_date,
        "bush_count": version.bush_count,
        "per_bush": format(version.per_bush, ".2f"),
        "planned_revenue": format(version.planned_revenue, ".2f"),
        "approved_at": version.approved_at,
        "approved_by": version.approved_by,
        "rows": version.variety_snapshot,
    }


def detail(db, plan):
    number = latest(db, plan.id)
    if plan.status == "APPROVED" and number:
        data = snapshot(db.get(SeasonPlanVersion, (plan.id, number)))
        data.update(
            {
                "id": plan.id,
                "status": plan.status,
                "latest_version": number,
                "draft_token": None,
            }
        )
        return data
    rows = row_values(db, plan)
    return {
        "id": plan.id,
        "year": plan.year,
        "start_date": plan.start_date,
        "end_date": plan.end_date,
        "status": plan.status,
        "per_bush": format(plan.per_bush, ".2f"),
        "bush_count": sum(r["bush_count"] for r in rows),
        "planned_revenue": format(total_revenue(rows), ".2f"),
        "rows": rows,
        "latest_version": number,
        "draft_token": token(plan, rows),
    }


def check_draft(db, plan, expected):
    if plan.status != "DRAFT":
        raise HTTPException(409, "План утверждён")
    rows = row_values(db, plan)
    if token(plan, rows) != expected:
        raise HTTPException(409, "План был изменён, обновите страницу")
    return rows


def total_revenue(rows):
    return sum((Decimal(row["planned_revenue"]) for row in rows), Decimal(0))


def validate_supply(db, rows, start_date, *, changed=False):
    available = dict(
        db.execute(
            select(CutBatch.variety_id, func.sum(CutBatch.stock - CutBatch.reserved))
            .where(
                CutBatch.variety_id.in_([r.variety_id for r in rows]),
                CutBatch.cut_date <= start_date,
            )
            .group_by(CutBatch.variety_id)
        ).all()
    )
    for row in rows:
        if row.opening_stems > available.get(row.variety_id, 0):
            raise HTTPException(
                409 if changed else 422, "Недостаточно цветов в начальном остатке"
            )
        if row.planned_sold_stems > row.opening_stems + row.planned_cut_stems:
            raise HTTPException(
                422, "План продаж превышает доступное количество цветов"
            )


def store_rows(db, plan_id, rows, counts):
    db.execute(delete(SeasonPlanVariety).where(SeasonPlanVariety.plan_id == plan_id))
    db.add_all(
        [
            SeasonPlanVariety(
                plan_id=plan_id, bush_count=counts[row.variety_id], **row.model_dump()
            )
            for row in rows
        ]
    )


@router.get("")
def listing(db: Session = Depends(get_db)):
    return [
        {
            "id": p.id,
            "year": p.year,
            "start_date": p.start_date,
            "end_date": p.end_date,
            "status": p.status,
            "latest_version": latest(db, p.id),
        }
        for p in db.scalars(select(SeasonPlan).order_by(SeasonPlan.year.desc())).all()
    ]


@router.post("", dependencies=[Depends(csrf)], status_code=201)
def create(data: PlanCreate, db: Session = Depends(get_db)):
    validate_dates(data.start_date, data.end_date, data.year)
    plan = SeasonPlan(
        year=data.year,
        start_date=data.start_date,
        end_date=data.end_date,
        per_bush=data.per_bush,
        status="DRAFT",
        approved_at=null(),
        bush_count=0,
    )
    db.add(plan)
    try:
        db.flush()
        for vid, _, _, count in active_varieties(db):
            db.add(
                SeasonPlanVariety(
                    plan_id=plan.id,
                    variety_id=vid,
                    bush_count=count,
                    opening_stems=0,
                    planned_cut_stems=0,
                    planned_sold_stems=0,
                )
            )
        db.commit()
        db.refresh(plan)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "План этого года уже существует") from exc
    return detail(db, plan)


@router.get("/{id}")
def get(id: int, db: Session = Depends(get_db)):
    return detail(db, get_plan(db, id))


@router.patch("/{id}", dependencies=[Depends(csrf)])
def patch(id: int, data: PlanPatch, db: Session = Depends(get_db)):
    plan = get_plan(db, id, True)
    current = check_draft(db, plan, data.draft_token)
    for field in ("start_date", "end_date", "per_bush"):
        if field in data.model_fields_set:
            if getattr(data, field) is None:
                raise HTTPException(422, "Заполните обязательные поля")
            setattr(plan, field, getattr(data, field))
    validate_dates(plan.start_date, plan.end_date, plan.year)
    rows = data.rows if data.rows is not None else [PlanRow(**row) for row in current]
    counts = {row["variety_id"]: row["bush_count"] for row in current}
    ids = {row.variety_id for row in rows}
    if ids != counts.keys() or len(ids) != len(rows):
        raise HTTPException(422, "Проверьте состав сортов")
    validate_supply(db, rows, plan.start_date)
    store_rows(db, id, rows, counts)
    db.commit()
    db.refresh(plan)
    return detail(db, plan)


@router.post("/{id}/approve", dependencies=[Depends(csrf)])
def approve(
    id: int,
    data: TokenInput,
    db: Session = Depends(get_db),
    actor: User = Depends(require_seller),
):
    plan = get_plan(db, id, True)
    values = check_draft(db, plan, data.draft_token)
    validate_dates(plan.start_date, plan.end_date, plan.year)
    rows = [PlanRow(**row) for row in values]
    validate_supply(db, rows, plan.start_date, changed=True)
    total = total_revenue(values)
    if total >= Decimal("1e22"):
        raise HTTPException(422, "Плановая выручка слишком велика")
    counts = {row["variety_id"]: row["bush_count"] for row in values}
    store_rows(db, id, rows, counts)
    now = datetime.now(UTC)
    plan.bush_count = sum(r["bush_count"] for r in values)
    plan.status = "APPROVED"
    plan.approved_at = now
    record = SeasonPlanVersion(
        plan_id=id,
        version=(latest(db, id) or 0) + 1,
        year=plan.year,
        start_date=plan.start_date,
        end_date=plan.end_date,
        bush_count=plan.bush_count,
        per_bush=plan.per_bush,
        planned_revenue=total,
        variety_snapshot=values,
        approved_at=now,
        approved_by=actor.id if actor else None,
    )
    db.add(record)
    db.commit()
    return snapshot(record)


@router.post("/{id}/revisions", dependencies=[Depends(csrf)])
def revision(id: int, data: RevisionInput, db: Session = Depends(get_db)):
    plan = get_plan(db, id, True)
    if plan.status != "APPROVED" or latest(db, id) != data.base_version:
        raise HTTPException(409, "Версия плана изменилась")
    existing = set(
        db.scalars(
            select(SeasonPlanVariety.variety_id).where(SeasonPlanVariety.plan_id == id)
        ).all()
    )
    previous = db.get(SeasonPlanVersion, (id, data.base_version))
    assert previous is not None
    for saved in previous.variety_snapshot or []:
        vid = saved["variety_id"]
        if vid not in existing and db.get(Variety, vid) is not None:
            db.add(
                SeasonPlanVariety(
                    plan_id=id,
                    variety_id=vid,
                    bush_count=0,
                    opening_stems=saved.get("opening_stems") or 0,
                    planned_cut_stems=saved.get("planned_cut_stems") or 0,
                    planned_sold_stems=saved.get("planned_sold_stems") or 0,
                    revenue_override=saved.get("revenue_override"),
                )
            )
            existing.add(vid)
    for vid, _, _, count in active_varieties(db):
        if vid not in existing:
            db.add(
                SeasonPlanVariety(
                    plan_id=id,
                    variety_id=vid,
                    bush_count=count,
                    opening_stems=0,
                    planned_cut_stems=0,
                    planned_sold_stems=0,
                )
            )
    plan.status = "DRAFT"
    plan.approved_at = None
    db.commit()
    db.refresh(plan)
    return detail(db, plan)


@router.get("/{id}/versions")
def versions(id: int, db: Session = Depends(get_db)):
    get_plan(db, id)
    return [
        {
            "version": v.version,
            "approved_at": v.approved_at,
            "approved_by": v.approved_by,
        }
        for v in db.scalars(
            select(SeasonPlanVersion)
            .where(SeasonPlanVersion.plan_id == id)
            .order_by(SeasonPlanVersion.version.desc())
        ).all()
    ]


@router.get("/{id}/versions/{number}")
def version(id: int, number: int, db: Session = Depends(get_db)):
    v = db.get(SeasonPlanVersion, (id, number))
    if v is None:
        raise HTTPException(404, "Версия не найдена")
    return snapshot(v)
