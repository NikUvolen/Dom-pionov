"""Group operations, simple availability expectations and fixed seasonal amounts."""

from alembic import op

revision = "20261213_daily"
down_revision = "20261213_kiosk"


def upgrade():
    op.execute(
        """ALTER TABLE flower_varieties ADD expected_on date, ADD expected_buds int NOT NULL DEFAULT 0, ADD expected_open int NOT NULL DEFAULT 0, ADD CHECK(expected_buds>=0 AND expected_open>=0)"""
    )
    op.execute(
        "ALTER TABLE bushes ADD planted_year int CHECK(planted_year BETWEEN 1800 AND 9999)"
    )
    op.execute(
        "CREATE UNIQUE INDEX bush_spot ON bushes (x_norm,y_norm) WHERE is_active"
    )
    op.execute(
        "ALTER TABLE materials ADD per_bouquet numeric(12,3) NOT NULL DEFAULT 1 CHECK(per_bouquet>0), ADD category varchar(20)"
    )
    op.execute(
        "ALTER TABLE material_movements ADD purchase_price numeric(12,2) CHECK(purchase_price>=0)"
    )
    op.execute("""CREATE TABLE plan_lines (id serial primary key, plan_id int NOT NULL REFERENCES season_plans ON DELETE CASCADE,
    variety_id int NOT NULL REFERENCES flower_varieties, quantity int NOT NULL,unit_price numeric(12,2) NOT NULL, UNIQUE(plan_id,variety_id), CHECK(quantity>0 AND unit_price>=0))""")
    op.execute(
        """CREATE TABLE operations (id serial primary key,user_id int NOT NULL REFERENCES users,token varchar(64) NOT NULL, UNIQUE(user_id,token))"""
    )


def downgrade():
    op.drop_table("operations")
    op.drop_table("plan_lines")
    op.execute("ALTER TABLE material_movements DROP purchase_price")
    op.execute("ALTER TABLE materials DROP per_bouquet, DROP category")
    op.execute("DROP INDEX bush_spot")
    op.execute("ALTER TABLE bushes DROP planted_year")
    op.execute(
        "ALTER TABLE flower_varieties DROP expected_on,DROP expected_buds,DROP expected_open"
    )
