"""Store verified analytics metadata without changing imported sales.

Revision ID: d2a100000003
Revises: d2a100000002
"""

import sqlalchemy as sa
from alembic import op

revision = "d2a100000003"
down_revision = "d2a100000002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("legacy_sales", sa.Column("variety_id", sa.Integer()))
    op.add_column("legacy_sales", sa.Column("linked_order_id", sa.Integer()))
    op.add_column(
        "legacy_sales",
        sa.Column(
            "revenue_basis", sa.String(12), nullable=False, server_default="UNKNOWN"
        ),
    )
    op.create_foreign_key(
        "fk_legacy_sales_variety_id",
        "legacy_sales",
        "flower_varieties",
        ["variety_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_legacy_sales_linked_order_id",
        "legacy_sales",
        "orders",
        ["linked_order_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_legacy_sales_revenue_basis",
        "legacy_sales",
        "revenue_basis IN ('UNKNOWN', 'FLOWERS_ONLY', 'TOTAL')",
    )
    op.create_index("ix_legacy_sales_sold_on", "legacy_sales", ["sold_on"])
    op.create_index(
        "ix_legacy_sales_linked_order_id", "legacy_sales", ["linked_order_id"]
    )
    op.create_index(
        "ix_legacy_sales_variety_id_sold_on", "legacy_sales", ["variety_id", "sold_on"]
    )
    op.create_table(
        "historical_seasons",
        sa.Column("year", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.CheckConstraint(
            "year BETWEEN 1 AND 9999", name="ck_historical_seasons_year"
        ),
        sa.CheckConstraint(
            "start_date <= end_date", name="ck_historical_seasons_dates"
        ),
    )
    op.create_table(
        "historical_season_coverage",
        sa.Column(
            "season_year",
            sa.Integer(),
            sa.ForeignKey("historical_seasons.year"),
            primary_key=True,
        ),
        sa.Column("metric", sa.String(16), primary_key=True),
        sa.Column(
            "confirmed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column(
            "confirmed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "metric IN ('SOLD_STEMS', 'FLOWER_REVENUE', 'CUT_STEMS')",
            name="ck_historical_season_coverage_metric",
        ),
    )


def downgrade() -> None:
    op.execute(
        """DO $$
        BEGIN
            LOCK TABLE historical_seasons, historical_season_coverage, legacy_sales
                IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (SELECT 1 FROM historical_seasons)
                OR EXISTS (
                    SELECT 1 FROM legacy_sales
                    WHERE variety_id IS NOT NULL OR linked_order_id IS NOT NULL
                        OR revenue_basis <> 'UNKNOWN'
                )
            THEN
                RAISE EXCEPTION 'Cannot downgrade with verified historical sales data';
            END IF;
        END
        $$"""
    )
    op.drop_table("historical_season_coverage")
    op.drop_table("historical_seasons")
    op.drop_index("ix_legacy_sales_variety_id_sold_on", table_name="legacy_sales")
    op.drop_index("ix_legacy_sales_linked_order_id", table_name="legacy_sales")
    op.drop_index("ix_legacy_sales_sold_on", table_name="legacy_sales")
    op.drop_constraint("ck_legacy_sales_revenue_basis", "legacy_sales", type_="check")
    op.drop_constraint(
        "fk_legacy_sales_linked_order_id", "legacy_sales", type_="foreignkey"
    )
    op.drop_constraint("fk_legacy_sales_variety_id", "legacy_sales", type_="foreignkey")
    op.drop_column("legacy_sales", "revenue_basis")
    op.drop_column("legacy_sales", "linked_order_id")
    op.drop_column("legacy_sales", "variety_id")
