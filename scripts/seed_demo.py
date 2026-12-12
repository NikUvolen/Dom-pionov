"""Populate a previously empty *_demo database with the farm catalogue and training records."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select

from backend.app import models as m
from backend.app.auth import passwords
from backend.app.db import Base, SessionLocal, engine

ROOT = Path(__file__).resolve().parents[1]


def seed():
    if not (engine.url.database or "").endswith("_demo"):
        raise SystemExit(
            "Для учебных записей требуется отдельная база с суффиксом _demo"
        )
    password = os.environ["DEMO_SELLER_PASSWORD"]
    if len(password) < 10:
        raise SystemExit("Требуется пароль длиной от 10 символов")
    now = datetime.now(ZoneInfo("Asia/Irkutsk"))
    today = now.date()
    farm = json.loads((ROOT / "docs/data/farm-catalog-2026-12-02.json").read_text())
    profiles = json.loads(
        (ROOT / "backend/app/data/peony_visual_profiles.json").read_text()
    )
    with SessionLocal.begin() as db:
        if any(
            db.scalar(select(t.c.id).limit(1)) is not None
            for t in Base.metadata.sorted_tables
        ):
            raise SystemExit("В базе уже есть данные")

        def add(model, **kwargs):
            obj = model(**kwargs)
            db.add(obj)
            db.flush()
            return obj

        add(
            m.User,
            name="Владелец хозяйства",
            phone="+79990000001",
            role="SELLER",
            password_hash=passwords.hash(password),
        )
        plots = [
            add(
                m.Plot,
                code=code,
                name=f"Участок {code}",
                note="Условная расстановка кустов",
            )
            for code in farm["plot_codes"]
        ]
        variety = []
        batches = []
        total = 0
        # Only the 25 confirmed varieties. Position and per-variety counts are illustrative.
        for row in farm["varieties"][:25]:
            i = row["index"]
            name = profiles[i - 1]["nameRu"]
            v = add(
                m.FlowerVariety,
                code=f"PV{i:03}",
                name=name,
                color_group=row["color"],
                description=f"{row['color']} пион. Для сборных и односортных букетов.",
                photo_url=f"/assets/peonies/pv-{i:03}-open.webp",
                unit_price=row["price"],
                priority=i in (1, 13, 22, 25),
                active=True,
            )
            variety.append(v)
            for j in range(12 + int(i <= 22)):
                plot = plots[int(j < farm["bushes_plot_2_per_variety"])]
                bush = add(
                    m.Bush,
                    code=f"К{total + 1:03}",
                    plot_id=plot.id,
                    variety_id=v.id,
                    x_norm=(1 + total % 23) / 24,
                    y_norm=(1 + total // 23) / 15,
                )
                total += 1
                if j == 0 and v.active:
                    for stage in ("BUD", "OPEN"):
                        batch = add(
                            m.CutBatch,
                            bush_id=bush.id,
                            variety_id=v.id,
                            stage=stage,
                            initial_qty=80,
                            stock=80,
                            cut_date=today - timedelta(days=12),
                        )
                        if stage == "BUD":
                            batches.append(batch)
                            if i % 4 == 0:
                                add(
                                    m.FlowerWriteOff,
                                    batch_id=batch.id,
                                    quantity=2,
                                    reason="Повреждение при хранении",
                                    write_off_date=today - timedelta(days=1),
                                )
                                batch.stock -= 2
        materials = []
        for i, (name, kind, color, unit, price) in enumerate(
            [
                ("Белая лента", "RIBBON", "#FFFDF6", "м", 50),
                ("Розовая лента", "RIBBON", "#E9ADBC", "м", 60),
                ("Пудровая бумага", "PAPER", "#DFB5C4", "лист", 100),
                ("Матовая плёнка", "FILM", "#EAE7DB", "м", 80),
                ("Крафтовая бумага", "PAPER", "#BFA484", "лист", 90),
            ],
            1,
        ):
            mat = add(
                m.Material,
                name=name,
                code=f"М{i:02}",
                kind=kind,
                color=color,
                unit=unit,
                unit_price=price,
                stock=100,
                min_stock=20,
            )
            materials.append(mat)
            add(
                m.MaterialMovement,
                material_id=mat.id,
                operation_kind="IN",
                quantity=100,
                moved_on=today - timedelta(days=14),
                comment="Поступление",
            )
        for i, (title, idx, pic, n) in enumerate(
            [
                ("Утренний свет", 0, "white", 7),
                ("Нежный румянец", 12, "pink", 9),
                ("Вишнёвый вечер", 21, "red", 11),
                ("Июнь в саду", 20, "coral", 15),
            ]
        ):
            v = variety[idx]
            t = add(
                m.BouquetTemplate,
                name=title,
                description=f"{v.name} · {n} шт. с лентой",
                published=True,
                photo_url=f"/assets/peony-{pic}.jpg",
            )
            add(
                m.BouquetTemplateFlower,
                template_id=t.id,
                variety_id=v.id,
                stage="BUD",
                quantity=n,
            )
            add(
                m.BouquetTemplateMaterial,
                template_id=t.id,
                material_id=materials[i % 2].id,
                quantity=1,
            )
        clients = [
            add(m.Customer, name=name, phone=f"+7999000010{i}")
            for i, name in enumerate(
                ["Анна", "Мария", "Елена", "Ирина", "Алёна", "Ольга"]
            )
        ]
        for i in range(18):
            done = i < 10
            status = "COMPLETED" if done else ("CANCELLED" if i == 10 else "CREATED")
            client = clients[i % 6]
            dt = now + timedelta(days=i - 10)
            v = variety[i]
            n = [5, 9, 7, 11, 15][i % 5]
            order = add(
                m.Order,
                customer_id=client.id,
                status=status,
                is_paid=done,
                is_preorder=i >= 16,
                channel="PHONE",
                fulfillment="PICKUP",
                desired_date=dt.date(),
                recipient_name=client.name,
                recipient_phone=client.phone,
                total=v.unit_price * n,
                created_at=min(now, dt - timedelta(days=1)),
                completed_at=dt if done else None,
            )
            item = add(
                m.OrderItem,
                order_id=order.id,
                kind="STEMS",
                source="MANUAL",
                title_snapshot=v.name,
            )
            add(
                m.OrderItemFlower,
                item_id=item.id,
                variety_id=v.id,
                stage="BUD",
                quantity=n,
                unit_price_snapshot=v.unit_price,
            )
            if done:
                batches[i].stock -= n
        for qty, pct in [(3, 5), (5, 7), (10, 10)]:
            add(m.LoyaltyRule, min_orders=qty, discount_percent=pct)
        add(
            m.SeasonPlan,
            year=today.year,
            start_date=today.replace(month=1, day=1),
            end_date=today.replace(month=12, day=31),
            planned_revenue=50000,
        )
        print(
            f"Учебная база: {len(variety)} позиций каталога, {total} куста, 18 заказов"
        )


if __name__ == "__main__":
    seed()
