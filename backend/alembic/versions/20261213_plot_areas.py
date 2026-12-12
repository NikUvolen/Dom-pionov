"""Normalized plot outlines for the garden map."""

from alembic import op

revision = "20261213_plot_areas"
down_revision = "20261213_daily"


def upgrade():
    op.execute("ALTER TABLE plots ADD points jsonb")


def downgrade():
    op.execute("ALTER TABLE plots DROP points")
