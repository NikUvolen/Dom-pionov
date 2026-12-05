from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app import admin_service
from backend.app.db import Base
from backend.app.models import Color, MaterialKind, MeasurementUnit, User
from backend.app.schemas import MaterialInput, ReceiptInput


def test_material_references_receipts_and_history():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        kind = MaterialKind(code="RIBBON", name="Лента")
        meter = MeasurementUnit(code="M", name="Метр", symbol="м")
        piece = MeasurementUnit(code="PCS", name="Штука", symbol="шт")
        color = Color(name="Розовый", hex_code="#FFAAAA")
        actor = User(phone="123", name="Продавец", password_hash="x", role="SELLER")
        db.add_all([kind, meter, piece, color, actor])
        db.commit()
        base = {
            "name": "Лента",
            "kind_id": kind.id,
            "unit_id": meter.id,
            "color_id": color.id,
            "sale_price": Decimal(10),
        }
        with pytest.raises(HTTPException):
            admin_service.add_material(
                MaterialInput(**{**base, "unit_id": piece.id}), db
            )
        material = admin_service.add_material(MaterialInput(**base), db)
        assert material["color_ref"]["hex_code"] == "#FFAAAA"
        assert material["available"] == 0
        received = admin_service.receipt(
            material["id"],
            ReceiptInput(quantity=Decimal(3), unit_cost=Decimal(2)),
            db,
            actor,
        )
        assert received["available"] == 3
        from backend.app.catalog import materials

        catalog_row = next(row for row in materials(db) if row["id"] == material["id"])
        assert catalog_row["color_ref"] == {
            "id": color.id,
            "name": "Розовый",
            "hex_code": "#FFAAAA",
        }
        assert catalog_row["kind_code"] == "RIBBON"
        assert catalog_row["available"] == 3
        history = admin_service.material_movements(
            db, material["id"], None, None, 10, 0
        )
        assert history["total"] == 1
        assert history["items"][0]["quantity"] == 3
        with pytest.raises(HTTPException) as exc:
            admin_service.edit_material(
                material["id"], MaterialInput(unit_id=piece.id), db
            )
        assert exc.value.status_code in (409, 422)


def test_legacy_material_keeps_unmapped_values():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        legacy = admin_service.add_material(
            MaterialInput(
                name="Бумага", kind="PAPER", unit="шт", sale_price=Decimal(4)
            ),
            db,
        )
        assert legacy["kind_id"] is None and legacy["unit_id"] is None
        assert legacy["kind"] == "PAPER" and legacy["unit"] == "шт"
        with pytest.raises(HTTPException):
            admin_service.add_material(
                MaterialInput(
                    name="Неполный", kind_id=5, unit="шт", sale_price=Decimal(4)
                ),
                db,
            )


def test_norm_reference_and_overlaps():
    from backend.app.schemas import NormInput

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        kind = MaterialKind(code="RIBBON", name="Лента")
        unit = MeasurementUnit(code="M", name="Метр", symbol="м")
        db.add_all([kind, unit])
        db.commit()
        created = admin_service.add_norm(
            NormInput(
                kind_id=kind.id, unit_id=unit.id, min_stems=1, max_stems=10, quantity=1
            ),
            db,
        )
        assert created["kind_id"] == kind.id
        assert created["kind"] == "RIBBON"
        with pytest.raises(HTTPException) as exc:
            admin_service.add_norm(
                NormInput(kind_id=kind.id, unit_id=unit.id, min_stems=10, quantity=1),
                db,
            )
        assert exc.value.status_code == 409


def test_norm_unit_resolution_keeps_legacy_explicit():
    from backend.app.order_service import resolve_material_quantity
    from backend.app.schemas import NormInput

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        kind = MaterialKind(code="PAPER", name="Бумага")
        meter = MeasurementUnit(code="M", name="Метр", symbol="м")
        piece = MeasurementUnit(code="PCS", name="Штука", symbol="шт")
        db.add_all([kind, meter, piece])
        db.commit()
        admin_service.add_norm(
            NormInput(kind="PAPER", min_stems=1, quantity=Decimal(2)), db
        )
        assert resolve_material_quantity(db, "PAPER", 5, meter.id, True) == 2
        with pytest.raises(HTTPException):
            resolve_material_quantity(db, "PAPER", 5, meter.id, False)
        admin_service.add_norm(
            NormInput(
                kind_id=kind.id, unit_id=meter.id, min_stems=1, quantity=Decimal(3)
            ),
            db,
        )
        assert resolve_material_quantity(db, "PAPER", 5, meter.id, True) == 3
        with pytest.raises(HTTPException):
            resolve_material_quantity(db, "PAPER", 5, piece.id, False)


def test_inactive_norm_is_not_used_and_can_be_replaced():
    from backend.app.order_service import resolve_material_quantity
    from backend.app.schemas import NormInput

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        kind = MaterialKind(code="RIBBON", name="Лента")
        unit = MeasurementUnit(code="M", name="Метр", symbol="м")
        db.add_all([kind, unit])
        db.commit()
        base = {
            "kind_id": kind.id,
            "unit_id": unit.id,
            "min_stems": 1,
            "quantity": Decimal(1),
        }
        norm = admin_service.add_norm(NormInput(**base), db)
        admin_service.update_norm(norm["id"], NormInput(**base, active=False), db)
        with pytest.raises(HTTPException):
            resolve_material_quantity(db, "RIBBON", 1, unit.id)
        admin_service.add_norm(NormInput(**{**base, "quantity": Decimal(2)}), db)
        assert resolve_material_quantity(db, "RIBBON", 1, unit.id) == 2


def test_archived_plot_keeps_bush_and_rejects_new_planting():
    from backend.app.models import Bush, Plot, Variety
    from backend.app.schemas import BushInput, PlotInput

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        plot = Plot(code="A")
        variety = Variety(name="Пион", color="pink", price=1)
        db.add_all([plot, variety])
        db.commit()
        bush = admin_service.add_bush(
            BushInput(code="B", plot_id=plot.id, variety_id=variety.id), db
        )
        admin_service.edit_plot(plot.id, PlotInput(code="A", active=False), db)
        assert db.get(Bush, bush["id"]).plot_id == plot.id
        with pytest.raises(HTTPException):
            admin_service.add_bush(
                BushInput(code="C", plot_id=plot.id, variety_id=variety.id), db
            )


def test_cut_from_bush_on_archived_plot_is_rejected_without_plot_id():
    from datetime import date

    from backend.app.models import Bush, Plot, Variety
    from backend.app.schemas import BatchInput

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        plot = Plot(code="A", active=False)
        variety = Variety(name="Пион", color="pink", price=1)
        actor = User(phone="123", name="Продавец", password_hash="x", role="SELLER")
        db.add_all([plot, variety, actor])
        db.flush()
        bush = Bush(code="B", plot_id=plot.id, variety_id=variety.id)
        db.add(bush)
        db.commit()
        with pytest.raises(HTTPException) as exc:
            admin_service.add_batch(
                BatchInput(
                    variety_id=variety.id,
                    bush_id=bush.id,
                    stage="BUD",
                    quantity=1,
                    cut_date=date.today(),
                ),
                db,
                actor,
            )
        assert exc.value.status_code == 409
