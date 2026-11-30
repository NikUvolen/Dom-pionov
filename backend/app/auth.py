import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta

import jwt
import phonenumbers
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthAttempt, AuthSession, User

router = APIRouter(prefix="/auth", tags=["auth"])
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


def current_user(
    access_token: str | None = Cookie(default=None), db: Session = Depends(get_db)
) -> User:
    try:
        payload = jwt.decode(access_token or "", secret(), algorithms=["HS256"])
        session = db.get(AuthSession, int(payload["sid"]))
        user = db.get(User, int(payload["sub"]))
        if (
            not session
            or session.revoked
            or not user
            or session.user_id != user.id
            or session.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
        ):
            raise ValueError()
        return user
    except jwt.PyJWTError, ValueError, KeyError, TypeError:
        raise HTTPException(401, "Необходим вход") from None


def require_seller(user: User = Depends(current_user)) -> User:
    if user.role != "SELLER":
        raise HTTPException(403, "Недостаточно прав")
    return user


def csrf(
    request: Request,
    csrf_token: str | None = Cookie(default=None),
    x_csrf_token: str | None = Header(default=None),
) -> None:
    if (
        not csrf_token
        or not x_csrf_token
        or not secrets.compare_digest(csrf_token, x_csrf_token)
    ):
        raise HTTPException(403, "Ошибка проверки запроса")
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
    peer = request.client.host if request.client else "unknown"
    digest = hashlib.sha256(f"{operation}:{peer}:{phone}".encode()).hexdigest()
    recent = (
        db.scalar(
            select(func.count(AuthAttempt.id)).where(
                AuthAttempt.key_hash == digest,
                AuthAttempt.created_at >= datetime.now(UTC) - timedelta(minutes=15),
            )
        )
        or 0
    )
    if recent >= 5:
        raise HTTPException(429, "Слишком много попыток. Попробуйте позже")
    db.add(AuthAttempt(key_hash=digest))
    db.commit()


@router.post("/register", status_code=201)
def register(
    data: Registration,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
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


@router.post("/login")
def login(
    data: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:5173"
    ).split(","):
        raise HTTPException(403, "Недопустимый источник запроса")
    phone = normalize_phone(data.phone)
    check_attempts(db, request, "login", phone)
    user = db.scalar(select(User).where(User.phone == phone))
    if not user or not passwords.verify(data.password, user.password_hash):
        raise HTTPException(401, "Неверный телефон или пароль")
    issue(user, db, response)
    db.commit()
    return user_json(user)


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return user_json(user)


@router.post("/refresh", dependencies=[Depends(csrf)])
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict:
    session = db.scalar(
        select(AuthSession)
        .where(
            AuthSession.refresh_hash
            == hashlib.sha256((refresh_token or "").encode()).hexdigest()
        )
        .with_for_update()
    )
    if (
        not session
        or session.revoked
        or session.expires_at.replace(tzinfo=UTC) <= datetime.now(UTC)
    ):
        raise HTTPException(401, "Сессия истекла")
    user = db.get(User, session.user_id)
    session.revoked = True
    issue(user, db, response)
    db.commit()
    return user_json(user)


@router.post("/logout", dependencies=[Depends(csrf)])
def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict:
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.refresh_hash
            == hashlib.sha256((refresh_token or "").encode()).hexdigest()
        )
    )
    if session:
        session.revoked = True
        db.commit()
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token", path="/api/v1/auth")
    response.delete_cookie("csrf_token")
    return {"ok": True}
