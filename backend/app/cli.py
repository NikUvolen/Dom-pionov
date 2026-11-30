import argparse
import getpass

from sqlalchemy import select

from .auth import normalize_phone, passwords
from .db import SessionLocal
from .models import User


def main():
    parser = argparse.ArgumentParser(description="Управление продавцом")
    parser.add_argument("phone")
    parser.add_argument("name")
    args = parser.parse_args()
    phone = normalize_phone(args.phone)
    password = getpass.getpass("Пароль (не менее 8 символов): ")
    if len(password) < 8:
        parser.error("Пароль слишком короткий")
    with SessionLocal() as db:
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
