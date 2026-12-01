import argparse
import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import normalize_phone, passwords
from .db import SessionLocal
from .models import AuditEvent, AuthSession, PasswordRecovery, User


def reset_seller_password(
    db: Session, *, phone: str, password: str, reason: str
) -> None:
    reason = reason.strip()
    if not reason or len(reason) > 2000:
        raise ValueError("Укажите основание сброса длиной до 2000 символов")
    if len(password) < 8 or len(password) > 256:
        raise ValueError("Пароль должен содержать от 8 до 256 символов")
    user = db.scalar(
        select(User).where(User.phone == normalize_phone(phone)).with_for_update()
    )
    if not user or user.role != "SELLER":
        raise ValueError("Продавец не найден")
    user.password_hash = passwords.hash(password)
    for recovery in db.scalars(
        select(PasswordRecovery)
        .where(
            PasswordRecovery.user_id == user.id, PasswordRecovery.consumed.is_(False)
        )
        .with_for_update()
    ).all():
        recovery.consumed = True
    for session in db.scalars(
        select(AuthSession).where(AuthSession.user_id == user.id).with_for_update()
    ).all():
        session.revoked = True
    db.add(
        AuditEvent(
            actor_user_id=None,
            target_user_id=user.id,
            event="SELLER_PASSWORD_RESET",
            reason=reason,
        )
    )
    db.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Управление продавцом")
    parser.add_argument("phone")
    parser.add_argument("name", nargs="?")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="Сбросить пароль существующего продавца",
    )
    args = parser.parse_args()
    phone = normalize_phone(args.phone)
    if not args.reset_password and not args.name:
        parser.error("Для создания продавца укажите имя")
    reason = input("Основание сброса: ").strip() if args.reset_password else ""
    password = getpass.getpass("Пароль (от 8 до 256 символов): ")
    if not 8 <= len(password) <= 256:
        parser.error("Пароль должен содержать от 8 до 256 символов")
    if password != getpass.getpass("Повторите пароль: "):
        parser.error("Пароли не совпадают")
    with SessionLocal() as db:
        if args.reset_password:
            try:
                reset_seller_password(db, phone=phone, password=password, reason=reason)
            except ValueError as exc:
                parser.error(str(exc))
            print("Пароль продавца изменён; сессии отозваны")
            return
        if db.scalar(select(User).where(User.phone == phone)):
            parser.error("Номер уже существует")
        db.add(
            User(
                phone=phone,
                name=args.name,
                password_hash=passwords.hash(password),
                role="SELLER",
                phone_verified=True,
            )
        )
        db.commit()
    print("Продавец создан")


if __name__ == "__main__":
    main()
