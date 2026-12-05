"""Allow explicit units for material norms without guessing legacy units."""

import sqlalchemy as sa
from alembic import op

revision = "d2a100000004"
down_revision = "d2a100000003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "materials",
        sa.Column(
            "legacy_norm_allowed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.alter_column("materials", "legacy_norm_allowed", server_default=sa.false())
    op.add_column("material_norms", sa.Column("unit_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_material_norms_unit_id",
        "material_norms",
        "measurement_units",
        ["unit_id"],
        ["id"],
    )
    op.create_index("ix_material_norms_unit_id", "material_norms", ["unit_id"])


def downgrade():
    op.drop_column("materials", "legacy_norm_allowed")
    op.drop_index("ix_material_norms_unit_id", table_name="material_norms")
    op.drop_constraint(
        "fk_material_norms_unit_id", "material_norms", type_="foreignkey"
    )
    op.drop_column("material_norms", "unit_id")
