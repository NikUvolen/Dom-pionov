from decimal import Decimal
import pytest

from backend.app.rules import material_quantity, next_status, discount_percent


def test_reservation_material_norms_are_per_bouquet():
    assert material_quantity("RIBBON", 15) == Decimal("1")
    assert material_quantity("FILM", 15) == Decimal("0.9")


def test_unpaid_order_cannot_enter_assembly():
    with pytest.raises(ValueError):
        next_status(
            "CONFIRMED",
            "ASSEMBLING",
            paid=Decimal("0"),
            required=Decimal("100"),
            allocated=True,
            has_photo=False,
            total=Decimal("300"),
        )


def test_loyalty_requires_verified_phone():
    assert discount_percent(6, False) == Decimal("0")
    assert discount_percent(6, True) == Decimal("5")


def test_configurable_loyalty_rules_select_highest_threshold():
    from backend.app.rules import configured_discount

    assert configured_discount(
        6, True, [(0, Decimal("0")), (4, Decimal("4")), (8, Decimal("9"))]
    ) == Decimal("4")
    assert configured_discount(
        20, False, [(0, Decimal("0")), (4, Decimal("4"))]
    ) == Decimal("0")


def test_cumulative_refunds_cannot_exceed_discounted_line_total():
    from backend.app.rules import refund_for_units

    assert refund_for_units(Decimal("0.01"), 3, Decimal("33"), 0, 1) == Decimal("0.01")
    assert refund_for_units(Decimal("0.01"), 3, Decimal("33"), 1, 1) == Decimal("0.00")
    assert refund_for_units(Decimal("0.01"), 3, Decimal("33"), 2, 1) == Decimal("0.01")


def test_quote_signature_detects_changed_prices(monkeypatch):
    from backend.app.quote_token import sign_quote, verify_quote

    monkeypatch.setenv("SECRET_KEY", "x" * 32)
    token = sign_quote({"items": [1]}, {"total": "100.00"}, 1)
    assert verify_quote(token, {"items": [1]}, {"total": "100.00"}, 1)
    assert not verify_quote(token, {"items": [1]}, {"total": "110.00"}, 1)


def test_recommendations_filter_budget_and_rank_color():
    from backend.app.recommendations import rank_candidates

    rows = [
        {"id": 1, "color": "white", "price": Decimal("150"), "available": 4},
        {"id": 2, "color": "pink", "price": Decimal("100"), "available": 4},
        {"id": 3, "color": "pink", "price": Decimal("500"), "available": 4},
    ]
    assert [
        v["id"]
        for v in rank_candidates(rows, color="pink", quantity=3, budget=Decimal("450"))
    ] == [2, 1]


def test_media_keys_resolve_with_new_storage_root(tmp_path, monkeypatch):
    from backend.app.media import resolve_media_path

    monkeypatch.setenv("PRIVATE_MEDIA_DIR", str(tmp_path))
    assert resolve_media_path("a" * 64) == tmp_path / ("a" * 64)
    with pytest.raises(ValueError):
        resolve_media_path("../secret")


def test_seller_notification_requires_configured_recipient(monkeypatch):
    from backend.app.events import seller_recipient

    monkeypatch.delenv("SELLER_TELEGRAM_CHAT_ID", raising=False)
    assert seller_recipient() is None
    monkeypatch.setenv("SELLER_TELEGRAM_CHAT_ID", "123456")
    assert seller_recipient() == "123456"


def test_checkout_supports_recommendation_link():
    from backend.app.schemas import CheckoutInput

    assert "recommendation_id" in CheckoutInput.model_fields
