from fastapi.testclient import TestClient


def test_health_endpoint_is_available():
    from backend.app.main import app

    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_seller_dashboard_route_exists(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    from backend.app.main import app

    assert TestClient(app).get("/api/v1/admin/dashboard").status_code == 401


def test_season_plan_endpoint_requires_seller(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    from backend.app.main import app

    assert (
        TestClient(app)
        .post("/api/v1/admin/season-plans", json={"year": 2026})
        .status_code
        == 401
    )


def test_admin_reviews_and_bouquet_edit_require_seller(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    from backend.app.main import app

    with TestClient(app) as client:
        assert client.get("/api/v1/admin/reviews").status_code == 401
        assert client.patch("/api/v1/admin/bouquets/1", json={}).status_code == 401
