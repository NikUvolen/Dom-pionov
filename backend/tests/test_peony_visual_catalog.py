import json
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app import admin_service, catalog
from backend.app.db import Base
from backend.app.models import Variety
from backend.app.schemas import VarietyInput

DATA = Path(__file__).parents[1] / "app/data/peony_visual_profiles.json"


def test_25_individual_profiles_are_complete_and_distinct():
    profiles = json.loads(DATA.read_text())
    assert len(profiles) == 25
    assert len({p["id"] for p in profiles}) == 25
    assert len({p["nameRu"] for p in profiles}) == 25
    assert all(
        p["primaryColor"].startswith("#") and p["visualVariants"] for p in profiles
    )
    assert len({p["flowerForm"] for p in profiles}) >= 4
    assert (
        next(p for p in profiles if p["id"] == "pv-024")["centerType"] == "STAMINODES"
    )
    assert (
        next(p for p in profiles if p["id"] == "pv-025")["colorPattern"]
        == "BASE_FLARES"
    )
    assert [p["id"] for p in profiles if p["preliminary"]] == [
        "pv-004",
        "pv-007",
        "pv-016",
    ]


def test_catalog_search_and_edit_preserves_visual_data():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    profile = json.loads(DATA.read_text())[0]
    with Session(engine) as db:
        v = Variety(
            name="Боул оф Крим",
            name_ru="Боул оф Крим",
            original_name="Bowl of Cream",
            visual_profile_id=profile["id"],
            visual_profile=profile,
            color="Кремовый",
            price=350,
            description="",
            active=True,
        )
        db.add(v)
        db.commit()
        original_id = v.id
        assert catalog.varieties(db=db, q="bOwL")[0]["id"] == original_id
        assert catalog.varieties(db=db, q="КРИМ")[0]["originalName"] == "Bowl of Cream"
        data = VarietyInput(name="Боул оф Крим", color="Белый", price=400)
        admin_service.change_variety(original_id, data, db)
        v = db.scalar(select(Variety).where(Variety.id == original_id))
        assert v.visual_profile_id == profile["id"]
        assert v.original_name == "Bowl of Cream"
        assert v.visual_profile == profile


def test_backfill_preserves_ids_and_references(monkeypatch):
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import text

    migration_path = (
        Path(__file__).parents[1]
        / "alembic/versions/f4e8c02b16d1_peony_visual_profiles.py"
    )
    spec = importlib.util.spec_from_file_location("peony_revision", migration_path)
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE flower_varieties (id INTEGER PRIMARY KEY, name TEXT UNIQUE, color TEXT, price NUMERIC, photo_url TEXT)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE bushes (id INTEGER PRIMARY KEY, variety_id INTEGER REFERENCES flower_varieties(id))"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE order_item_flowers (id INTEGER PRIMARY KEY, variety_id INTEGER REFERENCES flower_varieties(id))"
            )
        )
        conn.execute(
            text(
                "INSERT INTO flower_varieties VALUES (41, 'Bowl of Cream', 'Белый', 350, 'https://example.test/a.jpg'), (42, 'Армани', 'Бордовый', 400, NULL)"
            )
        )
        conn.execute(text("INSERT INTO bushes VALUES (7,41)"))
        conn.execute(text("INSERT INTO order_item_flowers VALUES (9,41)"))
        monkeypatch.setattr(
            revision, "op", Operations(MigrationContext.configure(conn))
        )
        revision.upgrade()
        rows = conn.execute(
            text(
                "SELECT id,name,name_ru,original_name,visual_profile_id,photo_url,price FROM flower_varieties ORDER BY id"
            )
        ).all()
        assert rows[0] == (
            41,
            "Боул оф Крим",
            "Боул оф Крим",
            "Bowl of Cream",
            "pv-001",
            "https://example.test/a.jpg",
            350,
        )
        assert rows[1][0:3] == (42, "Армани", "Армани")
        assert conn.execute(text("SELECT variety_id FROM bushes")).scalar() == 41
        assert (
            conn.execute(text("SELECT variety_id FROM order_item_flowers")).scalar()
            == 41
        )


def test_visual_profile_validation_rejects_unsafe_colors_and_mismatched_ids():
    import pytest
    from pydantic import ValidationError

    profile = json.loads(DATA.read_text())[0]
    with pytest.raises(ValidationError):
        VarietyInput.model_validate(
            {
                "name": "Пион",
                "color": "Белый",
                "price": 10,
                "visualProfileId": "other",
                "visualProfile": profile,
            }
        )
    profile["primaryColor"] = "red; url(javascript:alert(1))"
    with pytest.raises(ValidationError):
        VarietyInput.model_validate(
            {
                "name": "Пион",
                "color": "Белый",
                "price": 10,
                "visualProfileId": profile["id"],
                "visualProfile": profile,
            }
        )


def test_every_shipped_profile_passes_edit_validation():
    from backend.app.schemas import VisualProfile

    for profile in json.loads(DATA.read_text()):
        validated = VisualProfile.model_validate(profile)
        assert validated.id == profile["id"]


def test_telegram_accepts_russian_stages_and_legacy_tokens():
    from backend.app.extensions.telegram_service import parse_order

    assert parse_order("/buy 1 3 БУТОН 2027-06-01").items[0].flowers[0].stage == "BUD"
    assert (
        parse_order("/buy 1 3 раскрытый 2027-06-01").items[0].flowers[0].stage == "OPEN"
    )
    assert parse_order("/buy 1 3 BUD 2027-06-01").items[0].flowers[0].stage == "BUD"


def test_profiles_have_individual_open_and_bud_assets_and_legacy_optional():
    from backend.app.schemas import VisualProfile

    for item in json.loads(DATA.read_text()):
        expected = item["id"]
        assert item["visualAsset"] == f"/assets/peonies/{expected}-open.webp"
        assert item["visualAssetBud"] == f"/assets/peonies/{expected}-bud.webp"
        VisualProfile.model_validate(item)
    legacy = dict(item)
    legacy.pop("visualAssetBud")
    assert VisualProfile.model_validate(legacy).visualAssetBud is None


def test_frozen_migration_profiles_match_release_config():
    import importlib.util

    migration_path = (
        Path(__file__).parents[1]
        / "alembic/versions/f4e8c02b16d1_peony_visual_profiles.py"
    )
    spec = importlib.util.spec_from_file_location(
        "peony_revision_config", migration_path
    )
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    frozen = [{k: v for k, v in p.items() if k != "aliases"} for p in revision.PROFILES]
    assert frozen == json.loads(DATA.read_text())


def test_partial_profile_clear_is_rejected_without_changing_existing_pair():
    import pytest
    from fastapi import HTTPException

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    profile = json.loads(DATA.read_text())[0]
    with Session(engine) as db:
        variety = Variety(
            name="Пион",
            color="Белый",
            price=350,
            visual_profile_id=profile["id"],
            visual_profile=profile,
        )
        db.add(variety)
        db.commit()
        for field in ("visualProfile", "visualProfileId"):
            request = VarietyInput.model_validate(
                {"name": "Пион", "color": "Белый", "price": 350, field: None}
            )
            with pytest.raises(HTTPException) as exc:
                admin_service.change_variety(variety.id, request, db)
            assert exc.value.status_code == 422
            assert variety.visual_profile_id == profile["id"]
            assert variety.visual_profile == profile
        cleared = VarietyInput.model_validate(
            {
                "name": "Пион",
                "color": "Белый",
                "price": 350,
                "visualProfile": None,
                "visualProfileId": None,
            }
        )
        admin_service.change_variety(variety.id, cleared, db)
        assert variety.visual_profile_id is None and variety.visual_profile is None


def test_profile_render_mode_defaults_to_asset_and_accepts_parametric():
    from backend.app.schemas import VisualProfile

    item = json.loads(DATA.read_text())[0]
    assert VisualProfile.model_validate(item).renderMode == "ASSET"
    item["renderMode"] = "PARAMETRIC"
    assert VisualProfile.model_validate(item).renderMode == "PARAMETRIC"
