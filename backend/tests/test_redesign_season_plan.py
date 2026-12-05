from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from backend.app.admin_service import approve_season_plan
from backend.app.db import Base
from backend.app.models import Bush, Plot, SeasonPlanVersion, Variety
from backend.app.schemas import SeasonPlanInput


def test_legacy_approval_creates_snapshot_without_changing_response():
    with create_engine("sqlite://").begin() as connection:
        Base.metadata.create_all(connection)
        with Session(connection) as db:
            plot = Plot(code="test-plot")
            variety = Variety(name="Test", name_ru="Сорт", color="pink", price=100)
            db.add_all([plot, variety])
            db.flush()
            bush = Bush(code="test-bush", plot_id=plot.id, variety_id=variety.id)
            db.add(bush)
            db.commit()

            approved = approve_season_plan(
                SeasonPlanInput(year=2027, per_bush=Decimal("5000.00")), db
            )
            assert set(approved) == {
                "id",
                "year",
                "bush_count",
                "per_bush",
                "approved_at",
            }
            bush.active = False
            variety.name_ru = "Новое название"
            db.commit()
            snapshot = db.scalars(select(SeasonPlanVersion)).one()
            assert (snapshot.plan_id, snapshot.version, snapshot.bush_count) == (
                approved["id"],
                1,
                1,
            )
            assert snapshot.planned_revenue == Decimal("5000.00")
            assert snapshot.start_date is snapshot.end_date is None
            assert snapshot.variety_snapshot == [
                {
                    "variety_id": variety.id,
                    "variety_name": "Сорт",
                    "bush_count": 1,
                    "opening_stems": None,
                    "planned_cut_stems": None,
                    "planned_sold_stems": None,
                    "revenue_override": None,
                    "planned_revenue": "5000.00",
                }
            ]


def test_season_migration_preserves_approval_and_protects_versions(
    redesign_migration_db,
):
    config, engine = redesign_migration_db
    command.upgrade(config, "b7c4e91a2d30")
    with engine.begin() as connection:
        original = connection.execute(
            text("""
                INSERT INTO season_plans (year, bush_count, per_bush, approved_at)
                VALUES (2024, 17, 5100.23, '2024-05-01T10:00:00+08:00')
                RETURNING id, year, bush_count, per_bush, approved_at
                """)
        ).one()
    command.upgrade(config, "d2a100000002")
    with engine.begin() as connection:
        assert connection.execute(
            text("""
                SELECT plan_id, year, bush_count, per_bush, approved_at,
                    version, planned_revenue, variety_snapshot
                FROM season_plan_versions
                """)
        ).one() == (*original, 1, Decimal("86703.91"), None)
    command.downgrade(config, "d2a100000001")
    with engine.begin() as connection:
        assert (
            connection.execute(
                text(
                    "SELECT id, year, bush_count, per_bush, approved_at FROM season_plans"
                )
            ).one()
            == original
        )
    command.upgrade(config, "d2a100000002")
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO flower_varieties (id, name, color, price, description, active)
                VALUES (45, 'Тестовый сорт', 'pink', 500, '', true)
                """)
        )
        connection.execute(
            text(
                "INSERT INTO season_plan_varieties VALUES (1, 45, 17, 2, 30, 32, NULL)"
            )
        )
        for invalid_sql in (
            "INSERT INTO season_plan_varieties VALUES (1, 45, 17, 2, 30, 32, NULL)",
            "INSERT INTO season_plan_varieties VALUES (1, -999, 17, 2, 30, 32, NULL)",
            "UPDATE season_plan_varieties SET planned_sold_stems = 33",
            "UPDATE season_plan_varieties SET bush_count = -1",
            "UPDATE season_plans SET status = 'DRAFT'",
            "UPDATE season_plans SET start_date = '2024-07-01', end_date = '2024-06-01'",
            "UPDATE season_plan_versions SET bush_count = 1",
            "DELETE FROM season_plan_versions",
        ):
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(text(invalid_sql))
        connection.execute(
            text("""
                INSERT INTO season_plan_versions
                    (plan_id, version, year, bush_count, per_bush, planned_revenue,
                     variety_snapshot, approved_at)
                VALUES (1, 2, 2024, 17, 5100.23, 86000, '[]', now())
                """)
        )
        assert connection.execute(
            text("SELECT planned_revenue FROM season_plan_versions ORDER BY version")
        ).scalars().all() == [Decimal("86703.91"), Decimal("86000.00")]
    with pytest.raises(DBAPIError, match="Downgrade would discard season plan data"):
        command.downgrade(config, "d2a100000001")
