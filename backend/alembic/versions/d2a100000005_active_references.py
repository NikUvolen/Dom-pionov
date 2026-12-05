"""Preserve plots and norms when archived."""

import sqlalchemy as sa
from alembic import op

revision = "d2a100000005"
down_revision = "d2a100000004"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("plots", "material_norms"):
        op.add_column(
            table,
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        )


def downgrade():
    op.drop_column("material_norms", "active")
    op.drop_column("plots", "active")
