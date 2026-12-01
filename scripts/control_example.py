"""Finish an existing explicitly DEMONSTRATION order and verify report exports."""

import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx


def main() -> None:
    base = os.getenv("SMOKE_API_URL", "http://127.0.0.1:8000")
    with httpx.Client(base_url=base, timeout=30) as client:
        varieties = client.get("/api/v1/catalog/varieties").json()
        assert varieties and all(
            v["name"].startswith("Демонстрационный") for v in varieties
        )
        response = client.post(
            "/api/v1/auth/login",
            json={
                "phone": "+79990000001",
                "password": os.environ["DEMO_SELLER_PASSWORD"],
            },
        )
        response.raise_for_status()
        client.headers["X-CSRF-Token"] = client.cookies["csrf_token"]
        orders = client.get("/api/v1/orders").json()
        order = next(
            o
            for o in orders
            if o["status"] == "CONFIRMED" and o["balance_due"] != "0.00"
        )
        order_id = order["id"]

        def post(path, **kwargs):
            reply = client.post("/api/v1" + path, **kwargs)
            assert reply.is_success, (path, reply.status_code, reply.text)
            return reply.json()

        post(
            f"/admin/orders/{order_id}/payments",
            json={"amount": str(order["balance_due"]), "method": "CASH"},
            headers={"Idempotency-Key": str(uuid4())},
        )
        post(f"/admin/orders/{order_id}/status", json={"status": "ASSEMBLING"})
        with open("docs/dom_pionov_prototype/assets/peony-white.jpg", "rb") as picture:
            photo = post(
                f"/orders/{order_id}/photos",
                files={"file": ("demo.jpg", picture, "image/jpeg")},
            )
        post(f"/admin/orders/{order_id}/status", json={"status": "READY"})
        completed = post(
            f"/admin/orders/{order_id}/status", json={"status": "COMPLETED"}
        )
        assert completed["status"] == "COMPLETED"
        assert float(completed["balance_due"]) == 0
        day = datetime.now(ZoneInfo("Asia/Irkutsk")).date().isoformat()
        filters = {"start": day, "end": day, "basis": "completed"}
        report = client.get("/api/v1/admin/reports", params=filters)
        report.raise_for_status()
        assert report.json()["summary"]["orders"] >= 1
        Path(".runtime/evidence").mkdir(parents=True, exist_ok=True)
        for format, magic in (("pdf", b"%PDF"), ("xlsx", b"PK")):
            exported = client.get(
                "/api/v1/admin/reports/export", params={**filters, "format": format}
            )
            exported.raise_for_status()
            assert exported.content.startswith(magic)
            Path(f".runtime/evidence/report.{format}").write_bytes(exported.content)
        with httpx.Client(base_url=base) as guest:
            assert guest.get(photo["url"]).status_code in (401, 403, 404)
        print(
            "PASS HTTP control: payment → assembly → private photo → ready → completed → JSON/PDF/XLSX report; guest photo denied"
        )


if __name__ == "__main__":
    main()
