from datetime import date
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError


def test_redesign_history_migration_preserves_import_and_checks_new_metadata(
    redesign_migration_db,
):
    config, engine = redesign_migration_db
    command.upgrade(config, "b7c4e91a2d30")
    with engine.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO legacy_sales
                    (id, source, source_id, variety, quantity, sold_on, amount)
                VALUES
                    (13, 'Тетрадь', '001', 'Точное название', 17, NULL, NULL),
                    (14, 'Тетрадь', '002', 'Точное название', 19, '2025-06-01', 1250.25)
                """)
        )
    command.upgrade(config, "d2a100000003")
    expected = [
        (13, "Тетрадь", "001", "Точное название", 17, None, None),
        (
            14,
            "Тетрадь",
            "002",
            "Точное название",
            19,
            date(2025, 6, 1),
            Decimal("1250.25"),
        ),
    ]
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT * FROM legacy_sales ORDER BY id")
        ).all() == [(*row, None, None, "UNKNOWN") for row in expected]
        connection.execute(
            text("""
                INSERT INTO users (id, phone, name, password_hash, role, phone_verified)
                VALUES (1, '+79990000001', 'Продавец', 'unused-test-hash', 'SELLER', true)
                """)
        )
        connection.execute(
            text(
                "INSERT INTO historical_seasons VALUES (2025, '2025-06-01', '2025-07-31')"
            )
        )
        connection.execute(
            text("""
                INSERT INTO historical_season_coverage (season_year, metric, confirmed_by)
                VALUES (2025, 'SOLD_STEMS', 1), (2025, 'FLOWER_REVENUE', 1)
                """)
        )
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM historical_season_coverage WHERE confirmed_at IS NOT NULL"
                )
            ).scalar_one()
            == 2
        )
        for invalid_sql in (
            "INSERT INTO historical_seasons VALUES (2024, '2024-07-01', '2024-06-01')",
            "INSERT INTO historical_season_coverage (season_year, metric, confirmed_by) VALUES (2025, 'SOLD_STEMS', 1)",
            "INSERT INTO historical_season_coverage (season_year, metric, confirmed_by) VALUES (2025, 'UNKNOWN', 1)",
            "INSERT INTO historical_season_coverage (season_year, metric, confirmed_by) VALUES (2025, 'CUT_STEMS', -1)",
            "INSERT INTO historical_season_coverage (season_year, metric, confirmed_by) VALUES (2024, 'CUT_STEMS', 1)",
            "UPDATE legacy_sales SET variety_id = -1 WHERE id = 13",
            "UPDATE legacy_sales SET linked_order_id = -1 WHERE id = 13",
            "UPDATE legacy_sales SET revenue_basis = 'GUESSED' WHERE id = 13",
            "UPDATE legacy_sales SET source_id = '001' WHERE id = 14",
        ):
            with pytest.raises(IntegrityError), connection.begin_nested():
                connection.execute(text(invalid_sql))

    command.downgrade(config, "d2a100000002")
    with engine.connect() as connection:
        assert (
            connection.execute(text("SELECT * FROM legacy_sales ORDER BY id")).all()
            == expected
        )

    command.upgrade(config, "d2a100000003")
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE legacy_sales SET revenue_basis = 'FLOWERS_ONLY' WHERE id = 14")
        )
    with pytest.raises(
        DBAPIError, match="Cannot downgrade with verified historical sales data"
    ):
        command.downgrade(config, "d2a100000002")
    with engine.connect() as connection:
        assert (
            connection.execute(
                text("SELECT revenue_basis FROM legacy_sales WHERE id = 14")
            ).scalar_one()
            == "FLOWERS_ONLY"
        )
