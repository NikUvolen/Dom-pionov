"""Explicit fixtures for an EMPTY *_demo PostgreSQL database; never farm data."""

import os
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app import models
from backend.app.auth import passwords


def main() -> None:
    url = os.environ["DEMO_DATABASE_URL"]
    engine = create_engine(url)
    if engine.dialect.name != "postgresql" or not (engine.url.database or "").endswith(
        "_demo"
    ):
        raise SystemExit(
            "Refusing to seed: PostgreSQL database name must end with _demo"
        )
    password = os.environ["DEMO_SELLER_PASSWORD"]
    if len(password) < 12:
        raise SystemExit("DEMO_SELLER_PASSWORD must contain at least 12 characters")
    with Session(engine) as db:
        if db.scalar(select(models.Variety.id).limit(1)) or db.scalar(
            select(models.User.id).limit(1)
        ):
            raise SystemExit("Refusing to seed a non-empty database")
        seller = models.User(
            phone="+79990000001",
            name="Демонстрационный продавец",
            role="SELLER",
            phone_verified=True,
            password_hash=passwords.hash(password),
        )
        plot = models.Plot(code="ДЕМО-01", note="Демонстрационный участок")
        varieties = [
            models.Variety(
                name="Демонстрационный розовый",
                color="Розовый",
                price=Decimal("150.00"),
                description="Учебная запись, не фактический сорт хозяйства",
                photo_url="/assets/peony-pink.jpg",
            ),
            models.Variety(
                name="Демонстрационный белый",
                color="Белый",
                price=Decimal("180.00"),
                description="Учебная запись, не фактический сорт хозяйства",
                photo_url="/assets/peony-white.jpg",
            ),
        ]
        db.add_all([seller, plot, *varieties])
        db.flush()
        today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
        for index, variety in enumerate(varieties, 1):
            bush = models.Bush(
                code=f"ДЕМО-К{index}", plot_id=plot.id, variety_id=variety.id
            )
            batch = models.CutBatch(
                variety_id=variety.id,
                plot_id=plot.id,
                stage="BUD",
                cut_date=today,
                stock=48,
                reserved=0,
            )
            db.add_all([bush, batch])
            db.flush()
            db.add(
                models.Movement(
                    batch_id=batch.id,
                    actor_id=seller.id,
                    kind="HARVEST",
                    quantity=48,
                    reason="Демонстрационный начальный остаток",
                )
            )
        for color in ("Белая", "Розовая"):
            material = models.Material(
                name=f"Демонстрационная лента: {color}",
                kind="RIBBON",
                color=color,
                unit="м",
                stock=Decimal(30),
                reserved=0,
                unit_cost=Decimal(10),
                sale_price=Decimal(20),
            )
            db.add(material)
            db.flush()
            db.add(
                models.Movement(
                    material_id=material.id,
                    actor_id=seller.id,
                    kind="RECEIPT",
                    quantity=30,
                    unit_cost=10,
                    reason="Демонстрационный приход",
                )
            )
        db.add(
            models.MaterialNorm(
                kind="RIBBON",
                min_stems=1,
                max_stems=None,
                quantity=1,
                increment_per_ten=0,
            )
        )
        db.commit()
    engine.dispose()
    print(
        "Demo fixtures inserted. Every record is explicitly marked as demonstration data."
    )


if __name__ == "__main__":
    main()
