from datetime import date, timedelta
from decimal import Decimal

from conftest import login
from sqlalchemy import inspect, select

from backend.app.auth import telegram_begin, telegram_contact
from backend.app.db import SessionLocal, engine
from backend.app.models import (
    Customer,
    CutBatch,
    FlowerWriteOff,
    MaterialMovement,
    User,
)


def post(c, path, data):
    r = c.post("/api/v1" + path, json=data)
    assert r.status_code == 200, r.text
    return r.json()


def data(c):
    login(c)
    plot = post(c, "/admin/plots", {"code": "1", "name": "Первый"})
    v = post(
        c,
        "/admin/varieties",
        {
            "code": "P1",
            "name": "Пион",
            "color_group": "Розовый",
            "unit_price": "100",
            "priority": False,
            "active": True,
        },
    )
    bush = post(
        c,
        "/admin/bushes",
        {
            "code": "B1",
            "plot_id": plot["id"],
            "variety_id": v["id"],
            "x_norm": 0.1,
            "y_norm": 0.2,
            "is_active": True,
        },
    )
    material = post(
        c,
        "/admin/materials",
        {
            "code": "M1",
            "name": "Лента",
            "kind": "RIBBON",
            "color": "#fff",
            "unit": "шт",
            "unit_price": "20",
            "stock": "10",
            "active": True,
        },
    )
    day = (date.today() - timedelta(days=2)).isoformat()
    for _ in range(2):
        post(
            c,
            "/admin/harvest",
            {"bush_id": bush["id"], "cut_date": day, "stage": "BUD", "quantity": 3},
        )
    return v, material


def order(v, m, n=4, pre=False):
    return {
        "items": [
            {
                "kind": "CUSTOM",
                "source": "MANUAL",
                "flowers": [{"variety_id": v["id"], "stage": "BUD", "quantity": n}],
                "materials": [{"material_id": m["id"], "quantity": 1}],
            }
        ],
        "fulfillment": "PICKUP",
        "desired_date": (date.today() + timedelta(days=1)).isoformat(),
        "recipient_phone": "+79990000002",
        "recipient_name": "Клиент",
        "is_preorder": pre,
    }


def test_schema_exact():
    assert set(inspect(engine).get_table_names(schema="public")) == {
        "users",
        "user_sessions",
        "customers",
        "plots",
        "flower_varieties",
        "bushes",
        "cut_batches",
        "flower_write_offs",
        "materials",
        "material_movements",
        "bouquet_templates",
        "bouquet_template_flowers",
        "bouquet_template_materials",
        "orders",
        "order_items",
        "order_item_flowers",
        "order_item_materials",
        "loyalty_rules",
        "season_plans",
        "plan_lines",
        "plan_versions",
        "operations",
    }
    assert "alembic_version" not in inspect(engine).get_table_names(schema="public")
    assert inspect(engine).get_table_names(schema="migration_meta") == [
        "alembic_version"
    ]


def test_owner_auth_and_csrf(client):
    assert (
        client.post(
            "/api/v1/auth/login", json={"phone": "+79990000001", "password": "bad"}
        ).status_code
        == 401
    )
    login(client)
    assert client.get("/api/v1/auth/me").json()["role"] == "SELLER"
    client.headers.pop("X-CSRF-Token")
    assert (
        client.post(
            "/api/v1/admin/plots", json={"code": "1", "name": "Площадка"}
        ).status_code
        == 403
    )


def test_buyer_phone_registration_and_login(client):
    r = client.post(
        "/api/v1/auth/register",
        json={
            "name": "  Анна  Петрова ",
            "phone": "+7 (999) 000-00-02",
            "password": "buyer-pass",
        },
    )
    assert r.status_code == 200, r.text
    buyer = r.json()
    assert buyer["role"] == "BUYER" and buyer["name"] == "Анна Петрова"
    assert client.get("/api/v1/auth/me").json()["phone"] == "+79990000002"
    with SessionLocal() as db:
        customer = db.scalar(select(Customer).where(Customer.phone == "+79990000002"))
        assert customer and customer.user_id == buyer["id"]
    client.cookies.clear()
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"phone": "+79990000002", "password": "bad"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"phone": "+79990000002", "password": "buyer-pass"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "name": "Другая",
                "phone": "+79990000002",
                "password": "buyer-pass",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "name": "Новый",
                "phone": "+79990000003",
                "password": "short",
            },
        ).status_code
        == 422
    )


def test_plot_outline_assigns_new_bush(client):
    login(client)
    first = post(
        client,
        "/admin/plots",
        {
            "name": "Грядка у дома",
            "points": [[0.1, 0.1], [0.4, 0.1], [0.4, 0.4], [0.1, 0.4]],
        },
    )
    assert first["points"] == [
        [0.1, 0.1],
        [0.4, 0.1],
        [0.4, 0.4],
        [0.1, 0.4],
    ]
    second = post(
        client,
        "/admin/plots",
        {
            "name": "Теплица",
            "points": [[0.6, 0.6], [0.9, 0.6], [0.9, 0.9], [0.6, 0.9]],
        },
    )
    assert first["color"] and first["color"] != second["color"]
    empty = post(client, "/admin/plots", {"name": "Без контура"})
    assert empty["color"] not in (first["color"], second["color"])
    assert (
        client.post(
            "/api/v1/admin/plots",
            json={"name": "Слишком мало", "points": [[0.1, 0.1], [0.2, 0.2]]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/admin/plots",
            json={
                "name": "За картой",
                "points": [[0.1, 0.1], [1.2, 0.2], [0.3, 0.4]],
            },
        ).status_code
        == 422
    )
    variety = post(
        client,
        "/admin/varieties",
        {
            "code": "P1",
            "name": "Пион",
            "color_group": "Розовый",
            "unit_price": "100",
            "priority": False,
            "active": True,
        },
    )
    bush = post(
        client,
        "/admin/bushes",
        {
            "code": "B1",
            "plot_id": empty["id"],
            "variety_id": variety["id"],
            "x_norm": 0.2,
            "y_norm": 0.2,
            "is_active": True,
        },
    )
    assert bush["plot_id"] == first["id"]
    moved = client.patch(
        f"/api/v1/admin/bushes/{bush['id']}",
        json={"x_norm": 0.7, "y_norm": 0.7},
    )
    assert moved.status_code == 200 and moved.json()["plot_id"] == second["id"]
    assert client.delete(f"/api/v1/admin/plots/{second['id']}").status_code == 409
    assert client.delete(f"/api/v1/admin/plots/{empty['id']}").status_code == 200
    assert client.delete(f"/api/v1/admin/plots/{empty['id']}").status_code == 404


def test_aggregate_opening_and_write_off(client):
    v, _ = data(client)
    state = client.get("/api/v1/admin/state").json()
    buds = [
        b
        for b in state["batches"]
        if b["variety_id"] == v["id"] and b["stage"] == "BUD"
    ]
    assert len(buds) == 2 and sum(b["stock"] for b in buds) == 6
    assert (
        client.post(
            "/api/v1/admin/opening",
            json={"variety_id": v["id"], "quantity": 4},
        ).status_code
        == 200
    )
    state = client.get("/api/v1/admin/state").json()
    opened = [
        b
        for b in state["batches"]
        if b["variety_id"] == v["id"] and b["stage"] == "OPEN"
    ]
    assert sum(b["stock"] for b in opened) == 4
    assert (
        client.post(
            "/api/v1/admin/write-offs",
            json={
                "variety_id": v["id"],
                "stage": "OPEN",
                "quantity": 4,
                "reason": "Проверка партий",
                "write_off_date": date.today().isoformat(),
            },
        ).status_code
        == 200
    )
    with SessionLocal() as db:
        assert len(list(db.scalars(select(FlowerWriteOff)))) == 2


def test_owner_stock_paid_amount_and_plan_history(client):
    v, material = data(client)
    made = post(client, "/orders", order(v, material))
    route = f"/api/v1/admin/orders/{made['id']}"
    partial = client.patch(route, json={"paid_amount": "100"})
    assert partial.status_code == 200, partial.text
    assert Decimal(str(partial.json()["paid_amount"])) == 100
    assert partial.json()["is_paid"] is False
    full = client.patch(route, json={"paid_amount": "420"})
    assert full.json()["is_paid"] is True
    assert client.patch(route, json={"paid_amount": "421"}).status_code == 422
    stock = client.patch(
        f"/api/v1/admin/materials/{material['id']}", json={"min_stock": "20"}
    )
    assert stock.status_code == 200, stock.text
    state = client.get("/api/v1/admin/state").json()
    purchase = next(m for m in state["purchases"] if m["id"] == material["id"])
    assert Decimal(str(purchase["need"])) > 0
    assert state["materials"][0]["reserved"] is not None
    customer = post(
        client,
        "/admin/customers/new",
        {"name": "Анна", "phone": "+79990000009"},
    )
    edited = client.patch(
        f"/api/v1/admin/customers/{customer['id']}/edit",
        json={"name": "Анна Петрова", "phone": "+79990000009"},
    )
    assert edited.status_code == 200
    batch = state["batches"][0]
    changed = client.patch(
        f"/api/v1/admin/batches/{batch['id']}/edit",
        json={"expires_on": batch["cut_date"], "priority": True},
    )
    assert changed.status_code == 200 and changed.json()["priority"] is True
    bush = state["bushes"][0]
    changed = client.patch(
        f"/api/v1/admin/bushes/{bush['id']}", json={"cut_status": "DONE"}
    )
    assert changed.status_code == 200 and changed.json()["cut_status"] == "DONE"
    year = date.today().year
    assert (
        client.put(
            "/api/v1/admin/plan",
            json={
                "year": year,
                "start_date": f"{year}-01-01",
                "end_date": f"{year}-12-31",
                "planned_revenue": "5000",
            },
        ).status_code
        == 200
    )
    history = client.get("/api/v1/admin/plan-history", params={"year": year}).json()
    assert history and Decimal(str(history[0]["planned_revenue"])) == 5000
    report = client.get(
        "/api/v1/admin/report",
        params={
            "start_date": f"{year}-01-01",
            "end_date": f"{year}-12-31",
        },
    ).json()
    assert {"dynamics", "plots", "customers", "plan"} <= set(report)
    assert report["plan"]["monthly"]
    assert report["plan_history"]


def test_order_stock_fifo_and_cancel(client):
    v, m = data(client)
    made = post(client, "/orders", order(v, m))
    assert Decimal(made["total"]) == Decimal(420)
    assert client.get("/api/v1/catalog/varieties").json()[0]["availability"]["BUD"] == 2
    assert client.post("/api/v1/orders", json=order(v, m, 3)).status_code == 409
    route = f"/api/v1/admin/orders/{made['id']}"
    assert client.patch(route, json={"status": "CONFIRMED"}).status_code == 200
    assert client.patch(route, json={"status": "ASSEMBLING"}).status_code == 409
    assert (
        client.patch(route, json={"is_paid": True, "status": "ASSEMBLING"}).status_code
        == 200
    )
    with SessionLocal() as db:
        assert [
            x.stock for x in db.scalars(select(CutBatch).order_by(CutBatch.id))
        ] == [0, 2]
        movement = db.scalar(select(MaterialMovement))
        assert movement and movement.operation_kind == "OUT" and movement.quantity == 1
    assert client.patch(route, json={"status": "CANCELLED"}).status_code == 200
    assert client.get("/api/v1/catalog/varieties").json()[0]["availability"]["BUD"] == 2


def test_preorder_is_not_held_until_confirmation(client):
    v, m = data(client)
    pre = post(client, "/orders", order(v, m, 5, True))
    assert client.get("/api/v1/catalog/varieties").json()[0]["availability"]["BUD"] == 6
    other = post(client, "/orders", order(v, m, 3))
    route = f"/api/v1/admin/orders/{pre['id']}"
    assert client.patch(route, json={"status": "CONFIRMED"}).status_code == 409
    assert (
        client.patch(
            f"/api/v1/admin/orders/{other['id']}", json={"status": "CANCELLED"}
        ).status_code
        == 200
    )
    assert client.patch(route, json={"status": "CONFIRMED"}).status_code == 200
    assert client.get("/api/v1/catalog/varieties").json()[0]["availability"]["BUD"] == 1


def test_telegram_requires_own_contact_and_consumes_challenge(client):
    challenge = post(client, "/auth/telegram/start", {})
    code = challenge["url"].split("start=")[1]
    assert telegram_begin(9876543210, code)
    with SessionLocal() as db:
        assert not telegram_contact(
            9876543210, 9876543211, "+79990000002", "Покупатель", db
        )
        assert telegram_contact(
            9876543210, 9876543210, "+79990000002", "Покупатель", db
        )
        assert db.scalar(select(User).where(User.telegram_id == 9876543210)) is not None
    response = client.post(
        "/api/v1/auth/telegram/check", json={"token": challenge["token"]}
    )
    assert response.status_code == 200 and response.json()["user"]["role"] == "BUYER"
    assert (
        client.post(
            "/api/v1/auth/telegram/check", json={"token": challenge["token"]}
        ).status_code
        == 410
    )


def test_reports_empty(client):
    login(client)
    r = client.get(
        "/api/v1/admin/report",
        params={
            "start_date": f"{date.today().year}-01-01",
            "end_date": f"{date.today().year}-12-31",
        },
    )
    assert r.status_code == 200, r.text
    assert Decimal(str(r.json()["revenue"])) == 0


def test_report_exports_and_plan(client):
    login(client)
    year = date.today().year
    r = client.put(
        "/api/v1/admin/plan",
        json={
            "year": year,
            "start_date": f"{year}-01-01",
            "end_date": f"{year}-12-31",
            "planned_revenue": 10000,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["planned_revenue"] == 10000
    params = {"start_date": f"{year}-01-01", "end_date": f"{year}-12-31"}
    report = client.get("/api/v1/admin/report", params=params).json()
    assert report["plan"]["planned_revenue"] == 10000
    assert report["plan"]["year"] == year
    pdf = client.get("/api/v1/admin/report.pdf", params=params)
    xlsx = client.get("/api/v1/admin/report.xlsx", params=params)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert xlsx.status_code == 200 and xlsx.content.startswith(b"PK")


def test_parallel_checkout_and_retry(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from backend.app.main import app

    v, m = data(client)
    gate = Barrier(2)

    def create(i):
        with TestClient(app) as c:
            c.cookies.update(client.cookies)
            gate.wait(timeout=5)
            return c.post(
                "/api/v1/orders",
                json=order(v, m, 4),
                headers={
                    "X-CSRF-Token": client.cookies["csrf_token"],
                    "X-Operation": str(uuid4()),
                },
            ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, [1, 2])) == [200, 409]
    headers = {"X-Operation": str(uuid4())}
    statuses = [
        client.post("/api/v1/orders", headers=headers, json=order(v, m, 1)).status_code
        for _ in range(2)
    ]
    assert statuses == [200, 409]
    assert client.get("/api/v1/catalog/varieties").json()[0]["available"] == 1


def test_obligations_stage_and_group_cut(client):
    v, m = data(client)
    url = "/api/v1/admin/varieties/" + str(v["id"])
    assert client.patch(
        url,
        json={
            "expected_on": (date.today() + timedelta(days=2)).isoformat(),
            "expected_buds": 6,
        },
    ).is_success
    pre = post(client, "/orders", order(v, m, 10, True))
    path = "/api/v1/admin/orders/" + str(pre["id"])
    assert client.patch(path, json={"status": "CONFIRMED"}).status_code == 409
    assert client.patch(url, json={"expected_on": date.today().isoformat()}).is_success
    assert client.patch(path, json={"status": "CONFIRMED"}).is_success
    assert client.get("/api/v1/catalog/varieties").json()[0]["available"] == 0
    assert (
        client.patch(path, json={"status": "ASSEMBLING", "is_paid": True}).status_code
        == 409
    )
    cut = {
        "cut_date": date.today().isoformat(),
        "rows": [{"variety_id": v["id"], "buds": 5, "opened": 2}],
    }
    bad = {**cut, "rows": cut["rows"] + [{"variety_id": 0, "opened": 3}]}
    assert client.post("/api/v1/admin/cuts", json=bad).status_code == 422
    post(client, "/admin/cuts", cut)
    rows = client.get("/api/v1/admin/state").json()["batches"]
    assert sum(x["initial_qty"] for x in rows) == 13
    post(client, "/admin/opening", {"batch_id": rows[0]["id"], "quantity": 1})
    assert client.get("/api/v1/catalog/varieties").json()[0]["availability"] == {
        "BUD": 0,
        "OPEN": 3,
    }
    assert client.patch(
        path,
        json={"status": "ASSEMBLING", "is_paid": True, "actual": {str(m["id"]): 2}},
    ).is_success
    assert client.patch(path, json={"status": "ASSEMBLING"}).is_success
    assert client.get("/api/v1/admin/state").json()["materials"][0]["stock"] in (
        "8.000",
        8,
    )
    for status in ("ASSEMBLED", "COMPLETED"):
        assert client.patch(path, json={"status": status}).is_success
    assert client.patch(path, json={"status": "COMPLETED"}).status_code == 409
    report = client.get(
        "/api/v1/admin/report",
        params={
            "start_date": date.today().isoformat(),
            "end_date": date.today().isoformat(),
        },
    ).json()
    assert report["revenue"] == 1020 and report["materials"][0]["quantity"] == 2


def test_prices_fixed(client):
    v, m = data(client)
    made = post(client, "/orders", order(v, m))
    y = date.today().year
    path = "/api/v1/admin/plan"
    r = client.put(
        path,
        json={
            "year": y,
            "start_date": f"{y}-01-01",
            "end_date": f"{y}-12-31",
            "planned_revenue": 0,
            "lines": [{"variety_id": v["id"], "quantity": 7}],
        },
    )
    assert r.is_success, r.text
    assert client.patch(
        f"/api/v1/admin/varieties/{v['id']}", json={"unit_price": 300}
    ).is_success
    assert client.get(path, params={"year": y}).json()["planned_revenue"] == 700
    assert (
        Decimal(client.get("/api/v1/orders").json()[0]["total"])
        == Decimal(made["total"])
        == 420
    )


def test_precision_and_price_change(client):
    v, m = data(client)
    payload = order(v, m, 1)
    payload["items"][0]["materials"][0]["quantity"] = "0.0006"
    assert client.post("/api/v1/orders", json=payload).status_code == 422
    payload = order(v, m, 1)
    payload["expected_total"] = 50
    assert client.post("/api/v1/orders", json=payload).status_code == 409
    assert client.get("/api/v1/orders").json() == []


def test_loyalty_materials_and_completed_revenue(client):
    v, m = data(client)
    post(client, "/admin/loyalty", {"min_orders": 1, "discount_percent": 10})
    original = post(client, "/orders", order(v, m, 2))
    assert Decimal(original["discount_amount"]) == 0
    url = f"/api/v1/admin/orders/{original['id']}"
    day = date.today()
    period = {
        "start_date": (day - timedelta(days=1)).isoformat(),
        "end_date": (day + timedelta(days=1)).isoformat(),
    }
    for status in ("CONFIRMED", "ASSEMBLING", "ASSEMBLED"):
        assert client.patch(url, json={"status": status, "is_paid": True}).is_success
        assert client.get("/api/v1/admin/report", params=period).json()["revenue"] == 0
    assert client.patch(url, json={"status": "COMPLETED"}).is_success
    assert client.get("/api/v1/admin/report", params=period).json()["revenue"] == 220
    second = post(client, "/orders", order(v, m, 3))
    assert Decimal(second["discount_amount"]) == 30
    assert Decimal(second["total"]) == 290


def test_private_photo_for_phone_order(client, tmp_path, monkeypatch):
    from io import BytesIO

    from PIL import Image

    monkeypatch.setenv("PRIVATE_MEDIA_DIR", str(tmp_path))
    v, m = data(client)
    made = post(client, "/orders", order(v, m))
    upload = f"/api/v1/admin/orders/{made['id']}/photo"
    photo = BytesIO()
    Image.new("RGB", (10, 10), (200, 80, 120)).save(photo, format="PNG")
    r = client.post(
        upload, files={"file": ("bouquet.png", photo.getvalue(), "image/png")}
    )
    assert r.is_success
    url = r.json()["photo_url"]
    assert client.get(url).content == photo.getvalue()
    assert not (tmp_path / "public").exists()
    post(client, "/auth/logout", {})
    assert client.get(url).status_code == 401
    challenge = post(client, "/auth/telegram/start", {})
    assert telegram_begin(9876543210, challenge["url"].split("start=")[1])
    with SessionLocal() as db:
        assert telegram_contact(
            9876543210, 9876543210, made["recipient_phone"], "Клиент", db
        )
    post(client, "/auth/telegram/check", {"token": challenge["token"]})
    assert client.get(url).status_code == 403
    assert client.get("/api/v1/orders").json() == []
    assert client.get("/api/v1/admin/state").status_code == 403
