"""Development/proxy-aware aiogram polling. Disable the webhook before using this command."""

import asyncio
import os

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiohttp import ClientSession
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.db import SessionLocal

from .models import TelegramUpdate
from .telegram import webhook


class ProxyEnvSession(AiohttpSession):
    """AiohttpSession honoring HTTPS_PROXY / HTTP_PROXY environment variables."""

    async def create_session(self) -> ClientSession:
        if self._should_reset_connector:
            await self.close()
        if self._session is None or self._session.closed:
            self._session = ClientSession(
                connector=self._connector_type(**self._connector_init),
                headers={"User-Agent": "dom-pionov-bot"},
                trust_env=True,
            )
            self._should_reset_connector = False
        return self._session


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
    async with Bot(token=token, session=ProxyEnvSession()) as bot:
        info = await bot.get_webhook_info()
        if info.url:
            raise RuntimeError("Disable the active webhook before polling")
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
