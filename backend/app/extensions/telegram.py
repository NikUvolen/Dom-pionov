"""Validated Telegram webhook and account ownership proof."""

import hashlib
import hmac
import os
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.auth import csrf, current_user, normalize_phone
from backend.app.db import get_db
from backend.app.models import Customer, User, Variety

from .models import TelegramDraft, TelegramLink, TelegramUpdate, TelegramVerification
from .outbox import enqueue

telegram_router = APIRouter()


def validate_contact(sender_id: int, contact: dict, expected_phone: str) -> None:
    if contact.get("user_id") != sender_id:
        raise ValueError("Нужен контакт отправителя")
    try:
        phone = normalize_phone(contact.get("phone_number", ""))
    except HTTPException as exc:
        raise ValueError("Некорректный номер контакта") from exc
    if phone != expected_phone:
        raise ValueError("Номер контакта не совпадает с аккаунтом")


def parse_order(text: str):
    from backend.app.schemas import CheckoutInput

    parts = text.split()
    if len(parts) not in (5, 7) or parts[0] != "/buy":
        raise ValueError(
            "Формат: /buy ID количество BUD или OPEN ГГГГ-ММ-ДД [упаковка-ID лента-ID]"
        )
    try:
        variety, quantity, stage, desired_date = (
            int(parts[1]),
            int(parts[2]),
            parts[3].upper(),
            parts[4],
        )
        packaging_id, ribbon_id = (
            (int(parts[5]), int(parts[6])) if len(parts) == 7 else (None, None)
        )
        return CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM" if packaging_id or ribbon_id else "STEMS",
                        "source": "CATALOG",
                        "flowers": [
                            {
                                "variety_id": variety,
                                "quantity": quantity,
                                "stage": stage,
                            }
                        ],
                        "packaging_id": packaging_id,
                        "ribbon_id": ribbon_id,
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": desired_date,
            }
        )
    except (ValueError, TypeError) as exc:
        raise ValueError("Некорректные параметры заказа") from exc


def accept_draft_quote(data, quote: dict, user_id: int) -> str:
    from backend.app.quote_token import sign_quote

    payload = data.model_dump(mode="json", exclude={"quote_token", "customer_id"})
    summary = {key: value for key, value in quote.items() if key != "resolved"}
    data.quote_token = sign_quote(payload, summary, user_id)
    return data.model_dump_json()


def delivery_payload(payload: dict, command: str):
    import shlex

    from backend.app.schemas import CheckoutInput

    parts = shlex.split(command)
    if len(parts) != 4 or parts[0] != "/taxi":
        raise ValueError('Формат: /taxi "Имя" +7номер "Адрес"')
    try:
        phone = normalize_phone(parts[2])
    except HTTPException as exc:
        raise ValueError("Некорректный телефон получателя") from exc
    return CheckoutInput.model_validate(
        {
            **payload,
            "fulfillment": "TAXI",
            "recipient_name": parts[1],
            "recipient_phone": phone,
            "address": parts[3],
        }
    )


def ready_payload(db: Session, command: str):
    from backend.app.models import BouquetTemplate, BouquetTemplateFlower
    from backend.app.schemas import CheckoutInput

    parts = command.split()
    if len(parts) != 3:
        raise ValueError("Формат: /ready ID_букета ГГГГ-ММ-ДД")
    template = db.get(BouquetTemplate, int(parts[1]))
    if not template or not template.active:
        raise ValueError("Букет недоступен")
    flowers = db.scalars(
        select(BouquetTemplateFlower).where(
            BouquetTemplateFlower.template_id == template.id
        )
    ).all()
    return CheckoutInput.model_validate(
        {
            "items": [
                {
                    "kind": "READY",
                    "source": "CATALOG",
                    "template_id": template.id,
                    "flowers": [
                        {
                            "variety_id": f.variety_id,
                            "stage": f.stage,
                            "quantity": f.quantity,
                        }
                        for f in flowers
                    ],
                }
            ],
            "fulfillment": "PICKUP",
            "desired_date": parts[2],
        }
    )


@telegram_router.post("/auth/verification", dependencies=[Depends(csrf)])
def create_verification(
    user: User = Depends(current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    now = datetime.now(UTC)
    recent = db.scalars(
        select(TelegramVerification)
        .where(
            TelegramVerification.user_id == user.id,
            TelegramVerification.consumed.is_(False),
        )
        .with_for_update()
    ).all()
    if sum(1 for row in recent if row.expires_at.replace(tzinfo=UTC) > now) >= 3:
        raise HTTPException(429, "Слишком много запросов на привязку")
    code = secrets.token_urlsafe(18)
    db.add(
        TelegramVerification(
            user_id=user.id,
            code_hash=hashlib.sha256(code.encode()).hexdigest(),
            expires_at=now + timedelta(minutes=10),
            consumed=False,
        )
    )
    db.commit()
    return {"code": code, "expires_in": 600}


@telegram_router.post("/telegram/webhook")
def webhook(
    update: dict,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    db: Session = Depends(get_db),  # noqa: B008
) -> dict:
    expected = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    if (
        not expected
        or not x_telegram_bot_api_secret_token
        or not hmac.compare_digest(expected, x_telegram_bot_api_secret_token)
    ):
        raise HTTPException(403, "Доступ запрещён")
    update_id = update.get("update_id")
    if not isinstance(update_id, int) or isinstance(update_id, bool):
        raise HTTPException(422, "Некорректное обновление")
    if db.get(TelegramUpdate, update_id):
        return {"ok": True}
    message = update.get("message") or {}
    sender = message.get("from") or {}
    chat = message.get("chat") or {}
    sender_id, chat_id = sender.get("id"), chat.get("id")
    db.add(TelegramUpdate(id=update_id))
    if (
        not isinstance(sender_id, int)
        or chat_id != sender_id
        or chat.get("type") != "private"
    ):
        db.commit()
        return {"ok": True}
    text = message.get("text", "")
    answer = None
    request_contact = False
    if isinstance(text, str) and text.startswith("/start "):
        digest = hashlib.sha256(text[7:].strip().encode()).hexdigest()
        verification = db.scalar(
            select(TelegramVerification)
            .where(TelegramVerification.code_hash == digest)
            .with_for_update()
        )
        now = datetime.now(UTC)
        if (
            verification
            and not verification.consumed
            and verification.expires_at.replace(tzinfo=UTC) > now
            and (verification.chat_id is None or verification.chat_id == str(chat_id))
        ):
            verification.chat_id = str(chat_id)
            request_contact = True
            answer = (
                "Отправьте свой контакт через кнопку Telegram для подтверждения номера."
            )
        else:
            answer = "Код недействителен или истёк."
    elif message.get("contact"):
        verification = db.scalar(
            select(TelegramVerification)
            .where(
                TelegramVerification.chat_id == str(chat_id),
                TelegramVerification.consumed.is_(False),
            )
            .order_by(TelegramVerification.id.desc())
            .with_for_update()
        )
        user = db.get(User, verification.user_id) if verification else None
        if (
            not verification
            or not user
            or verification.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
        ):
            answer = "Сначала запросите код привязки на сайте."
        else:
            try:
                validate_contact(sender_id, message["contact"], user.phone)
                linked = db.scalar(
                    select(TelegramLink).where(
                        (TelegramLink.user_id == user.id)
                        | (TelegramLink.telegram_id == str(sender_id))
                    )
                )
                if linked and (
                    linked.user_id != user.id or linked.telegram_id != str(sender_id)
                ):
                    raise ValueError("Аккаунт уже привязан")
                customer = db.scalar(
                    select(Customer)
                    .where(Customer.phone == user.phone)
                    .with_for_update()
                )
                if customer and customer.user_id not in (None, user.id):
                    raise ValueError("Номер уже принадлежит другому пользователю")
                if not linked:
                    db.add(
                        TelegramLink(
                            user_id=user.id,
                            telegram_id=str(sender_id),
                            chat_id=str(chat_id),
                        )
                    )
                verification.consumed = True
                user.phone_verified = True
                if customer:
                    customer.user_id, customer.phone_verified = user.id, True
                answer = "Номер подтверждён, аккаунт привязан."
            except ValueError:
                answer = (
                    "Не удалось подтвердить контакт. Отправьте контакт своего номера."
                )
    elif text == "/catalog":
        varieties = db.scalars(
            select(Variety)
            .where(Variety.active.is_(True))
            .order_by(Variety.name)
            .limit(30)
        ).all()
        answer = (
            "\n".join(f"{v.id}: {v.name}: {v.price} руб." for v in varieties)
            if varieties
            else "Каталог пока пуст."
        )
    elif isinstance(text, str) and (
        text.startswith(("/buy ", "/ready ", "/taxi ")) or text == "/confirm"
    ):
        from backend.app.order_service import calculate, create_order
        from backend.app.schemas import CheckoutInput

        link = db.scalar(
            select(TelegramLink).where(TelegramLink.telegram_id == str(sender_id))
        )
        user = db.get(User, link.user_id) if link else None
        if not user or not user.phone_verified:
            answer = "Сначала привяжите и подтвердите аккаунт на сайте."
        elif text.startswith(("/buy ", "/ready ", "/taxi ")):
            try:
                if text.startswith("/ready "):
                    data = ready_payload(db, text)
                elif text.startswith("/taxi "):
                    previous = db.get(TelegramDraft, str(sender_id))
                    if not previous or previous.expires_at.replace(
                        tzinfo=UTC
                    ) <= datetime.now(UTC):
                        raise ValueError(
                            "Сначала создайте букет командой /buy или /ready."
                        )
                    import json

                    data = delivery_payload(json.loads(previous.payload), text)
                else:
                    data = parse_order(text)
                quote = calculate(db, data, user)
                draft = db.get(TelegramDraft, str(sender_id))
                if not draft:
                    draft = TelegramDraft(
                        telegram_id=str(sender_id),
                        payload="",
                        quoted_total=0,
                        expires_at=datetime.now(UTC),
                    )
                    db.add(draft)
                draft.payload = accept_draft_quote(data, quote, user.id)
                draft.quoted_total = quote["total"]
                draft.expires_at = datetime.now(UTC) + timedelta(minutes=30)
                answer = f'Итого: {quote["total"]} руб.; предоплата: {quote["prepayment_required"]} руб. Получение: {"такси, тариф согласуем отдельно" if data.fulfillment == "TAXI" else "самовывоз"}. Для оформления /confirm. Для такси: /taxi "Имя" +7номер "Адрес"'
            except (ValueError, HTTPException) as exc:
                answer = str(exc.detail) if isinstance(exc, HTTPException) else str(exc)
        else:
            draft = db.scalar(
                select(TelegramDraft)
                .where(TelegramDraft.telegram_id == str(sender_id))
                .with_for_update()
            )
            if not draft or draft.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC):
                answer = "Подбор истёк. Создайте его командой /buy."
            else:
                try:
                    data = CheckoutInput.model_validate_json(draft.payload)
                    quote = calculate(db, data, user)
                    if quote["total"] != draft.quoted_total:
                        draft.quoted_total = quote["total"]
                        draft.payload = accept_draft_quote(data, quote, user.id)
                        answer = f"Цена изменилась: {quote['total']} руб. Для согласия снова отправьте /confirm."
                    else:
                        order = create_order(
                            db,
                            data,
                            user,
                            f"telegram:{update_id}",
                            channel="TELEGRAM",
                            commit=False,
                            quote_token=data.quote_token,
                        )
                        db.delete(draft)
                        answer = f"Заказ №{order.id} создан. Итого: {order.total} руб."
                except HTTPException as exc:
                    db.rollback()
                    db.add(TelegramUpdate(id=update_id))
                    if exc.status_code == 409 and str(exc.detail).startswith(
                        "Цена изменилась"
                    ):
                        draft = db.get(TelegramDraft, str(sender_id))
                        if draft:
                            current = calculate(db, data, user)
                            draft.payload = accept_draft_quote(data, current, user.id)
                            draft.quoted_total = current["total"]
                    answer = str(exc.detail)
    elif text == "/orders":
        from backend.app.models import Order

        link = db.scalar(
            select(TelegramLink).where(TelegramLink.telegram_id == str(sender_id))
        )
        customer = (
            db.scalar(select(Customer).where(Customer.user_id == link.user_id))
            if link
            else None
        )
        if not customer:
            answer = "Сначала привяжите аккаунт на сайте."
        else:
            orders = db.scalars(
                select(Order)
                .where(Order.customer_id == customer.id)
                .order_by(Order.id.desc())
                .limit(10)
            ).all()
            answer = (
                "\n".join(f"№{o.id}: {o.status}, {o.total} руб." for o in orders)
                if orders
                else "У вас пока нет заказов."
            )
    elif text == "/start":
        answer = "Дом пионов. Каталог: /catalog. Заказы: /orders. Заказ: /buy ID количество BUD или OPEN дата. Привязать аккаунт можно через сайт."
    if answer:
        enqueue(
            db,
            recipient=str(chat_id),
            text=answer,
            event_key=f"telegram-update:{update_id}",
            request_contact=request_contact,
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.get(TelegramUpdate, update_id):
            return {"ok": True}
        raise HTTPException(409, "Привязка уже существует") from None
    return {"ok": True}
