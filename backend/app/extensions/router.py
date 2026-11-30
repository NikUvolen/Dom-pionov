from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth import csrf, require_seller
from backend.app.db import get_db

from .export_lock import export_guard
from .exports import export_pdf, export_xlsx
from .imports import import_rows, validate_rows
from .models import Outbox
from .reports import build_report

router = APIRouter(prefix="/admin", dependencies=[Depends(require_seller)])


def report_data(
    start: date,
    end: date,
    basis: Literal["completed", "created", "paid"] = "completed",
    view: Literal["sales", "orders", "payments"] = "sales",
    group_by: Literal["day", "week", "month"] = "day",
    channel: str | None = None,
    status: str | None = None,
    customer_id: int | None = None,
    variety_id: int | None = None,
    kind: str | None = None,
    plot_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    try:
        payload = build_report(
            db,
            start=start,
            end=end,
            basis=basis,
            view=view,
            group_by=group_by,
            channel=channel,
            status=status,
            customer_id=customer_id,
            variety_id=variety_id,
            kind=kind,
            plot_id=plot_id,
        )
        db.commit()  # Release the read transaction before serializing or rendering.
        return payload
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/reports")
def report(data: dict = Depends(report_data)) -> dict:  # noqa: B008
    return data


def export_slot(db: Annotated[Session, Depends(get_db)]):
    with export_guard(db.get_bind()):
        yield


@router.get("/reports/export", dependencies=[Depends(export_slot)])
def report_export(
    format: Literal["pdf", "xlsx"],
    data: dict = Depends(report_data),  # noqa: B008
) -> Response:
    try:
        content = export_pdf(data) if format == "pdf" else export_xlsx(data)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(
        content,
        media_type="application/pdf"
        if format == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="report.{format}"'},
    )


class ImportRequest(BaseModel):
    source: str = Field(min_length=1, max_length=200)
    rows: list[dict] = Field(max_length=10000)


@router.post("/imports/preview", dependencies=[Depends(csrf)])
def preview(data: ImportRequest) -> dict:
    try:
        rows = validate_rows(data.rows)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"source": data.source, "rows": rows, "count": len(rows)}


@router.post("/imports/commit", dependencies=[Depends(csrf)])
def commit_import(data: ImportRequest, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    try:
        count = import_rows(db, data.source, data.rows)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Импорт изменился, повторите запрос") from exc
    return {"created": count, "duplicates": len(data.rows) - count}


@router.get("/notifications")
def notifications(db: Session = Depends(get_db)) -> list[dict]:  # noqa: B008
    rows = db.scalars(select(Outbox).order_by(Outbox.id.desc()).limit(200)).all()
    return [
        {
            "id": r.id,
            "status": r.status,
            "attempts": r.attempts,
            "last_error": r.last_error,
            "created_at": r.created_at,
            "next_attempt_at": r.next_attempt_at,
        }
        for r in rows
    ]


@router.post("/notifications/{event_id}/retry", dependencies=[Depends(csrf)])
def retry(event_id: int, db: Session = Depends(get_db)) -> dict:  # noqa: B008
    event = db.scalar(select(Outbox).where(Outbox.id == event_id).with_for_update())
    if event is None:
        raise HTTPException(404, "Уведомление не найдено")
    if event.status != "FAILED":
        raise HTTPException(409, "Повтор доступен только для сообщения с ошибкой")
    event.status = "RETRY"
    event.attempts = 0
    event.next_attempt_at = datetime.now(UTC)
    db.commit()
    return {"id": event.id, "status": event.status}
