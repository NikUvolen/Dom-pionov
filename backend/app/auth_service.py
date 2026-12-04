import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta

import jwt
import phonenumbers
from fastapi import HTTPException, Request, Response
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import AuthAttempt, AuthSession, User

passwords = PasswordHash.recommended()


def secret() -> str:
    value = os.getenv("SECRET_KEY", "")
    if len(value) < 32:
        raise RuntimeError("SECRET_KEY must be at least 32 characters")
    return value


def normalize_phone(value: str) -> str:
    try:
        phone = phonenumbers.parse(value, "RU")
        if not phonenumbers.is_valid_number(phone):
            raise ValueError()
        return phonenumbers.format_number(phone, phonenumbers.PhoneNumberFormat.E164)
    except ValueError, phonenumbers.NumberParseException:
        raise HTTPException(422, "Некорректный номер телефона") from None


class Credentials(BaseModel):
    phone: str
    password: str = Field(min_length=8, max_length=256)


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=200)


def user_json(user: User) -> dict:
    return {
        "id": user.id,
        "phone": user.phone,
        "name": user.name,
        "role": user.role,
        "phone_verified": user.phone_verified,
    }


def current_user(access_token: str | None, db: Session) -> User:
    try:
        payload = jwt.decode(access_token or "", secret(), algorithms=["HS256"])
        session = db.get(AuthSession, int(payload["sid"]))
        user = db.get(User, int(payload["sub"]))
        if (
            not session
            or session.revoked
            or (not user)
            or (session.user_id != user.id)
            or (session.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC))
        ):
            raise ValueError()
        return user
    except jwt.PyJWTError, ValueError, KeyError, TypeError:
        raise HTTPException(401, "Необходим вход") from None


def optional_current_user(access_token: str | None, db: Session) -> User | None:
    if not access_token:
        return None
    return current_user(access_token=access_token, db=db)


def require_seller(user: User) -> User:
    if user.role != "SELLER":
        raise HTTPException(403, "Недостаточно прав")
    return user


def csrf(request: Request, csrf_token: str | None, x_csrf_token: str | None) -> None:
    if (
        not csrf_token
        or not x_csrf_token
        or (not secrets.compare_digest(csrf_token, x_csrf_token))
    ):
        raise HTTPException(403, "Ошибка проверки запроса")
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(","):
        raise HTTPException(403, "Недопустимый источник запроса")


def optional_csrf(
    request: Request,
    access_token: str | None,
    csrf_token: str | None,
    x_csrf_token: str | None,
) -> None:
    if access_token or csrf_token:
        csrf(request=request, csrf_token=csrf_token, x_csrf_token=x_csrf_token)
        return
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(","):
        raise HTTPException(403, "Недопустимый источник запроса")


def issue(user: User, db: Session, response: Response) -> None:
    token = secrets.token_urlsafe(48)
    session = AuthSession(
        user_id=user.id,
        refresh_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=datetime.now(UTC) + timedelta(days=30),
    )
    db.add(session)
    db.flush()
    access = jwt.encode(
        {
            "sub": str(user.id),
            "sid": session.id,
            "exp": datetime.now(UTC) + timedelta(minutes=15),
        },
        secret(),
        algorithm="HS256",
    )
    secure = os.getenv("COOKIE_SECURE", "true").lower() == "true"
    response.set_cookie(
        "access_token",
        access,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=900,
    )
    response.set_cookie(
        "refresh_token",
        token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=2592000,
        path="/api/v1/auth",
    )
    response.set_cookie(
        "csrf_token",
        secrets.token_urlsafe(32),
        secure=secure,
        samesite="lax",
        max_age=2592000,
    )


def check_attempts(db: Session, request: Request, operation: str, phone: str) -> None:
    from sqlalchemy import text

    peer = request.client.host if request.client else "unknown"
    keys = [
        (hashlib.sha256(f"{operation}:ip:{peer}".encode()).hexdigest(), 30),
        (hashlib.sha256(f"{operation}:phone:{phone}".encode()).hexdigest(), 5),
    ]
    if db.bind and db.bind.dialect.name == "postgresql":
        for digest, _ in sorted(keys):
            lock_key = int.from_bytes(bytes.fromhex(digest[:16]), "big", signed=True)
            db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
    since = datetime.now(UTC) - timedelta(minutes=15)
    for digest, limit in keys:
        recent = (
            db.scalar(
                select(func.count(AuthAttempt.id)).where(
                    AuthAttempt.key_hash == digest, AuthAttempt.created_at >= since
                )
            )
            or 0
        )
        if recent >= limit:
            raise HTTPException(429, "Слишком много попыток. Попробуйте позже")
    for digest, _ in keys:
        db.add(AuthAttempt(key_hash=digest))
    db.commit()


def register(
    data: Registration, request: Request, response: Response, db: Session
) -> dict:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(","):
        raise HTTPException(403, "Недопустимый источник запроса")
    phone = normalize_phone(data.phone)
    check_attempts(db, request, "register", phone)
    if db.scalar(select(User).where(User.phone == phone)):
        raise HTTPException(409, "Номер уже зарегистрирован")
    user = User(
        phone=phone,
        name=data.name,
        password_hash=passwords.hash(data.password),
        role="BUYER",
        phone_verified=False,
    )
    db.add(user)
    db.flush()
    issue(user, db, response)
    db.commit()
    return user_json(user)


def login(data: Credentials, request: Request, response: Response, db: Session) -> dict:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(","):
        raise HTTPException(403, "Недопустимый источник запроса")
    phone = normalize_phone(data.phone)
    check_attempts(db, request, "login", phone)
    user = db.scalar(
        select(User)
        .where(User.phone == phone)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not user or not passwords.verify(data.password, user.password_hash):
        raise HTTPException(401, "Неверный телефон или пароль")
    issue(user, db, response)
    db.commit()
    return user_json(user)


def me(user: User) -> dict:
    return user_json(user)


def _locked_session(
    db: Session, refresh_token: str | None
) -> tuple[User | None, AuthSession | None]:
    digest = hashlib.sha256((refresh_token or "").encode()).hexdigest()
    user_id = db.scalar(
        select(AuthSession.user_id).where(AuthSession.refresh_hash == digest)
    )
    if user_id is None:
        return None, None
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    session = db.scalar(
        select(AuthSession)
        .where(AuthSession.refresh_hash == digest, AuthSession.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return user, session


def refresh(response: Response, refresh_token: str | None, db: Session) -> dict:
    user, session = _locked_session(db, refresh_token)
    if (
        not user
        or not session
        or session.revoked
        or session.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
    ):
        raise HTTPException(401, "Сессия истекла")
    session.revoked = True
    issue(user, db, response)
    db.commit()
    return user_json(user)


def logout(response: Response, refresh_token: str | None, db: Session) -> dict:
    _, session = _locked_session(db, refresh_token)
    if session:
        session.revoked = True
        db.commit()
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/api/v1/auth")
    response.delete_cookie("csrf_token")
    return {"ok": True}


class RecoveryRequest(BaseModel):
    phone: str


class RecoveryComplete(BaseModel):
    token: str = Field(min_length=32, max_length=200)
    password: str = Field(min_length=8, max_length=256)


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(","):
        raise HTTPException(403, "Недопустимый источник запроса")


def request_recovery(data: RecoveryRequest, request: Request, db: Session) -> dict:
    from .events import dispatch
    from .extensions.models import TelegramLink
    from .extensions.outbox import enqueue
    from .models import PasswordRecovery

    check_origin(request)
    try:
        phone = normalize_phone(data.phone)
    except HTTPException:
        return {"detail": "Если доступен подтверждённый канал, инструкция отправлена"}
    check_attempts(db, request, "recovery", phone)
    user = db.scalar(
        select(User)
        .where(User.phone == phone, User.phone_verified.is_(True))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    link = (
        db.scalar(select(TelegramLink).where(TelegramLink.user_id == user.id))
        if user
        else None
    )
    event_id = None
    if user and link:
        token = secrets.token_urlsafe(48)
        db.add(
            PasswordRecovery(
                user_id=user.id,
                token_hash=hashlib.sha256(token.encode()).hexdigest(),
                expires_at=datetime.now(UTC) + timedelta(minutes=15),
            )
        )
        base = os.getenv("PUBLIC_APP_URL", "").rstrip("/")
        if base:
            event = enqueue(
                db,
                recipient=link.chat_id,
                text=f"Для восстановления пароля откройте {base}/recover#token={token}",
                event_key=f"recovery:{hashlib.sha256(token.encode()).hexdigest()}",
            )
            db.flush()
            event_id = event.id
        db.commit()
        dispatch(event_id)
    return {"detail": "Если доступен подтверждённый канал, инструкция отправлена"}


def complete_recovery(data: RecoveryComplete, request: Request, db: Session) -> dict:
    from .models import PasswordRecovery

    check_origin(request)
    digest = hashlib.sha256(data.token.encode()).hexdigest()
    user_id = db.scalar(
        select(PasswordRecovery.user_id).where(PasswordRecovery.token_hash == digest)
    )
    if user_id is None:
        raise HTTPException(400, "Ссылка недействительна или истекла")
    user = db.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    row = db.scalar(
        select(PasswordRecovery)
        .where(
            PasswordRecovery.token_hash == digest, PasswordRecovery.user_id == user_id
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not user
        or not row
        or row.consumed
        or row.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
    ):
        raise HTTPException(400, "Ссылка недействительна или истекла")
    user.password_hash = passwords.hash(data.password)
    for recovery in db.scalars(
        select(PasswordRecovery)
        .where(
            PasswordRecovery.user_id == user.id, PasswordRecovery.consumed.is_(False)
        )
        .order_by(PasswordRecovery.id)
        .with_for_update()
    ).all():
        recovery.consumed = True
    for session in db.scalars(
        select(AuthSession).where(AuthSession.user_id == user.id).with_for_update()
    ).all():
        session.revoked = True
    db.commit()
    return {"detail": "Пароль изменён, войдите снова"}
