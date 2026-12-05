import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def test_catalog_migration_preserves_materials_and_rejects_bad_dictionary_data(
    redesign_migration_db,
):
    config, engine = redesign_migration_db
    command.upgrade(config, "b7c4e91a2d30")
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO materials
                    (id, name, kind, color, unit, sale_price, unit_cost,
                     stock, reserved, active)
                VALUES
                    (91, 'Existing ribbon', 'RIBBON', ' Розовый ', 'м',
                     12.30, 2.1500, 25.7500, 1.5000, true),
                    (92, 'Existing paper', 'PAPER', 'Авторский цвет', 'шт.',
                     41.00, 13.2300, 6, 0, true)
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO flower_varieties
                    (id, name, color, price, description, active)
                VALUES (93, 'Existing cultivar', 'pink', 510, 'Edited live', true)
                """
            )
        )
        legacy = (
            conn.execute(text("SELECT * FROM materials ORDER BY id")).mappings().all()
        )

    command.upgrade(config, "d2a100000001")
    with engine.begin() as conn:
        migrated = (
            conn.execute(text("SELECT * FROM materials ORDER BY id")).mappings().all()
        )
        assert [
            {key: row[key] for key in previous}
            for row, previous in zip(migrated, legacy, strict=True)
        ] == legacy
        assert conn.execute(
            text(
                """
                SELECT k.code, c.hex_code, u.code
                FROM materials m
                JOIN material_kinds k ON k.id = m.kind_id
                JOIN measurement_units u ON u.id = m.unit_id
                LEFT JOIN colors c ON c.id = m.color_id
                ORDER BY m.id
                """
            )
        ).all() == [("RIBBON", "#D98DAE", "M"), ("PAPER", None, "PCS")]
        assert (
            conn.scalar(
                text("SELECT count(*) FROM material_norms WHERE kind_id IS NULL")
            )
            == 0
        )
        assert conn.execute(
            text(
                """
                SELECT description, shade, bloom_diameter_max_cm
                FROM flower_varieties WHERE id = 93
                """
            )
        ).one() == ("Edited live", None, None)

        for statement in (
            "INSERT INTO colors (name, hex_code) VALUES ('Тест', '#00FG00')",
            "INSERT INTO colors (name, hex_code) VALUES (' РОЗО ВЫЙ ', '#ABCDEF')",
            "UPDATE materials SET color_id = -1 WHERE id = 91",
            "UPDATE flower_varieties SET bud_diameter_min_cm = -1 WHERE id = 93",
            """
            UPDATE flower_varieties
            SET stem_length_min_cm = 60, stem_length_max_cm = 50
            WHERE id = 93
            """,
        ):
            with pytest.raises(IntegrityError), conn.begin_nested():
                conn.execute(text(statement))

    command.downgrade(config, "b7c4e91a2d30")
    with engine.begin() as conn:
        assert (
            conn.execute(text("SELECT * FROM materials ORDER BY id")).mappings().all()
            == legacy
        )
