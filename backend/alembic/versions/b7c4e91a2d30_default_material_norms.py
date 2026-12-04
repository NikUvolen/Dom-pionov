"""Seed default material consumption norms when missing.

Revision ID: b7c4e91a2d30
Revises: f4e8c02b16d1
"""

from decimal import Decimal

import sqlalchemy as sa
from alembic import op

revision = "b7c4e91a2d30"
down_revision = "f4e8c02b16d1"
branch_labels = None
depends_on = None

DEFAULT_NORMS = [
    # FILM & PAPER (TZ 7.6)
    ("FILM", 1, 9, Decimal("0.6000"), Decimal("0.0000")),
    ("FILM", 10, 19, Decimal("0.9000"), Decimal("0.0000")),
    ("FILM", 20, 29, Decimal("1.2000"), Decimal("0.0000")),
    ("FILM", 30, None, Decimal("1.5000"), Decimal("0.3000")),
    ("PAPER", 1, 9, Decimal("0.6000"), Decimal("0.0000")),
    ("PAPER", 10, 19, Decimal("0.9000"), Decimal("0.0000")),
    ("PAPER", 20, 29, Decimal("1.2000"), Decimal("0.0000")),
    ("PAPER", 30, None, Decimal("1.5000"), Decimal("0.3000")),
    # RIBBON (TZ 7.6)
    ("RIBBON", 1, 9, Decimal("0.7000"), Decimal("0.0000")),
    ("RIBBON", 10, 19, Decimal("1.0000"), Decimal("0.0000")),
    ("RIBBON", 20, 29, Decimal("1.3000"), Decimal("0.0000")),
    ("RIBBON", 30, None, Decimal("1.6000"), Decimal("0.2000")),
]


def upgrade() -> None:
    bind = op.get_bind()
    table = sa.table(
        "material_norms",
        sa.column("kind", sa.String),
        sa.column("min_stems", sa.Integer),
        sa.column("max_stems", sa.Integer),
        sa.column("quantity", sa.Numeric),
        sa.column("increment_per_ten", sa.Numeric),
    )
    existing_kinds = {
        row[0] for row in bind.execute(sa.select(sa.distinct(table.c.kind))).fetchall()
    }
    rows = [
        {
            "kind": kind,
            "min_stems": min_s,
            "max_stems": max_s,
            "quantity": qty,
            "increment_per_ten": inc,
        }
        for kind, min_s, max_s, qty, inc in DEFAULT_NORMS
        if kind not in existing_kinds
    ]
    if rows:
        op.bulk_insert(table, rows)


def downgrade() -> None:
    pass
