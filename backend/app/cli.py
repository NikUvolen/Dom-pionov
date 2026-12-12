import argparse
import getpass

from sqlalchemy import select

from .auth import normalize_phone, passwords
from .db import SessionLocal
from .models import User


def main():
    parser = argparse.ArgumentParser(description="Создание учётной записи владельца")
    parser.add_argument("command", choices=["create-seller"])
    parser.add_argument("--phone", required=True)
    parser.add_argument("--name", default="Владелец")
    args = parser.parse_args()
    phone = normalize_phone(args.phone)
    password = getpass.getpass("Пароль: ")
    if len(password) < 10:
        raise SystemExit("Пароль должен содержать не менее 10 символов")
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.phone == phone)):
            raise SystemExit("Этот телефон уже зарегистрирован")
        db.add(
            User(
                phone=phone,
                name=args.name,
                role="SELLER",
                password_hash=passwords.hash(password),
                telegram_id=None,
                is_active=True,
            )
        )
        db.commit()
    print("Учётная запись владельца создана")


if __name__ == "__main__":
    main()
