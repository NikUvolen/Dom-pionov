"""Development-only aiogram polling. Disable the webhook before using this command."""

import asyncio
import os

from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db import SessionLocal

from .models import TelegramUpdate
from .telegram import webhook


def next_offset(db: Session) -> int:
    latest = db.scalar(select(func.max(TelegramUpdate.id)))
    return latest + 1 if latest is not None else 0


def process(payload: dict, secret: str) -> None:
    with SessionLocal() as db:
        webhook(payload, x_telegram_bot_api_secret_token=secret, db=db)


async def main() -> None:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    secret = os.environ["TELEGRAM_WEBHOOK_SECRET"]
    if not token or not secret:
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET")
    async with Bot(token=token) as bot:
        info = await bot.get_webhook_info()
        if info.url:
            raise RuntimeError("Disable the active webhook before development polling")
        while True:
            with SessionLocal() as db:
                offset = next_offset(db)
            for update in await bot.get_updates(
                offset=offset, timeout=30, allowed_updates=["message"]
            ):
                await asyncio.to_thread(
                    process,
                    update.model_dump(mode="json", by_alias=True, exclude_none=True),
                    secret,
                )


if __name__ == "__main__":
    asyncio.run(main())
