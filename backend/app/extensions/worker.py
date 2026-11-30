"""Persistent Telegram delivery; broker messages carry only outbox identifiers."""

import os
import random
from datetime import UTC, datetime, timedelta

import httpx
from celery import Celery
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from backend.app.db import SessionLocal

from .models import Outbox
from .outbox import claim

celery_app = Celery(
    "dom_pionov", broker=os.getenv("REDIS_URL", "redis://localhost:6379/0")
)
celery_app.conf.update(
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
    beat_schedule={"recover-outbox": {"task": "outbox.recover", "schedule": 60.0}},
)


def deliver(db: Session, event_id: int, *, token: str, client: httpx.Client) -> None:
    event = claim(
        db, now=datetime.now(UTC), lease=timedelta(minutes=2), event_id=event_id
    )
    if event is None:
        db.rollback()
        return
    lease_token, recipient, message, request_contact = (
        event.lease_token,
        event.recipient,
        event.text,
        event.request_contact,
    )
    db.commit()
    success_id = None
    permanent = False
    retry_after = None
    error = "Telegram недоступен"
    try:
        if not token:
            raise ValueError("Telegram token missing")
        payload: dict[str, object] = {"chat_id": recipient, "text": message}
        if request_contact:
            payload["reply_markup"] = {
                "keyboard": [
                    [{"text": "Поделиться контактом", "request_contact": True}]
                ],
                "resize_keyboard": True,
                "one_time_keyboard": True,
            }
        response = client.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json=payload,
            timeout=10,
        )
        data = response.json()
        if (
            response.is_success
            and data.get("ok")
            and isinstance(data.get("result", {}).get("message_id"), int)
        ):
            success_id = data["result"]["message_id"]
        else:
            permanent = response.status_code in (400, 403)
            retry_after = (
                data.get("parameters", {}).get("retry_after")
                if response.status_code == 429
                else None
            )
            error = f"Telegram HTTP {response.status_code}"
    except httpx.HTTPError, ValueError, TypeError:
        pass
    event = db.scalar(select(Outbox).where(Outbox.id == event_id).with_for_update())
    if not event or event.status != "SENDING" or event.lease_token != lease_token:
        db.rollback()
        return
    event.lease_until = None
    event.lease_token = None
    if success_id is not None:
        event.status = "SENT"
        event.telegram_message_id = success_id
        event.last_error = None
    elif permanent or event.attempts >= 5:
        event.status = "FAILED"
        event.last_error = error
    else:
        event.status = "RETRY"
        event.last_error = error
        delay = (
            int(retry_after)
            if isinstance(retry_after, int) and retry_after > 0
            else min(3600, 2**event.attempts * 30 + random.randint(0, 15))
        )
        event.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)
    db.commit()


@celery_app.task(name="outbox.send")
def send(event_id: int) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    with SessionLocal() as db, httpx.Client() as client:
        deliver(db, event_id, token=token or "", client=client)


@celery_app.task(name="outbox.recover")
def recover() -> int:
    now = datetime.now(UTC)
    with SessionLocal() as db:
        ids = db.scalars(
            select(Outbox.id)
            .where(
                or_(
                    and_(
                        Outbox.status.in_(["PENDING", "RETRY"]),
                        Outbox.next_attempt_at <= now,
                    ),
                    and_(Outbox.status == "SENDING", Outbox.lease_until < now),
                )
            )
            .limit(100)
        ).all()
    for event_id in ids:
        send.delay(event_id)
    return len(ids)


@celery_app.task(name="orders.expire_reservations")
def expire_reservations() -> None:
    from sqlalchemy import select

    from backend.app.expiry import expire_unpaid
    from backend.app.models import User

    with SessionLocal() as db:
        seller = db.scalar(
            select(User).where(User.role == "SELLER").order_by(User.id).limit(1)
        )
        if seller:
            expire_unpaid(db, seller)


celery_app.conf.beat_schedule["expire-reservations"] = {
    "task": "orders.expire_reservations",
    "schedule": 300.0,
}
