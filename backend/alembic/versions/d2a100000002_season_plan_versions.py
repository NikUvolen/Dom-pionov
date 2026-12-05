"""Extend season plans and preserve approved versions.

Revision ID: d2a100000002
Revises: d2a100000001
"""

import sqlalchemy as sa
from alembic import op

revision = "d2a100000002"
down_revision = "d2a100000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("season_plans", sa.Column("start_date", sa.Date()))
    op.add_column("season_plans", sa.Column("end_date", sa.Date()))
    op.add_column(
        "season_plans",
        sa.Column("status", sa.String(16), nullable=False, server_default="APPROVED"),
    )
    op.alter_column("season_plans", "approved_at", nullable=True)
    op.create_check_constraint(
        "ck_season_plans_status",
        "season_plans",
        "(status = 'DRAFT' AND approved_at IS NULL) OR "
        "(status = 'APPROVED' AND approved_at IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_season_plans_date_range", "season_plans", "end_date >= start_date"
    )

    op.create_table(
        "season_plan_varieties",
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("season_plans.id"), primary_key=True
        ),
        sa.Column(
            "variety_id",
            sa.Integer(),
            sa.ForeignKey("flower_varieties.id"),
            primary_key=True,
        ),
        sa.Column("bush_count", sa.Integer(), nullable=False),
        sa.Column("opening_stems", sa.Integer(), nullable=False),
        sa.Column("planned_cut_stems", sa.Integer(), nullable=False),
        sa.Column("planned_sold_stems", sa.Integer(), nullable=False),
        sa.Column("revenue_override", sa.Numeric(24, 2)),
        sa.CheckConstraint(
            "bush_count >= 0 AND opening_stems >= 0 AND planned_cut_stems >= 0 "
            "AND planned_sold_stems >= 0 AND revenue_override >= 0",
            name="ck_season_plan_varieties_nonnegative",
        ),
        sa.CheckConstraint(
            "planned_sold_stems <= CAST(planned_cut_stems AS BIGINT) + opening_stems",
            name="ck_season_plan_varieties_sales_supply",
        ),
    )
    op.create_index(
        "ix_season_plan_varieties_variety_id", "season_plan_varieties", ["variety_id"]
    )
    op.create_table(
        "season_plan_versions",
        sa.Column(
            "plan_id", sa.Integer(), sa.ForeignKey("season_plans.id"), primary_key=True
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date()),
        sa.Column("end_date", sa.Date()),
        sa.Column("bush_count", sa.Integer(), nullable=False),
        sa.Column("per_bush", sa.Numeric(12, 2), nullable=False),
        sa.Column("planned_revenue", sa.Numeric(24, 2), nullable=False),
        sa.Column("variety_snapshot", sa.JSON(none_as_null=True)),
        sa.Column("approved_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version > 0", name="ck_season_plan_versions_number"),
        sa.CheckConstraint(
            "end_date >= start_date", name="ck_season_plan_versions_date_range"
        ),
        sa.CheckConstraint(
            "json_typeof(variety_snapshot) = 'array'",
            name="ck_season_plan_versions_variety_snapshot",
        ),
    )
    op.execute(
        """
        INSERT INTO season_plan_versions
            (plan_id, version, year, bush_count, per_bush, planned_revenue, approved_at)
        SELECT id, 1, year, bush_count, per_bush, bush_count * per_bush, approved_at
        FROM season_plans
        """
    )
    op.execute(
        """
        CREATE FUNCTION reject_season_plan_version_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Approved season plan versions are immutable'
                USING ERRCODE = 'check_violation';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER season_plan_versions_immutable
        BEFORE UPDATE OR DELETE ON season_plan_versions
        FOR EACH ROW EXECUTE FUNCTION reject_season_plan_version_change()
        """
    )


def downgrade() -> None:
    op.execute(
        """
        LOCK TABLE season_plans, season_plan_varieties, season_plan_versions
        IN ACCESS EXCLUSIVE MODE
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM season_plan_varieties)
                OR EXISTS (
                    SELECT 1 FROM season_plans
                    WHERE status <> 'APPROVED' OR start_date IS NOT NULL OR end_date IS NOT NULL
                )
                OR EXISTS (
                    SELECT 1 FROM season_plan_versions v JOIN season_plans p ON p.id = v.plan_id
                    WHERE v.version <> 1 OR v.variety_snapshot IS NOT NULL
                        OR v.start_date IS NOT NULL OR v.end_date IS NOT NULL
                        OR v.approved_by IS NOT NULL OR v.year <> p.year
                        OR v.bush_count <> p.bush_count OR v.per_bush <> p.per_bush
                        OR v.planned_revenue <> p.bush_count * p.per_bush
                        OR v.approved_at <> p.approved_at
                )
            THEN
                RAISE EXCEPTION 'Downgrade would discard season plan data';
            END IF;
        END;
        $$
        """
    )
    op.drop_table("season_plan_versions")
    op.execute("DROP FUNCTION reject_season_plan_version_change()")
    op.drop_table("season_plan_varieties")
    op.drop_constraint("ck_season_plans_date_range", "season_plans", type_="check")
    op.drop_constraint("ck_season_plans_status", "season_plans", type_="check")
    op.alter_column("season_plans", "approved_at", nullable=False)
    op.drop_column("season_plans", "status")
    op.drop_column("season_plans", "end_date")
    op.drop_column("season_plans", "start_date")
