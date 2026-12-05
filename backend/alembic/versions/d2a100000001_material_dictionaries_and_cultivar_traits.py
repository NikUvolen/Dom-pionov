"""Add material dictionaries and nullable cultivar measurements.

Revision ID: d2a100000001
Revises: b7c4e91a2d30
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "d2a100000001"
down_revision = "b7c4e91a2d30"
branch_labels = None
depends_on = None

COLORS = (
    ("Белый", "#FFFFFF", ("white", "белая", "белое")),
    ("Розовый", "#D98DAE", ("pink", "розовая", "розовое")),
    ("Сиреневый", "#A68DC5", ("lilac", "сиреневая", "сиреневое")),
    ("Бордовый", "#8F344F", ("burgundy", "бордовая", "бордовое")),
    ("Зелёный", "#64866C", ("green", "зеленый", "зелёная", "зеленая")),
)

MATERIAL_KINDS = (
    ("RIBBON", "Лента"),
    ("FILM", "Плёнка"),
    ("PAPER", "Бумага"),
    ("OTHER", "Прочие материалы"),
)

UNITS = (
    ("M", "Метр", "м", ("m", "м", "метр", "метры", "метров")),
    ("PCS", "Штука", "шт.", ("pcs", "pc", "шт", "шт.", "штука", "штуки", "штук")),
    ("G", "Грамм", "г", ("g", "г", "гр", "гр.", "грамм", "граммы", "граммов")),
)

TRAIT_TEXT_COLUMNS = (
    ("shade", sa.String(100)),
    ("flower_form", sa.String(100)),
    ("fragrance_intensity", sa.String(30)),
    ("fragrance_description", sa.Text()),
)
TRAIT_RANGES = ("bud_diameter", "bloom_diameter", "stem_length")
MATERIAL_LINKS = (
    ("kind_id", "material_kinds"),
    ("color_id", "colors"),
    ("unit_id", "measurement_units"),
)


def _create_dictionary(table_name, *extra_columns):
    table = op.create_table(
        table_name,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *extra_columns,
        sa.CheckConstraint("name ~ '[^[:space:]]'", name=f"ck_{table_name}_name"),
    )
    op.create_index(
        f"uq_{table_name}_normalized_name",
        table_name,
        [
            sa.text(
                "lower(regexp_replace(name COLLATE pg_c_utf8, '[[:space:]]+', '', 'g'))"
            )
        ],
        unique=True,
    )
    return table


def _add_reference(table, column, dictionary):
    op.add_column(table, sa.Column(column, sa.Integer(), nullable=True))
    op.create_foreign_key(f"{table}_{column}_fkey", table, dictionary, [column], ["id"])
    op.create_index(f"ix_{table}_{column}", table, [column])


def _normalized(value: str | None) -> str:
    return " ".join((value or "").lower().split())


def _backfill(colors, kinds, units) -> None:
    bind = op.get_bind()
    color_ids = {}
    # A name identifies the reference swatch, and the original source text
    # stays untouched for older API consumers and an eventual operator audit.
    for name, hex_code, aliases in COLORS:
        key = bind.scalar(
            colors.insert().values(name=name, hex_code=hex_code).returning(colors.c.id)
        )
        for alias in (name, hex_code, *aliases):
            color_ids[_normalized(alias)] = key

    kind_ids = {}
    for code, name in MATERIAL_KINDS:
        key = bind.scalar(
            kinds.insert().values(code=code, name=name).returning(kinds.c.id)
        )
        kind_ids[_normalized(code)] = key

    unit_ids = {}
    for code, name, symbol, aliases in UNITS:
        key = bind.scalar(
            units.insert()
            .values(code=code, name=name, symbol=symbol)
            .returning(units.c.id)
        )
        for alias in aliases:
            unit_ids[alias] = key

    materials = sa.table(
        "materials",
        sa.column("id", sa.Integer),
        sa.column("kind", sa.String),
        sa.column("color", sa.String),
        sa.column("unit", sa.String),
        sa.column("kind_id", sa.Integer),
        sa.column("color_id", sa.Integer),
        sa.column("unit_id", sa.Integer),
    )
    for row in bind.execute(
        sa.select(materials.c.id, materials.c.kind, materials.c.color, materials.c.unit)
    ):
        color = _normalized(row.color)
        if color not in color_ids and re.fullmatch(r"#[a-f0-9]{6}", color):
            color_ids[color] = bind.scalar(
                colors.insert()
                .values(name=f"Оттенок {color.upper()}", hex_code=color.upper())
                .returning(colors.c.id)
            )
        bind.execute(
            materials.update()
            .where(materials.c.id == row.id)
            .values(
                kind_id=kind_ids.get(_normalized(row.kind)),
                color_id=color_ids.get(color),
                unit_id=unit_ids.get(_normalized(row.unit)),
            )
        )

    norms = sa.table(
        "material_norms", sa.column("kind", sa.String), sa.column("kind_id", sa.Integer)
    )
    for code, kind_id in kind_ids.items():
        bind.execute(
            norms.update()
            .where(sa.func.lower(sa.func.btrim(norms.c.kind)) == code)
            .values(kind_id=kind_id)
        )


def upgrade() -> None:
    _create_dictionary("color_groups")
    colors = _create_dictionary(
        "colors",
        sa.Column("group_id", sa.Integer(), sa.ForeignKey("color_groups.id")),
        sa.Column("hex_code", sa.String(7), nullable=False),
        sa.CheckConstraint("hex_code ~ '^#[0-9A-F]{6}$'", name="ck_colors_hex_code"),
    )
    op.create_index("ix_colors_group_id", "colors", ["group_id"])
    kinds = _create_dictionary(
        "material_kinds", sa.Column("code", sa.String(30), nullable=False, unique=True)
    )
    units = _create_dictionary(
        "measurement_units",
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("symbol", sa.String(20), nullable=False),
    )
    for column, table in MATERIAL_LINKS:
        _add_reference("materials", column, table)
    _add_reference("material_norms", "kind_id", "material_kinds")
    _backfill(colors, kinds, units)

    for column, type_ in TRAIT_TEXT_COLUMNS:
        op.add_column("flower_varieties", sa.Column(column, type_, nullable=True))
    for trait in TRAIT_RANGES:
        min_column, max_column = f"{trait}_min_cm", f"{trait}_max_cm"
        op.add_column(
            "flower_varieties", sa.Column(min_column, sa.Numeric(6, 2), nullable=True)
        )
        op.add_column(
            "flower_varieties", sa.Column(max_column, sa.Numeric(6, 2), nullable=True)
        )
        op.create_check_constraint(
            f"ck_varieties_{trait}_range",
            "flower_varieties",
            f"{min_column} BETWEEN 0.01 AND 9999.99"
            f" AND {max_column} BETWEEN 0.01 AND 9999.99"
            f" AND {max_column} >= {min_column}",
        )


def downgrade() -> None:
    # Legacy data, including free-text material labels and cultivar descriptions,
    # remains in the original columns. New dictionary/trait data needs a backup.
    for trait in reversed(TRAIT_RANGES):
        op.drop_constraint(
            f"ck_varieties_{trait}_range", "flower_varieties", type_="check"
        )
        op.drop_column("flower_varieties", f"{trait}_max_cm")
        op.drop_column("flower_varieties", f"{trait}_min_cm")
    for column, _ in reversed(TRAIT_TEXT_COLUMNS):
        op.drop_column("flower_varieties", column)

    for table, columns in (
        ("material_norms", ("kind_id",)),
        ("materials", tuple(column for column, _ in reversed(MATERIAL_LINKS))),
    ):
        for column in columns:
            op.drop_index(f"ix_{table}_{column}", table_name=table)
            op.drop_constraint(f"{table}_{column}_fkey", table, type_="foreignkey")
            op.drop_column(table, column)
    for table in ("measurement_units", "material_kinds", "colors", "color_groups"):
        op.drop_table(table)
