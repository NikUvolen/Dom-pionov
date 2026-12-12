import hashlib
import os
import secrets
import time
from datetime import UTC, datetime, timedelta
from threading import RLock

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from pwdlib import PasswordHash
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Customer, User, UserSession

router = APIRouter(prefix="/auth", tags=["auth"])
passwords = PasswordHash.recommended()
_lock = RLock()
_challenges: dict[str, dict] = {}
_pending: dict[int, str] = {}
_attempts: dict[str, list[float]] = {}


def _hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def normalize_phone(phone: str) -> str:
    import phonenumbers

    try:
        number = phonenumbers.parse(phone, "RU")
        if not phonenumbers.is_valid_number(number):
            raise ValueError()
        return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    except phonenumbers.NumberParseException, ValueError:
        raise HTTPException(422, "Введите корректный номер телефона") from None


def user_json(user: User) -> dict:
    username = os.getenv("TELEGRAM_BOT_USERNAME", "").lstrip("@")
    return {
        "id": user.id,
        "name": user.name,
        "phone": user.phone,
        "role": user.role,
        "telegram_linked": bool(user.telegram_id),
        "telegram_url": f"https://t.me/{username}" if username else None,
    }


def _cookie(response: Response, key: str, value: str, *, http_only: bool) -> None:
    response.set_cookie(
        key,
        value,
        max_age=30 * 24 * 3600,
        httponly=http_only,
        secure=os.getenv("COOKIE_SECURE", "true").lower() == "true",
        samesite="lax",
        path="/",
    )


def issue(response: Response, db: Session, user: User) -> dict:
    token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=user.id,
            token_hash=_hash(token),
            expires_at=datetime.now(UTC) + timedelta(days=30),
            revoked=False,
        )
    )
    db.commit()
    _cookie(response, "session", token, http_only=True)
    _cookie(response, "csrf_token", secrets.token_urlsafe(32), http_only=False)
    return user_json(user)


def optional_user(
    session: str | None = Cookie(default=None), db: Session = Depends(get_db)
) -> User | None:
    if not session:
        return None
    row = db.scalar(
        select(UserSession).where(
            UserSession.token_hash == _hash(session),
            UserSession.revoked.is_(False),
            UserSession.expires_at > datetime.now(UTC),
        )
    )
    user = db.get(User, row.user_id) if row else None
    return user if user and user.is_active else None


def current_user(user: User | None = Depends(optional_user)) -> User:
    if not user:
        raise HTTPException(401, "Требуется вход")
    return user


def require_seller(user: User = Depends(current_user)) -> User:
    if user.role != "SELLER":
        raise HTTPException(403, "Недостаточно прав")
    return user


def csrf(
    request: Request,
    x_csrf_token: str | None = Header(default=None),
    csrf_token: str | None = Cookie(default=None),
) -> None:
    origin = request.headers.get("origin")
    allowed = {
        x.strip().rstrip("/")
        for x in os.getenv("ALLOWED_ORIGINS", "").split(",")
        if x.strip()
    }
    if origin and allowed and origin.rstrip("/") not in allowed:
        raise HTTPException(403, "Недопустимый источник запроса")
    if (
        not csrf_token
        or not x_csrf_token
        or not secrets.compare_digest(csrf_token, x_csrf_token)
    ):
        raise HTTPException(403, "Ошибка проверки запроса")


class Login(BaseModel):
    phone: str
    password: str


class Register(BaseModel):
    name: str
    phone: str
    password: str


MIN_BUYER_PASSWORD = 8


@router.post("/register")
def register(
    data: Register, request: Request, response: Response, db: Session = Depends(get_db)
):
    key = request.client.host if request.client else "unknown"
    with _lock:
        now = time.time()
        tries = [v for v in _attempts.get(key, []) if v > now - 900]
        if len(tries) >= 10:
            raise HTTPException(429, "Слишком много попыток. Попробуйте позже")
        tries.append(now)
        _attempts[key] = tries
    phone = normalize_phone(data.phone)
    name = " ".join(data.name.split())
    if not name:
        raise HTTPException(422, "Укажите имя")
    if len(name) > 200:
        raise HTTPException(422, "Имя слишком длинное")
    if len(data.password) < MIN_BUYER_PASSWORD:
        raise HTTPException(
            422, f"Пароль должен содержать не менее {MIN_BUYER_PASSWORD} символов"
        )
    if db.scalar(select(User).where(User.phone == phone)):
        raise HTTPException(409, "Этот номер телефона уже зарегистрирован")
    user = User(
        phone=phone,
        name=name,
        role="BUYER",
        password_hash=passwords.hash(data.password),
        telegram_id=None,
        is_active=True,
    )
    db.add(user)
    db.flush()
    customer = db.scalar(select(Customer).where(Customer.phone == phone))
    if customer and customer.user_id is None:
        customer.user_id = user.id
    elif not customer:
        db.add(Customer(user_id=user.id, name=name, phone=phone))
    db.commit()
    with _lock:
        _attempts.pop(key, None)
    return issue(response, db, user)


@router.post("/login")
def login(
    data: Login, request: Request, response: Response, db: Session = Depends(get_db)
):
    key = request.client.host if request.client else "unknown"
    with _lock:
        now = time.time()
        tries = [v for v in _attempts.get(key, []) if v > now - 900]
        if len(tries) >= 10:
            raise HTTPException(429, "Слишком много попыток. Попробуйте позже")
        tries.append(now)
        _attempts[key] = tries
    try:
        phone = normalize_phone(data.phone)
    except HTTPException:
        raise HTTPException(401, "Неверный номер телефона или пароль") from None
    user = db.scalar(select(User).where(User.phone == phone, User.is_active.is_(True)))
    if (
        not user
        or not user.password_hash
        or not passwords.verify(data.password, user.password_hash)
    ):
        raise HTTPException(401, "Неверный номер телефона или пароль")
    with _lock:
        _attempts.pop(key, None)
    return issue(response, db, user)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_json(user)


@router.post("/logout", dependencies=[Depends(csrf)])
def logout(
    response: Response,
    session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    row = (
        db.scalar(select(UserSession).where(UserSession.token_hash == _hash(session)))
        if session
        else None
    )
    if row:
        row.revoked = True
        db.commit()
    response.delete_cookie("session", path="/")
    response.delete_cookie("csrf_token", path="/")
    return {"ok": True}


class Check(BaseModel):
    token: str


@router.post("/telegram/start")
def telegram_start():
    username = os.getenv("TELEGRAM_BOT_USERNAME", "").lstrip("@")
    if not username:
        raise HTTPException(503, "Вход через Telegram временно недоступен")
    token, code = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with _lock:
        now = time.time()
        for k, v in list(_challenges.items()):
            if v["expires"] < now:
                _challenges.pop(k, None)
        for telegram_id, pending_code in list(_pending.items()):
            if pending_code not in _challenges:
                _pending.pop(telegram_id, None)
        _challenges[code] = {
            "token_hash": _hash(token),
            "expires": now + 600,
            "user_id": None,
        }
    return {"url": f"https://t.me/{username}?start={code}", "token": token}


@router.post("/telegram/check")
def telegram_check(data: Check, response: Response, db: Session = Depends(get_db)):
    token_hash = _hash(data.token)
    with _lock:
        found = next(
            (
                (code, v)
                for code, v in _challenges.items()
                if secrets.compare_digest(v["token_hash"], token_hash)
                and v["expires"] >= time.time()
            ),
            None,
        )
        if not found:
            raise HTTPException(410, "Срок входа истёк, начните заново")
        code, challenge = found
        if not challenge["user_id"]:
            return {"user": None}
        user = db.get(User, challenge["user_id"])
        if not user or not user.is_active:
            raise HTTPException(403, "Учётная запись недоступна")
        _challenges.pop(code, None)
    return {"user": issue(response, db, user)}


def telegram_begin(telegram_id: int, code: str) -> bool:
    with _lock:
        entry = _challenges.get(code)
        if not entry or entry["expires"] < time.time() or entry["user_id"] is not None:
            return False
        _pending[telegram_id] = code
        return True


def telegram_contact(
    telegram_id: int, contact_user_id: int | None, phone: str, name: str, db: Session
) -> bool:
    if not contact_user_id or contact_user_id != telegram_id:
        return False
    try:
        phone = normalize_phone(phone)
    except HTTPException:
        return False
    with _lock:
        code = _pending.get(telegram_id)
        challenge = _challenges.get(code or "")
        if (
            not challenge
            or challenge["expires"] < time.time()
            or challenge["user_id"] is not None
        ):
            return False
        user = db.scalar(select(User).where(User.telegram_id == telegram_id))
        if user and (user.phone != phone or user.role != "BUYER" or not user.is_active):
            return False
        other = db.scalar(select(User).where(User.phone == phone))
        if other and (
            other.role != "BUYER"
            or not other.is_active
            or other.telegram_id not in (None, telegram_id)
        ):
            return False
        user = user or other
        if user is None:
            user = User(
                phone=phone,
                name=name[:200] or "Покупатель",
                role="BUYER",
                telegram_id=telegram_id,
                password_hash=None,
                is_active=True,
            )
            db.add(user)
            db.flush()
            customer = db.scalar(select(Customer).where(Customer.phone == phone))
            if customer and customer.user_id is None:
                customer.user_id = user.id
            elif not customer:
                db.add(Customer(user_id=user.id, name=user.name, phone=phone))
        else:
            user.telegram_id = telegram_id
        db.commit()
        challenge["user_id"] = user.id
        _pending.pop(telegram_id, None)
        return True
