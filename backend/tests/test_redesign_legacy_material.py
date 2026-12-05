from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.admin_service import obj, update_norm
from backend.app.db import Base
from backend.app.inventory_service import update_material
from backend.app.models import Color, Material, MaterialKind, MaterialNorm
from backend.app.schemas import MaterialInput, NormInput


def test_legacy_material_edit_keeps_unchanged_links_and_clears_stale_color():
    with create_engine("sqlite://").begin() as connection:
        Base.metadata.create_all(connection)
        with Session(connection) as db:
            color = Color(name="Розовый", hex_code="#D98DAE")
            kind = MaterialKind(code="RIBBON", name="Лента")
            db.add_all([color, kind])
            db.flush()
            material = Material(
                name="Лента",
                kind=kind.code,
                kind_id=kind.id,
                unit="м",
                color=color.name,
                color_id=color.id,
            )
            db.add(material)
            db.commit()
            updated = update_material(
                db,
                material.id,
                MaterialInput(
                    name="Лента", kind="RIBBON", color="Белый", unit="м", sale_price=12
                ),
            )
            assert updated.color_id is None
            assert updated.kind_id == kind.id
            assert "kind_id" not in obj(updated)


def test_legacy_norm_edit_clears_stale_kind():
    with create_engine("sqlite://").begin() as connection:
        Base.metadata.create_all(connection)
        with Session(connection) as db:
            kind = MaterialKind(code="RIBBON", name="Лента")
            db.add(kind)
            db.flush()
            norm = MaterialNorm(
                kind=kind.code, kind_id=kind.id, min_stems=1, quantity=1
            )
            db.add(norm)
            db.commit()
            response = update_norm(
                norm.id, NormInput(kind="PAPER", min_stems=1, quantity=1), db
            )
            assert norm.kind_id is None
            assert "kind_id" not in response
