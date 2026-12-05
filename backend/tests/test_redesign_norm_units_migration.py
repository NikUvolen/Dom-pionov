from decimal import Decimal

import pytest
from alembic import command
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.models import Material
from backend.app.order_service import resolve_material_quantity


def test_upgrade_preserves_legacy_material_calculation(redesign_migration_db):
    config, engine = redesign_migration_db
    command.upgrade(config, "d2a100000003")
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM material_norms WHERE kind = 'PAPER'"))
        conn.execute(
            text(
                "INSERT INTO material_norms (kind, min_stems, max_stems, quantity, increment_per_ten) VALUES ('PAPER', 1, NULL, 2.5, 0)"
            )
        )
        conn.execute(
            text("""INSERT INTO materials (id, name, kind, unit, kind_id, unit_id, sale_price, unit_cost, stock, reserved, active)
            SELECT 900, 'Legacy paper', 'PAPER', 'шт', k.id, u.id, 10, 2, 20, 0, true
            FROM material_kinds k, measurement_units u WHERE k.code='PAPER' AND u.code='PCS'""")
        )
    command.upgrade(config, "d2a100000005")
    with Session(engine) as db:
        material = db.get(Material, 900)
        assert material is not None and material.legacy_norm_allowed
        assert (
            db.scalar(text("SELECT unit_id FROM material_norms WHERE kind='PAPER'"))
            is None
        )
        assert resolve_material_quantity(
            db, material.kind, 1, material.unit_id, material.legacy_norm_allowed
        ) == Decimal("2.5")
        with pytest.raises(HTTPException):
            resolve_material_quantity(db, material.kind, 1, material.unit_id, False)


def test_active_migration_preserves_existing_rows(redesign_migration_db):
    config, engine = redesign_migration_db
    command.upgrade(config, "d2a100000004")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO plots (code, note) VALUES ('P1', 'legacy')"))
        conn.execute(
            text(
                "INSERT INTO material_norms (kind, min_stems, quantity, increment_per_ten) VALUES ('OTHER', 1, 1, 0)"
            )
        )
    command.upgrade(config, "d2a100000005")
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT active FROM plots WHERE code = 'P1'")) is True
        assert (
            conn.scalar(text("SELECT active FROM material_norms WHERE kind = 'OTHER'"))
            is True
        )
