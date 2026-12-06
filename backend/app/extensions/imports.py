from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import LegacySale


def validate_rows(rows: list[dict]) -> list[dict]:
    result = []
    for row in rows:
        source_id, variety = (
            str(row.get("source_id") or "").strip(),
            str(row.get("variety") or "").strip(),
        )
        quantity = row.get("quantity")
        if (
            not source_id
            or not variety
            or isinstance(quantity, bool)
            or not isinstance(quantity, int)
            or not 1 <= quantity <= 2147483647
            or len(source_id) > 200
            or len(variety) > 200
        ):
            raise ValueError(
                "Для каждой строки укажите идентификатор, товар и положительное количество"
            )
        try:
            sold_on = date.fromisoformat(row["sold_on"]) if row.get("sold_on") else None
            amount = (
                Decimal(str(row["amount"])) if row.get("amount") is not None else None
            )
            if amount is not None and (
                not amount.is_finite()
                or not 0 <= amount < Decimal("1e10")
                or amount != amount.quantize(Decimal(".01"))
            ):
                raise ValueError("Некорректная сумма")
        except (ValueError, InvalidOperation, TypeError) as exc:
            raise ValueError("Некорректная дата или сумма") from exc
        result.append(
            {
                "source_id": source_id,
                "variety": variety,
                "quantity": quantity,
                "sold_on": sold_on,
                "amount": amount,
            }
        )
    if len({r["source_id"] for r in result}) != len(result):
        raise ValueError("Повтор идентификатора строки")
    return result


def import_rows(db: Session, source: str, rows: list[dict]) -> int:
    source = source.strip()
    if not source:
        raise ValueError("Укажите источник")
    valid = validate_rows(rows)
    existing = {
        sale.source_id: sale
        for sale in db.scalars(
            select(LegacySale).where(
                LegacySale.source == source,
                LegacySale.source_id.in_([r["source_id"] for r in valid]),
            )
        )
    }
    for row in valid:
        old = existing.get(row["source_id"])
        if old and any(getattr(old, key) != value for key, value in row.items()):
            raise ValueError("Строка источника отличается от ранее импортированной")
    new = [
        LegacySale(source=source, **row)
        for row in valid
        if row["source_id"] not in existing
    ]
    db.add_all(new)
    db.flush()
    return len(new)


def commit_import_rows(db: Session, source: str, rows: list[dict]) -> int:
    try:
        count = import_rows(db, source, rows)
        db.commit()
        return count
    except Exception:
        db.rollback()
        raise
