"""Versioned report requests and private snapshots for both export formats."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from backend.app.auth import csrf, require_seller
from backend.app.db import get_db
from backend.app.models import User

from .analytics_report import build_analytics
from .models import ReportRun
from .plan_actual_report import build_plan_actual
from .report_document import document_context
from .router import export_slot
from .season_facts import IRKUTSK
from .snapshot_exports import snapshot_pdf, snapshot_xlsx

router = APIRouter(prefix="/admin/report-runs", tags=["reports"])
Identifier = Annotated[int, Field(gt=0)]
SeasonMetric = Literal["FLOWER_REVENUE", "SOLD_STEMS", "CUT_STEMS"]


class ReportParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Comparison(ReportParameters):
    years: list[Annotated[int, Field(ge=1900, le=2100)]] = Field(
        min_length=2, max_length=10
    )
    alignment: Literal["CALENDAR", "SEASON_DAY"]
    metric: Literal["FLOWER_REVENUE", "SOLD_STEMS"]

    @model_validator(mode="after")
    def distinct_years(self):
        if len(set(self.years)) != len(self.years):
            raise ValueError("Выберите разные сезоны")
        self.years = sorted(self.years)
        return self


class AnalyticsInput(ReportParameters):
    type: Literal["ANALYTICS"]
    start: date
    end: date
    view: Literal[
        "SALES",
        "VARIETIES",
        "CUSTOMERS",
        "BOUQUETS",
        "MATERIALS",
        "HARVEST",
        "PAYMENTS",
        "CHANNELS",
        "PREORDERS_RECOMMENDATIONS",
    ]
    group_by: Literal["day", "week", "month"] = "day"
    basis: Literal["completed", "created", "paid"] = "completed"
    mode: Literal["PER_PERIOD", "CUMULATIVE", "SEASON_COMPARISON"] = "PER_PERIOD"
    variety_id: Identifier | None = None
    customer_id: Identifier | None = None
    plot_id: Identifier | None = None
    kind: Literal["STEMS", "CUSTOM", "READY"] | None = None
    channel: Literal["WEB", "PHONE", "TELEGRAM", "IN_PERSON"] | None = None
    status: (
        Literal[
            "NEW",
            "AWAITING_PREPAYMENT",
            "CONFIRMED",
            "ASSEMBLING",
            "READY",
            "IN_DELIVERY",
            "COMPLETED",
            "CANCELLED",
        ]
        | None
    ) = None
    measures: list[str] | None = Field(default=None, max_length=24)
    comparison: Comparison | None = None

    @model_validator(mode="after")
    def validate_period(self):
        if not (
            1900 <= self.start.year <= self.end.year <= 2100
            and 0 <= (self.end - self.start).days <= 3660
        ):
            raise ValueError("Проверьте даты отчёта")
        if (self.mode == "SEASON_COMPARISON") != (self.comparison is not None):
            raise ValueError("Укажите сезоны для сравнения")
        return self


class PlanActualInput(ReportParameters):
    type: Literal["PLAN_ACTUAL"]
    plan_id: Identifier
    version: Identifier
    as_of: date
    metric: SeasonMetric
    variety_id: Identifier | None = None


ReportInput = Annotated[AnalyticsInput | PlanActualInput, Body(discriminator="type")]


def save_report(db: Session, *, owner_id: int, data, now: datetime):
    filters = data.model_dump(exclude_none=True)
    today = now.astimezone(IRKUTSK).date()
    if data.type == "PLAN_ACTUAL":
        filters["as_of"] = min(filters["as_of"], today)
        report = build_plan_actual(db, filters, today)
        filters.update(report.pop("normalized_filters", {}))
    else:
        report = build_analytics(db, filters, today)
        if data.measures:
            requested = set(data.measures)
            supported = {row["key"] for row in report["metrics"]}
            if not requested.issubset(supported):
                raise ValueError("Показатель недоступен для этого отчёта")
            report["metrics"] = [
                row for row in report["metrics"] if row["key"] in requested
            ]
    report_id = str(uuid4())
    expires = now + timedelta(hours=24)
    payload = jsonable_encoder(
        {
            **report,
            **document_context(db, filters, report),
            "id": report_id,
            "type": data.type,
            "generated_at": now,
            "expires_at": expires,
            "filters": filters,
        },
        custom_encoder={Decimal: str},
    )
    db.add(
        ReportRun(id=report_id, owner_id=owner_id, expires_at=expires, payload=payload)
    )
    db.commit()
    return payload


@router.post("", dependencies=[Depends(csrf)], status_code=201)
def generate(
    data: ReportInput,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    now = datetime.now(UTC)
    try:
        owner_id = seller.id
        db.execute(
            delete(ReportRun).where(
                ReportRun.owner_id == owner_id, ReportRun.expires_at <= now
            )
        )
        db.commit()
        # A report reads several tables. Use one transaction snapshot on PostgreSQL.
        bind = db.get_bind()
        if isinstance(bind, Engine) and bind.dialect.name == "postgresql":
            with Session(
                bind.execution_options(isolation_level="REPEATABLE READ")
            ) as reader:
                return save_report(reader, owner_id=owner_id, data=data, now=now)
        return save_report(db, owner_id=owner_id, data=data, now=now)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def owned_run(db: Session, id: UUID, owner_id: int) -> dict:
    run = db.scalar(
        select(ReportRun).where(
            ReportRun.id == str(id),
            ReportRun.owner_id == owner_id,
            ReportRun.expires_at > datetime.now(UTC),
        )
    )
    if run is None:
        raise HTTPException(404, "Отчёт не найден")
    return run.payload


@router.get("/{id}")
def retrieve(
    id: UUID, seller: User = Depends(require_seller), db: Session = Depends(get_db)
):
    return owned_run(db, id, seller.id)


@router.get("/{id}/{format}", dependencies=[Depends(export_slot)])
def export(
    id: UUID,
    format: Literal["pdf", "xlsx"],
    inline: bool = False,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    payload = owned_run(db, id, seller.id)
    db.commit()
    try:
        data = snapshot_pdf(payload) if format == "pdf" else snapshot_xlsx(payload)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(
        data,
        media_type="application/pdf"
        if format == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="report.{format}"',
        },
    )
