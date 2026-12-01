import logging

from kombu.exceptions import OperationalError as BrokerError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .extensions.models import TelegramLink
from .extensions.outbox import enqueue
from .models import Customer, Order

logger = logging.getLogger(__name__)


def order_event(db: Session, order: Order, event_key: str, text: str) -> int | None:
    customer = db.get(Customer, order.customer_id)
    if not customer or not customer.user_id:
        return None
    link = db.scalar(
        select(TelegramLink).where(TelegramLink.user_id == customer.user_id)
    )
    if not link or not link.notifications_enabled:
        return None
    event = enqueue(db, recipient=link.chat_id, text=text, event_key=event_key)
    db.flush()
    return event.id


def dispatch(event_id: int | None) -> None:
    if not event_id:
        return
    try:
        from .extensions.worker import send

        send.delay(event_id)
    except OSError, TimeoutError, ConnectionError, BrokerError:
        logger.warning(
            "Broker unavailable; outbox event %s will be recovered", event_id
        )


def seller_recipient() -> str | None:
    import os

    recipient = os.getenv("SELLER_TELEGRAM_CHAT_ID", "").strip()
    return recipient or None


def seller_event(db: Session, *, event_key: str, text: str) -> int | None:
    recipient = seller_recipient()
    if not recipient:
        return None
    event = enqueue(db, recipient=recipient, text=text, event_key=event_key)
    db.flush()
    return event.id
