import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic import command

from backend.app.schemas import VisualProfile


def test_armani_migration_preserves_seller_edits(monkeypatch):
    path = Path(__file__).parents[1] / "alembic/versions/d2a100000009_armani_profile.py"
    spec = importlib.util.spec_from_file_location("armani_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = sa.create_engine("sqlite://")
    metadata = sa.MetaData()
    table = sa.Table(
        "flower_varieties",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String),
        sa.Column("name_ru", sa.String),
        sa.Column("original_name", sa.String),
        sa.Column("description", sa.Text),
        sa.Column("visual_profile_id", sa.String),
        sa.Column("visual_profile", sa.JSON),
    )
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            table.insert(),
            [
                {
                    "id": 1,
                    "name": "Армани",
                    "name_ru": "Армани",
                    "description": "",
                    "original_name": None,
                    "visual_profile_id": None,
                    "visual_profile": None,
                },
                {
                    "id": 2,
                    "name": "Armani",
                    "name_ru": "Armani",
                    "description": "Свое описание",
                    "original_name": "Custom",
                    "visual_profile_id": "custom",
                    "visual_profile": {"id": "custom"},
                },
                {
                    "id": 4,
                    "name": "Армани",
                    "name_ru": "Армани",
                    "description": "Цветовая группа: бордовый. Цена указана за один срезанный стебель.",
                    "original_name": None,
                    "visual_profile_id": None,
                    "visual_profile": {"id": "seller-custom"},
                },
                {
                    "id": 3,
                    "name": "Другой сорт",
                    "name_ru": "Другой сорт",
                    "description": "",
                    "original_name": None,
                    "visual_profile_id": None,
                    "visual_profile": None,
                },
            ],
        )
        monkeypatch.setattr(module.op, "get_bind", lambda: conn)
        module.upgrade()
        rows = conn.execute(sa.select(table).order_by(table.c.id)).mappings().all()
        assert rows[0]["description"] and rows[0]["original_name"] == "Armani"
        assert rows[0]["visual_profile_id"] == "pv-026"
        profile = VisualProfile.model_validate(rows[0]["visual_profile"])
        assert profile.renderMode == "ASSET" and profile.primaryColor != "#e6c1ca"
        assert profile.visualAsset.endswith("pv-026-open.webp")
        assert profile.visualAssetBud.endswith("pv-026-bud.webp")
        assert rows[1]["description"] == "Свое описание"
        assert rows[1]["original_name"] == "Custom"
        assert rows[1]["visual_profile"] == {"id": "custom"}
        assert rows[2]["visual_profile"] is None
        assert rows[3]["description"] == module.DESCRIPTION
        assert rows[3]["visual_profile"] == {"id": "seller-custom"}
        assert rows[3]["visual_profile_id"] is None
        before = [dict(row) for row in rows]
        module.upgrade()
        assert [
            dict(row)
            for row in conn.execute(sa.select(table).order_by(table.c.id)).mappings()
        ] == before


def test_armani_postgres_upgrade(redesign_migration_db):
    config, engine = redesign_migration_db
    command.upgrade(config, "d2a100000008")
    with engine.begin() as conn:
        conn.execute(
            sa.text("""
            INSERT INTO flower_varieties (id, name, name_ru, color, price, description, active)
            VALUES (918, 'Армани', 'Армани', 'Бордовый', 400, '', true)
        """)
        )
    command.upgrade(config, "d2a100000009")
    with engine.connect() as conn:
        row = (
            conn.execute(
                sa.text("""
            SELECT description, original_name, visual_profile_id, visual_profile
            FROM flower_varieties WHERE id = 918
        """)
            )
            .mappings()
            .one()
        )
        assert row["description"] and row["original_name"] == "Armani"
        assert row["visual_profile_id"] == "pv-026"
        VisualProfile.model_validate(row["visual_profile"])
