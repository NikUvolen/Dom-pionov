"""Seller notification operations and their transactions."""

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Outbox


def list_notifications(db: Session) -> list[dict]:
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


def retry_notification(db: Session, event_id: int) -> dict:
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
