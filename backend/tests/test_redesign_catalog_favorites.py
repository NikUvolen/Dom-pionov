import json
import os
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app.auth import passwords
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import (
    CutBatch,
    HarvestForecast,
    Setting,
    User,
    Variety,
)

PROFILES_PATH = Path(__file__).parents[1] / "app/data/peony_visual_profiles.json"
URL = os.getenv("TEST_DATABASE_URL")


def _client_with_db(engine):
    def override_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return TestClient(app)


def test_customer_view_keeps_seller_description_without_import_notes():
    from backend.app.catalog import _public_description

    source = (
        "Цветовая группа: белый. Цена указана за один срезанный стебель. "
        "Справочное фото сорта, не фото хозяйства. Фото: Автор; "
        "CC BY 4.0 (https://example.test/license); источник: https://example.test/photo "
        "Мягкий молочный оттенок."
    )
    assert _public_description(source) == "Мягкий молочный оттенок."


def test_catalog_description_migration_updates_25_and_preserves_edits(
    redesign_migration_db,
):
    config, engine = redesign_migration_db
    command.upgrade(config, "d2a100000005")
    profiles = json.loads(PROFILES_PATH.read_text())

    originals = json.loads(
        (
            Path(__file__).parents[2] / "docs/data/farm-catalog-2026-12-02.json"
        ).read_text()
    )["varieties"]
    description_by_name = {r["name"]: r["description"] for r in originals}
    seller_edit = (
        description_by_name[originals[0]["name"]] + " Авторская заметка о цветке."
    )
    with engine.begin() as conn:
        for idx, p in enumerate(profiles, start=1):
            desc = description_by_name.get(p["nameRu"], "")
            if p["id"] == "pv-002":
                desc = seller_edit
            conn.execute(
                text(
                    """
                    INSERT INTO flower_varieties
                        (id, name, name_ru, original_name, visual_profile_id, visual_profile,
                         color, price, description, photo_url, active)
                    VALUES
                        (:id, :name, :name_ru, :original_name, :pid, CAST(:profile AS json),
                         'Розовый', 350.00, :description, 'https://example.test/photo.jpg', true)
                    """
                ),
                {
                    "id": idx,
                    "name": p["nameRu"],
                    "name_ru": p["nameRu"],
                    "original_name": p["originalName"],
                    "pid": p["id"],
                    "profile": json.dumps(p),
                    "description": desc,
                },
            )
        conn.execute(
            text(
                """
                INSERT INTO flower_varieties
                    (id, name, name_ru, original_name, visual_profile_id, color, price, description, active)
                VALUES
                    (26, 'Армани', 'Армани', NULL, NULL, 'Бордовый', 400.00,
                     :description, true)
                """
            ),
            {"description": description_by_name["Армани"]},
        )

    command.upgrade(config, "d2a100000006")

    with engine.begin() as conn:
        rows = {
            r.id: r
            for r in conn.execute(
                text(
                    "SELECT id, visual_profile_id, original_name, description, price FROM flower_varieties"
                )
            ).all()
        }
        assert rows[2].description == seller_edit
        for vid in range(1, 26):
            row = rows[vid]
            assert row.description
            assert row.price == Decimal("350.00")
            if vid == 2:
                continue
            assert "Справочное фото" not in row.description
            assert "Иллюстративное фото" not in row.description
            assert "https://" not in row.description
            assert "Цена указана за один срезанный стебель" not in row.description
        assert rows[1].original_name == "Bowl of Cream"
        for unconfirmed_id in (4, 7, 9, 16):
            assert rows[unconfirmed_id].original_name is None
        assert rows[26].description == ""


def test_stage_availability_preorder_and_quote_validation(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("COOKIE_SECURE", "false")
    if not URL:
        pytest.skip("TEST_DATABASE_URL required")
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    future = today + timedelta(days=3)
    past = today - timedelta(days=1)

    with Session(engine) as db:
        buyer = User(
            phone="+79990001111",
            name="Покупатель",
            password_hash=passwords.hash("buyer-pass-123"),
            role="BUYER",
            phone_verified=True,
        )
        v_stock = Variety(
            name="Боул оф Крим",
            name_ru="Боул оф Крим",
            color="Белый",
            price=350,
            description="Описание 1",
        )
        v_preorder = Variety(
            name="Канзас",
            name_ru="Канзас",
            color="Красный",
            price=350,
            description="Описание 2",
        )
        v_empty = Variety(
            name="Уайт",
            name_ru="Уайт",
            color="Белый",
            price=250,
            description="Описание 3",
        )
        db.add_all(
            [buyer, v_stock, v_preorder, v_empty, Setting(id=1, preorders_enabled=True)]
        )
        db.flush()
        db.add(
            CutBatch(
                variety_id=v_stock.id, stage="BUD", cut_date=today, stock=10, reserved=4
            )
        )
        db.add(
            HarvestForecast(
                variety_id=v_preorder.id,
                stage="OPEN",
                start_date=future,
                end_date=future + timedelta(days=2),
                quantity=15,
                reserved=5,
            )
        )
        db.commit()
        stock_id, preorder_id, empty_id = v_stock.id, v_preorder.id, v_empty.id

    try:
        with _client_with_db(engine) as client:
            # Without desired_date: preorder is 0.
            resp = client.get("/api/v1/catalog/varieties")
            assert resp.status_code == 200
            by_id = {row["id"]: row for row in resp.json()}
            assert by_id[stock_id]["stage_availability"]["BUD"] == {
                "stock": 6,
                "preorder": 0,
                "status": "IN_STOCK",
            }
            assert by_id[stock_id]["stage_availability"]["OPEN"] == {
                "stock": 0,
                "preorder": 0,
                "status": "UNAVAILABLE",
            }
            assert by_id[preorder_id]["stage_availability"]["OPEN"] == {
                "stock": 0,
                "preorder": 0,
                "status": "UNAVAILABLE",
            }

            # With future desired_date: preorder forecast appears.
            resp_future = client.get(
                f"/api/v1/catalog/varieties?desired_date={future.isoformat()}"
            )
            assert resp_future.status_code == 200
            by_id_future = {row["id"]: row for row in resp_future.json()}
            assert by_id_future[preorder_id]["stage_availability"]["OPEN"] == {
                "stock": 0,
                "preorder": 10,
                "status": "PREORDER",
            }
            assert by_id_future[empty_id]["stage_availability"]["BUD"] == {
                "stock": 0,
                "preorder": 0,
                "status": "UNAVAILABLE",
            }

            # Login to test /orders/quote validation.
            login = client.post(
                "/api/v1/auth/login",
                json={"phone": "+79990001111", "password": "buyer-pass-123"},
            )
            assert login.status_code == 200

            # Valid preorder quote succeeds.
            quote_ok = client.post(
                "/api/v1/orders/quote",
                json={
                    "items": [
                        {
                            "kind": "STEMS",
                            "source": "CATALOG",
                            "flowers": [
                                {
                                    "variety_id": preorder_id,
                                    "stage": "OPEN",
                                    "quantity": 5,
                                }
                            ],
                        }
                    ],
                    "fulfillment": "PICKUP",
                    "desired_date": future.isoformat(),
                },
            )
            assert quote_ok.status_code == 200

            # Unavailable variety fails before order confirmation.
            quote_fail = client.post(
                "/api/v1/orders/quote",
                json={
                    "items": [
                        {
                            "kind": "STEMS",
                            "source": "CATALOG",
                            "flowers": [
                                {"variety_id": empty_id, "stage": "BUD", "quantity": 1}
                            ],
                        }
                    ],
                    "fulfillment": "PICKUP",
                    "desired_date": future.isoformat(),
                },
            )
            assert quote_fail.status_code == 409

            # Past date fails.
            quote_past = client.post(
                "/api/v1/orders/quote",
                json={
                    "items": [
                        {
                            "kind": "STEMS",
                            "source": "CATALOG",
                            "flowers": [
                                {"variety_id": stock_id, "stage": "BUD", "quantity": 1}
                            ],
                        }
                    ],
                    "fulfillment": "PICKUP",
                    "desired_date": past.isoformat(),
                },
            )
            assert quote_past.status_code == 422

            # Disable preorders in settings -> preorder disappears and quote is rejected.
            with Session(engine) as db:
                setting = db.get(Setting, 1)
                setting.preorders_enabled = False
                db.commit()

            resp_disabled = client.get(
                f"/api/v1/catalog/varieties?desired_date={future.isoformat()}"
            )
            by_id_disabled = {row["id"]: row for row in resp_disabled.json()}
            assert by_id_disabled[preorder_id]["stage_availability"]["OPEN"] == {
                "stock": 0,
                "preorder": 0,
                "status": "UNAVAILABLE",
            }
            quote_disabled = client.post(
                "/api/v1/orders/quote",
                json={
                    "items": [
                        {
                            "kind": "STEMS",
                            "source": "CATALOG",
                            "flowers": [
                                {
                                    "variety_id": preorder_id,
                                    "stage": "OPEN",
                                    "quantity": 1,
                                }
                            ],
                        }
                    ],
                    "fulfillment": "PICKUP",
                    "desired_date": future.isoformat(),
                },
            )
            assert quote_disabled.status_code == 409
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_favorites_account_isolation_and_seller_description_edit(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    monkeypatch.setenv("COOKIE_SECURE", "false")
    if not URL:
        pytest.skip("TEST_DATABASE_URL required")
    engine = create_engine(URL)
    if not (engine.url.database or "").endswith("_test"):
        pytest.fail("Refusing to reset non-test database")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        buyer_a = User(
            phone="+79990002221",
            name="Покупатель A",
            password_hash=passwords.hash("buyer-a-pass-123"),
            role="BUYER",
            phone_verified=True,
        )
        buyer_b = User(
            phone="+79990002222",
            name="Покупатель B",
            password_hash=passwords.hash("buyer-b-pass-123"),
            role="BUYER",
            phone_verified=True,
        )
        seller = User(
            phone="+79990002223",
            name="Продавец",
            password_hash=passwords.hash("seller-pass-123"),
            role="SELLER",
            phone_verified=True,
        )
        v1 = Variety(
            name="Сорт 1",
            name_ru="Сорт 1",
            color="Белый",
            price=300,
            description="Начальное",
        )
        v2 = Variety(
            name="Сорт 2",
            name_ru="Сорт 2",
            color="Розовый",
            price=350,
            description="Скрытый",
            active=False,
        )
        db.add_all([buyer_a, buyer_b, seller, v1, v2])
        db.commit()
        v1_id, v2_id = v1.id, v2.id

    try:
        with (
            _client_with_db(engine) as client_a,
            _client_with_db(engine) as client_b,
            _client_with_db(engine) as client_s,
        ):
            assert (
                client_a.post(
                    "/api/v1/auth/login",
                    json={"phone": "+79990002221", "password": "buyer-a-pass-123"},
                ).status_code
                == 200
            )
            csrf_a = client_a.cookies.get("csrf_token", "")
            assert (
                client_a.post(
                    f"/api/v1/favorites/{v1_id}", headers={"X-CSRF-Token": csrf_a}
                ).status_code
                == 200
            )
            assert (
                client_a.post(
                    f"/api/v1/favorites/{v2_id}", headers={"X-CSRF-Token": csrf_a}
                ).status_code
                == 404
            )
            assert client_a.get("/api/v1/favorites").json() == [v1_id]

            # Buyer B cannot see or remove Buyer A's favorite.
            assert (
                client_b.post(
                    "/api/v1/auth/login",
                    json={"phone": "+79990002222", "password": "buyer-b-pass-123"},
                ).status_code
                == 200
            )
            csrf_b = client_b.cookies.get("csrf_token", "")
            assert client_b.get("/api/v1/favorites").json() == []
            client_b.delete(
                f"/api/v1/favorites/{v1_id}", headers={"X-CSRF-Token": csrf_b}
            )
            assert client_a.get("/api/v1/favorites").json() == [v1_id]

            # Seller updates variety description -> visible in catalog.
            assert (
                client_s.post(
                    "/api/v1/auth/login",
                    json={"phone": "+79990002223", "password": "seller-pass-123"},
                ).status_code
                == 200
            )
            csrf_s = client_s.cookies.get("csrf_token", "")
            patch = client_s.patch(
                f"/api/v1/admin/varieties/{v1_id}",
                headers={"X-CSRF-Token": csrf_s},
                json={
                    "name": "Сорт 1",
                    "nameRu": "Сорт 1",
                    "color": "Белый",
                    "price": "300.00",
                    "description": "Обновлённое продавцом описание.",
                    "active": True,
                },
            )
            assert patch.status_code == 200
            assert patch.json()["description"] == "Обновлённое продавцом описание."
            catalog_items = client_a.get("/api/v1/catalog/varieties").json()
            assert catalog_items[0]["description"] == "Обновлённое продавцом описание."
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
