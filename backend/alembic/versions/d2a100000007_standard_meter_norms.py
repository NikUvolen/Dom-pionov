"""Copy unchanged standard norms to the explicit metre unit."""

from decimal import Decimal

import sqlalchemy as sa
from alembic import op

revision = "d2a100000007"
down_revision = "d2a100000006"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    unit_id = bind.scalar(sa.text("SELECT id FROM measurement_units WHERE code = 'M'"))
    if unit_id is None:
        return
    for kind in ("RIBBON", "PAPER", "FILM"):
        existing = bind.scalar(
            sa.text(
                "SELECT count(*) FROM material_norms WHERE kind = :kind AND unit_id = :unit"
            ),
            {"kind": kind, "unit": unit_id},
        )
        if existing:
            continue
        rows = bind.execute(
            sa.text("""SELECT min_stems, max_stems, quantity, increment_per_ten, active
            FROM material_norms WHERE kind = :kind AND unit_id IS NULL ORDER BY min_stems"""),
            {"kind": kind},
        ).all()
        base = (
            ["0.7", "1.0", "1.3", "1.6"]
            if kind == "RIBBON"
            else ["0.6", "0.9", "1.2", "1.5"]
        )
        increment = Decimal("0.2") if kind == "RIBBON" else Decimal("0.3")
        expected = [
            (1, 9, Decimal(base[0]), Decimal(0), True),
            (10, 19, Decimal(base[1]), Decimal(0), True),
            (20, 29, Decimal(base[2]), Decimal(0), True),
            (30, None, Decimal(base[3]), increment, True),
        ]
        if [tuple(row) for row in rows] != expected:
            continue
        bind.execute(
            sa.text("""INSERT INTO material_norms (kind, kind_id, unit_id, min_stems, max_stems, quantity, increment_per_ten, active)
            SELECT n.kind, n.kind_id, :unit, n.min_stems, n.max_stems, n.quantity, n.increment_per_ten, n.active
            FROM material_norms n WHERE n.kind = :kind AND n.unit_id IS NULL"""),
            {"kind": kind, "unit": unit_id},
        )


def downgrade():
    # Keep norms that may have been edited by the seller.
    pass
