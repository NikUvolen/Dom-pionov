"""Fill missing cultivar information for Armani without replacing seller edits."""

import sqlalchemy as sa
from alembic import op

revision = "d2a100000009"
down_revision = "d2a100000008"
branch_labels = None
depends_on = None

PROFILE = {
    "id": "pv-026",
    "nameRu": "Армани",
    "originalName": "Armani",
    "latinName": "Paeonia 'Armani'",
    "primaryColor": "#761B36",
    "secondaryColors": ["#9E3550"],
    "flowerForm": "DOUBLE",
    "petalShape": "ROUNDED",
    "petalDensity": 150,
    "centerType": "CLOSED",
    "centerColor": "#761B36",
    "diameterCm": 17,
    "bloomStage": "OPEN",
    "colorPattern": "NONE",
    "category": "RED",
    "preliminary": True,
    "visualAsset": "/assets/peonies/pv-026-open.webp",
    "visualAssetBud": "/assets/peonies/pv-026-bud.webp",
    "renderMode": "ASSET",
    "visualVariants": [
        {"id": "v0", "seed": 2601},
        {"id": "v1", "seed": 2602},
        {"id": "v2", "seed": 2603},
    ],
    "shape": {
        "outerPetals": 12,
        "layers": 10,
        "ruffle": 0.45,
        "cup": 0.7,
        "petalWidth": 1.0,
        "centerRadius": 0.32,
    },
}
# Cultivar reference: https://www.rhs.org.uk/plants/342470/paeonia-armani/details
DESCRIPTION = (
    "Пышный махровый пион глубокого бордового оттенка с бархатистыми лепестками. "
    "Насыщенный цвет делает его выразительным акцентом в букете."
)
INITIAL_DESCRIPTION = "Цветовая группа: бордовый. Цена указана за один срезанный стебель."


def upgrade() -> None:
    bind = op.get_bind()
    table = sa.table(
        "flower_varieties",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("name_ru", sa.String),
        sa.column("original_name", sa.String),
        sa.column("description", sa.Text),
        sa.column("visual_profile_id", sa.String),
        sa.column("visual_profile", sa.JSON),
    )
    for row in bind.execute(sa.select(table)).all():
        names = {(name or "").strip().casefold() for name in (row.name, row.name_ru)}
        if not names.intersection({"армани", "armani"}):
            continue
        updates: dict[str, object] = {}
        if (
            not (row.description or "").strip()
            or row.description.strip() == INITIAL_DESCRIPTION
        ):
            updates["description"] = DESCRIPTION
        if not (row.original_name or "").strip():
            updates["original_name"] = "Armani"
        if not row.visual_profile_id and not row.visual_profile:
            updates["visual_profile_id"] = PROFILE["id"]
            updates["visual_profile"] = PROFILE
        if updates:
            bind.execute(sa.update(table).where(table.c.id == row.id).values(**updates))


def downgrade() -> None:
    # Catalog text and profiles can be edited by sellers after migration.
    pass
