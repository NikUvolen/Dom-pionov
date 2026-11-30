from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .models import Outbox


def enqueue(
    db: Session,
    *,
    recipient: str,
    text: str,
    event_key: str,
    request_contact: bool = False,
) -> Outbox:
    event = Outbox(
        recipient=recipient,
        text=text,
        event_key=event_key,
        request_contact=request_contact,
        status="PENDING",
        attempts=0,
        next_attempt_at=datetime.now(UTC),
    )
    db.add(event)
    return event


def claim(
    db: Session, *, now: datetime, lease: timedelta, event_id: int | None = None
) -> Outbox | None:
    stmt = select(Outbox).where(
        or_(
            and_(
                Outbox.status.in_(["PENDING", "RETRY"]), Outbox.next_attempt_at <= now
            ),
            and_(Outbox.status == "SENDING", Outbox.lease_until < now),
        )
    )
    if event_id is not None:
        stmt = stmt.where(Outbox.id == event_id)
    event = db.scalar(
        stmt.order_by(Outbox.id).with_for_update(skip_locked=True).limit(1)
    )
    if event:
        event.status = "SENDING"
        event.lease_until = now + lease
        event.lease_token = str(uuid4())
        event.attempts += 1
        db.flush()
    return event
