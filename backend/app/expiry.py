from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .inventory_lock import lock_inventory
from .models import Order, Setting, User
from .order_service import paid_total, transition


def expire_unpaid(db: Session, actor: User, *, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    settings = db.get(Setting, 1)
    threshold = now - timedelta(hours=settings.reservation_hours if settings else 24)
    candidates = db.scalars(
        select(Order.id)
        .where(Order.status == "AWAITING_PREPAYMENT", Order.created_at <= threshold)
        .order_by(Order.id)
    ).all()
    count = 0
    for order_id in candidates:
        lock_inventory(db)
        order = db.scalar(
            select(Order).where(Order.id == order_id).with_for_update(skip_locked=True)
        )
        if (
            not order
            or order.status != "AWAITING_PREPAYMENT"
            or paid_total(db, order.id) > 0
        ):
            db.rollback()
            continue
        transition(db, order, "CANCELLED", actor, "Истёк срок неоплаченного резерва")
        count += 1
    return count
