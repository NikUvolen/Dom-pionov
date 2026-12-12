"""Colored plot outlines for the garden map."""

from alembic import op

revision = "20261213_plot_colors"
down_revision = "20261213_plot_areas"

COLORS = (
    "#b23b5d",
    "#2f7d63",
    "#3c6ea5",
    "#b1762a",
    "#7a4f9e",
    "#2f8f90",
    "#a64b33",
    "#667a2b",
)


def upgrade():
    values = ", ".join(f"'{color}'" for color in COLORS)
    op.execute("ALTER TABLE plots ADD color varchar(20)")
    op.execute(
        f"""UPDATE plots SET color = (ARRAY[{values}])[1 + (id - 1) % {len(COLORS)}]"""
    )
    op.execute("ALTER TABLE plots ALTER COLUMN color SET NOT NULL")


def downgrade():
    op.execute("ALTER TABLE plots DROP color")
