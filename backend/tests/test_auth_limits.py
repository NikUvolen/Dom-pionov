import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.requests import Request

from backend.app.auth import check_attempts
from backend.app.db import Base


def request(ip: str) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "headers": [],
            "client": (ip, 1234),
            "server": ("localhost", 80),
            "scheme": "http",
            "query_string": b"",
        }
    )


def test_phone_limit_applies_across_addresses():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for n in range(5):
            check_attempts(db, request(f"127.0.0.{n + 1}"), "login", "+79990000199")
        with pytest.raises(HTTPException) as exc:
            check_attempts(db, request("127.0.1.1"), "login", "+79990000199")
        assert exc.value.status_code == 429


def test_seller_edit_routes_are_protected(monkeypatch):
    from fastapi.testclient import TestClient

    from backend.app.main import app

    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    with TestClient(app) as client:
        for endpoint in ("plots", "bushes", "forecasts", "materials"):
            assert (
                client.patch(f"/api/v1/admin/{endpoint}/1", json={}).status_code == 401
            )
