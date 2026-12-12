import asyncio
import logging
import os
import secrets

import httpx
from fastapi import APIRouter, Header, HTTPException, Request

from .auth import telegram_begin, telegram_contact
from .db import SessionLocal

router = APIRouter(tags=["telegram"])
log = logging.getLogger(__name__)


async def handle(update: dict, client: httpx.AsyncClient, token: str):
    message = update.get("message") or {}
    sender = message.get("from") or {}
    telegram_id = sender.get("id")
    chat_id = (message.get("chat") or {}).get("id")
    if not telegram_id or not chat_id or chat_id != telegram_id:
        return
    message_text = message.get("text", "")
    if message_text.startswith("/start "):
        code = message_text.split(" ", 1)[1]
        ok = telegram_begin(telegram_id, code)
        text = (
            "Подтвердите номер телефона кнопкой ниже."
            if ok
            else "Ссылка входа недействительна или устарела. Начните вход заново на сайте."
        )
        reply = (
            {
                "keyboard": [
                    [{"text": "Поделиться номером телефона", "request_contact": True}]
                ],
                "resize_keyboard": True,
                "one_time_keyboard": True,
            }
            if ok
            else {"remove_keyboard": True}
        )
    elif "contact" in message:
        contact = message["contact"]
        name = " ".join(
            x for x in [sender.get("first_name"), sender.get("last_name")] if x
        )
        with SessionLocal() as db:
            ok = telegram_contact(
                telegram_id,
                contact.get("user_id"),
                contact.get("phone_number", ""),
                name,
                db,
            )
        text = (
            "Номер подтверждён. Вернитесь на сайт."
            if ok
            else "Не удалось подтвердить номер. Начните вход заново и отправьте свой контакт."
        )
        reply = {"remove_keyboard": True}
    else:
        return
    response = await client.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "reply_markup": reply},
    )
    response.raise_for_status()
    if not response.json().get("ok"):
        raise RuntimeError("Telegram не принял сообщение")


@router.post("/telegram/webhook")
async def webhook(
    request: Request, x_telegram_bot_api_secret_token: str | None = Header(default=None)
):
    secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if (
        not secret
        or not x_telegram_bot_api_secret_token
        or not secrets.compare_digest(secret, x_telegram_bot_api_secret_token)
        or not token
    ):
        raise HTTPException(403, "Недопустимый запрос")
    async with httpx.AsyncClient(timeout=15) as client:
        await handle(await request.json(), client, token)
    return {"ok": True}


async def polling():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token:
        log.error("Не задан токен Telegram")
        return
    offset = None
    async with httpx.AsyncClient(timeout=40) as client:
        while True:
            try:
                response = await client.get(
                    f"https://api.telegram.org/bot{token}/getUpdates",
                    params={
                        "timeout": 25,
                        "offset": offset,
                        "allowed_updates": '["message"]',
                    },
                )
                response.raise_for_status()
                data = response.json()
                if not data.get("ok"):
                    raise RuntimeError("Telegram не вернул обновления")
                for update in data.get("result", []):
                    await handle(update, client, token)
                    offset = update["update_id"] + 1
            except asyncio.CancelledError:
                raise
            except httpx.HTTPError, RuntimeError, ValueError, OSError:
                log.error("Ошибка получения обновлений Telegram")
                await asyncio.sleep(5)


async def notify_buyer(telegram_id: int, message: str):
    if os.getenv("TELEGRAM_NOTIFICATIONS", "true").lower() != "true":
        return
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token:
        log.warning("Уведомление не отправлено: не задан токен Telegram")
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": telegram_id, "text": message},
            )
            response.raise_for_status()
            if not response.json().get("ok"):
                raise RuntimeError("Telegram не принял сообщение")
    except httpx.HTTPError, RuntimeError:
        log.error("Не удалось отправить уведомление Telegram")
