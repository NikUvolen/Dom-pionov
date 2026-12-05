from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth import csrf, require_seller
from backend.app.db import get_db

from .export_lock import export_guard
from .exports import export_pdf, export_xlsx
from .imports import commit_import_rows, validate_rows
from .notification_service import list_notifications, retry_notification
from .reports import build_report

router = APIRouter(prefix="/admin", dependencies=[Depends(require_seller)])


def report_data(
    start: date,
    end: date,
    basis: Literal["completed", "created", "paid"] = "completed",
    view: Literal["sales", "orders", "payments", "plan"] = "sales",
    group_by: Literal["day", "week", "month"] = "day",
    channel: str | None = None,
    status: str | None = None,
    customer_id: int | None = None,
    variety_id: int | None = None,
    kind: str | None = None,
    plot_id: int | None = None,
    plan_id: int | None = None,
    version: int | None = None,
    db: Session = Depends(get_db),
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
            plan_id=plan_id,
            version=version,
        )
        db.commit()  # Release the read transaction before serializing or rendering.
        return payload
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/reports")
def report(data: dict = Depends(report_data)) -> dict:
    return data


def export_slot(db: Annotated[Session, Depends(get_db)]):
    with export_guard(db.get_bind()):
        yield


@router.get("/reports/export", dependencies=[Depends(export_slot)])
def report_export(
    format: Literal["pdf", "xlsx"],
    data: dict = Depends(report_data),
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
def commit_import(data: ImportRequest, db: Session = Depends(get_db)) -> dict:
    try:
        count = commit_import_rows(db, data.source, data.rows)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Импорт изменился, повторите запрос") from exc
    return {"created": count, "duplicates": len(data.rows) - count}


@router.get("/notifications")
def notifications(db: Session = Depends(get_db)) -> list[dict]:
    return list_notifications(db)


@router.post("/notifications/{event_id}/retry", dependencies=[Depends(csrf)])
def retry(event_id: int, db: Session = Depends(get_db)) -> dict:
    return retry_notification(db, event_id)
