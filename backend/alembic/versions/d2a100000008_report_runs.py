"""Persist immutable inputs and results for preview and export."""

import sqlalchemy as sa
from alembic import op

revision = "d2a100000008"
down_revision = "d2a100000007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("preordered", sa.Boolean, nullable=True))
    op.execute(
        """UPDATE orders SET preordered = TRUE
        WHERE resource_status = 'FORECAST_RESERVED'
           OR EXISTS (
             SELECT 1 FROM flower_reservations
             WHERE order_id = orders.id AND forecast_id IS NOT NULL
           )"""
    )
    op.create_table(
        "report_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "owner_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
    )
    op.create_index("ix_report_runs_owner_id", "report_runs", ["owner_id"])
    op.create_index("ix_report_runs_expires_at", "report_runs", ["expires_at"])


def downgrade() -> None:
    op.drop_table("report_runs")
    op.drop_column("orders", "preordered")
