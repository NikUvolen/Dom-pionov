"""Telegram HTTP contracts; transactional operations live in the shared service."""

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from backend.app.auth import csrf, current_user
from backend.app.db import get_db
from backend.app.models import User

from . import telegram_service
from .telegram_service import (
    accept_draft_quote,
    delivery_payload,
    parse_order,
    ready_payload,
    validate_contact,
)

__all__ = [
    "accept_draft_quote",
    "create_verification",
    "delivery_payload",
    "parse_order",
    "ready_payload",
    "telegram_router",
    "validate_contact",
    "webhook",
]
telegram_router = APIRouter()


@telegram_router.post("/auth/verification", dependencies=[Depends(csrf)])
def create_verification(
    user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    return telegram_service.create_verification(user, db)


@telegram_router.post("/telegram/webhook")
def webhook(
    update: dict,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    return telegram_service.webhook(update, x_telegram_bot_api_secret_token, db)
