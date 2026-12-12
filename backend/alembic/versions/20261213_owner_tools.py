"""Owner tools: stock minimums, paid amounts, cut status and plan versions."""

from alembic import op

revision = "20261213_owner_tools"
down_revision = "20261213_plot_colors"


def upgrade():
    op.execute(
        "ALTER TABLE materials ADD min_stock numeric(12,3) NOT NULL DEFAULT 0 CHECK(min_stock>=0)"
    )
    op.execute(
        "ALTER TABLE bushes ADD cut_status varchar(10) NOT NULL DEFAULT 'NONE' CHECK(cut_status IN ('NONE','PARTIAL','DONE'))"
    )
    op.execute(
        "ALTER TABLE cut_batches ADD expires_on date, ADD priority boolean NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE orders ADD paid_amount numeric(12,2) NOT NULL DEFAULT 0 CHECK(paid_amount>=0)"
    )
    op.execute("UPDATE orders SET paid_amount=total WHERE is_paid")
    op.execute(
        """CREATE TABLE plan_versions (id serial primary key, year int NOT NULL,
        saved_at timestamptz NOT NULL DEFAULT now(), start_date date NOT NULL,
        end_date date NOT NULL, planned_revenue numeric(12,2) NOT NULL,
        lines jsonb NOT NULL DEFAULT '[]'::jsonb)"""
    )
    op.execute("CREATE INDEX plan_versions_year ON plan_versions (year)")


def downgrade():
    op.drop_table("plan_versions")
    op.execute("ALTER TABLE orders DROP paid_amount")
    op.execute("ALTER TABLE cut_batches DROP expires_on, DROP priority")
    op.execute("ALTER TABLE bushes DROP cut_status")
    op.execute("ALTER TABLE materials DROP min_stock")
