from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .extensions.models import TelegramLink


def get_preferences(db: Session, user_id: int) -> dict[str, bool]:
    link = db.scalar(select(TelegramLink).where(TelegramLink.user_id == user_id))
    return {
        "linked": link is not None,
        "enabled": bool(link and link.notifications_enabled),
    }


def set_preferences(db: Session, user_id: int, enabled: bool) -> dict[str, bool]:
    link = db.scalar(
        select(TelegramLink)
        .where(TelegramLink.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not link:
        raise HTTPException(409, "Сначала привяжите Telegram")
    link.notifications_enabled = enabled
    db.commit()
    return {"linked": True, "enabled": enabled}
