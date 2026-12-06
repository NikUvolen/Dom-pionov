"""Update 25 cultivar catalog descriptions and clear unconfirmed names.

Revision ID: d2a100000006
Revises: d2a100000005
"""

from hashlib import sha256

import sqlalchemy as sa
from alembic import op

revision = "d2a100000006"
down_revision = "d2a100000005"
branch_labels = None
depends_on = None

CULTIVAR_DESCRIPTIONS = {
    "pv-001": (
        "Крупный махровый пион оттенка взбитых сливок. Широкие кремовые лепестки "
        "образуют глубокую пышную чашу диаметром до 24 см. Практически не имеет аромата."
    ),
    "pv-002": (
        "Округлый цветок мягкого кремового оттенка с плотно уложенными лепестками. "
        "Обладает насыщенным сладковатым ароматом."
    ),
    "pv-003": (
        "Белоснежный махровый пион с тонкими малиновыми отметинами в сердцевине. "
        "Пышные цветы могут достигать 20 см в диаметре и обладают выраженным цветочным ароматом."
    ),
    "pv-004": (
        "Белый пион с мягким молочным оттенком. Светлая гамма цветка хорошо сочетается "
        "с розовыми и бордовыми пионами."
    ),
    "pv-005": (
        "Белые наружные лепестки обрамляют нежную кремово-жёлтую сердцевину. "
        "Округлый махровый цветок диаметром до 20 см обладает приятным душистым ароматом."
    ),
    "pv-006": (
        "Нежно-розовый при раскрытии, этот пион постепенно приобретает молочно-белый оттенок. "
        "Многочисленные лепестки образуют объёмный цветок диаметром около 20 см."
    ),
    "pv-007": (
        "Светлый пион с лепестками оттенка слоновой кости. Мягкая кремовая гамма придаёт "
        "букету лёгкость и нежность."
    ),
    "pv-008": (
        "Крупный махровый пион с белыми лепестками и едва заметным розовым румянцем. "
        "Пышная форма и тонкие пастельные переливы особенно красивы в светлых букетах."
    ),
    "pv-009": (
        "Белый пион с мягким лимонным свечением в глубине цветка. Тёплый оттенок "
        "сердцевины красиво подчёркивает светлые наружные лепестки."
    ),
    "pv-010": (
        "Кремово-белые лепестки окружают воздушную лимонно-жёлтую сердцевину, которая светлеет "
        "по мере раскрытия. Цветок анемоновидной формы с умеренным ароматом."
    ),
    "pv-011": (
        "Ярко-розовый пион с округлыми наружными лепестками и воздушной сердцевиной. "
        "Небольшие цветы диаметром 10–13 см обладают лёгким ароматом."
    ),
    "pv-012": (
        "Насыщенный розовый пион с малиновыми переливами. Многочисленные лепестки складываются "
        "в крупный цветок розовидной формы диаметром до 20 см."
    ),
    "pv-013": (
        "Нежно-розовый пион с пастельными переливами и пышной округлой сердцевиной. "
        "При раскрытии образует объёмный цветок с лёгким приятным ароматом."
    ),
    "pv-014": (
        "Розовый пион с более насыщенным оттенком в глубине лепестков. Золотистые тычинки, "
        "проглядывающие между лепестками, придают цветку особое очарование."
    ),
    "pv-015": (
        "Пышный махровый пион насыщенного розового оттенка. Мягкие изгибы лепестков "
        "напоминают распустившуюся садовую розу, а сладковатый цветочный аромат дополняет его красоту."
    ),
    "pv-016": (
        "Розовый пион с мягкими пастельными переливами и многочисленными лепестками. "
        "Прекрасно сочетается с белыми и кремовыми цветами."
    ),
    "pv-017": (
        "Махровый пион нежного кремово-розового оттенка, постепенно светлеющий почти до белого. "
        "Цветы диаметром около 14 см отличаются тёплым желтоватым свечением сердцевины."
    ),
    "pv-018": (
        "Пышный жемчужно-розовый пион с нежными светлыми лепестками и малиновыми акцентами "
        "в центре. Крупный махровый цветок диаметром около 19 см обладает приятным ароматом."
    ),
    "pv-019": (
        "Душистый пион насыщенного розового оттенка с сиреневыми переливами. "
        "Многочисленные лепестки образуют пышную сердцевину, придавая цветку романтичный облик."
    ),
    "pv-020": (
        "Яркий карминно-красный пион с малиновым отливом. Плотные махровые лепестки "
        "раскрываются в цветок, напоминающий крупную садовую розу. Без выраженного аромата."
    ),
    "pv-021": (
        "Крупный пион диаметром до 25 см, удивляющий постепенным изменением окраски. "
        "Насыщенный красный оттенок при раскрытии сменяется коралловым, персиковым и затем нежно-кремовым."
    ),
    "pv-022": (
        "Глубокий рубиново-красный пион с бархатистыми лепестками. Плотная махровая "
        "сердцевина образует почти правильный шар. Не обладает выраженным ароматом."
    ),
    "pv-023": (
        "Пышный махровый пион насыщенного тёмно-красного оттенка. Мягкие изгибы лепестков "
        "и глубокий цвет делают его выразительным акцентом в букете."
    ),
    "pv-024": (
        "Необычный двухцветный пион с насыщенными малиновыми лепестками и воздушной "
        "кремово-белой сердцевиной. Контраст оттенков подчёркивает изящную форму цветка, "
        "обладающего сладковатым ароматом."
    ),
    "pv-025": (
        "Солнечный лимонно-жёлтый пион с волнистыми лепестками и небольшими красноватыми "
        "мазками у основания. Крупные цветы диаметром 15–20 см придают букету лёгкость и тепло."
    ),
}

ALIASES = {
    "pv-001": ("Bowl of Cream", "Боул оф Крим"),
    "pv-002": ("Class Act", "Класс Акт"),
    "pv-003": ("Фестива Максима", "Festiva Maxima"),
    "pv-004": ("White", "Уайт"),
    "pv-005": ("Дюшес де Немур", "Duchesse de Nemours"),
    "pv-006": ("Ширли Темпл", "Shirley Temple"),
    "pv-007": ("Аргентина", "Argentina"),
    "pv-008": ("Мерилла Бьюти", "Марилла Бьюти", "Marilla Beauty"),
    "pv-009": ("Зура Хайрес", "Зура Хайес", "Zura Hayes"),
    "pv-010": ("Примавера", "Primevère"),
    "pv-011": ("Bouquet Perfect", "Букет Перфект"),
    "pv-012": ("Glory Hallelujah", "Глори Аллилуйя"),
    "pv-013": ("Angel Cheeks", "Энджел Чикс"),
    "pv-014": ("Сюзетт", "Suzette"),
    "pv-015": ("Александр Флемминг", "Александр Флеминг", "Alexander Fleming"),
    "pv-016": ("Дабл Пинк", "Double Pink"),
    "pv-017": ("Москвич",),
    "pv-018": ("Памяти Гагарина",),
    "pv-019": ("Эдулис Суперба", "Edulis Superba"),
    "pv-020": ("Канзас", "Kansas"),
    "pv-021": ("Комэнд Перфоменс", "Команд Перформанс", "Command Performance"),
    "pv-022": ("Рэд Грейс", "Ред Грейс", "Red Grace"),
    "pv-023": ("Ред Мэджик", "Red Magic"),
    "pv-024": ("White Cap", "Уайт Кэп"),
    "pv-025": ("Бартзелла", "Bartzella"),
}

UNCONFIRMED_ORIGINAL_NAMES = {
    "pv-004": "White",
    "pv-007": "Argentina",
    "pv-009": "Zura Hayes",
    "pv-016": "Double Pink",
}


# SHA-256 of exact import descriptions from the 2026-12-02 catalog and the
# variants with their reviewed photo captions. A seller can edit any part of
# the old text; partial matches must never authorize replacing the whole field.
INITIAL_DESCRIPTIONS = {
    "1abbcffee3c8a21fdb2e0b633b54b6d4ac6f14e7347dcccfd51ec74f51bf9376",
    "25a64c92c90aa8322d6f47b07a522a355d7d20a6847698f067358757e06343ca",
    "35fbbfe161b604a54da5e8e9b3534705d85a9200359503d28db1b24024abec38",
    "424d8b28021635346664755df11f96c9b8cabb47473290d2dd7756a51684fcdf",
    "48f3f138fcbb38b9551f2a617955708f7e0f8099b7e21669de0db075b437d065",
    "53992e1fee4d0963657150b468bb2ce7a6763cbc9a04a8bbdc98b0a3341e4d1f",
    "646ffccfaa6f26f3218e97b930d490ddc8219f3e577ba84839f2b0b37df8ce0d",
    "65663c4d4b1b5abd36f3bc8cf0610784707187aa40b66186a5377f3fd125b575",
    "6afcd0ddf665068b782cc4ff3bd65c638b435b2e5f84891336d1f5e9041aeb62",
    "6d19b24ccc1379d5ecd84a2ebce7b8a37ab708722f12f9075d8b1a33185a85b7",
    "715db87bcd2c81371b79c6806f12cfca466a8af868b423280c684ee4ae2ec39d",
    "744b242e90b3c2029724ddaf8e436a29d7f4959967c327b5e5b75bec927b32ac",
    "764a2ced61e6329b262a1c739bc6c12788ca507bf9b1323548ebfc973b24b3c6",
    "7788b59f1efeb355b707d2d9b84c6e883b3d2227dfbb73b198054e7bdeb20e04",
    "7b4296d8867423db2025a3c262f13edda643e78fdee86da353cd3763b436304c",
    "7cb6179169feb6619a971485ac5be4589573e3da143d86bfa5330fcad47c9156",
    "8627d970965ad2bead91e722171f655aa42e222315445129179f9e526ae4fcbe",
    "8cc2af2793d3be15bfeca4d8f9758d4224ce6eaeeb5c467d1d7104d3566bf516",
    "9eecbdbca39e706d0416cbf73e87de4024c241c3c9b8a45c467435753bbbe386",
    "a7baa9e6352ee530afcb174bc6c711c1bc4cddfe98eb2832f460c2e854cf8c3e",
    "aafb08eab42a6e446a991a9ee09a3586d680e927751f4fc6d14e83e2ee80f476",
    "b46eded156d3f82c4d7b6a5f87ec8abf8526a714cc8d5b9cbc2222220963bc4f",
    "b5d7654f2b0e3ee2c6035eb044cfefe89d58d8dfad14caa6063ec05c43009288",
    "c511603091ce4ea17250cd460f83bdba4673937253e4b5aef533d1388d8bad1b",
    "c5d2b1c6a379318588df091a4e9c48eea9df7b1a2f9913315a9b1f1045e3769b",
    "d01d65ed31ceb668cdc7f74b28a6e530919de2621648169fce67a4e877119673",
    "d028a37671fd796c424955b4494b2c918600d1b663b8576cd1f9b31d2b4fb3cf",
    "d19d8659d31f46bb5da99173db07c90d1ac86bf92c32887d22f7fbfaec583ca8",
    "d2a751358d61bfb918c9fc37e4fc472f37b9d93763153a68bb7922b4b82b7bf3",
    "d672e6805198173831a98b1319ed3fa65a9e98babe054913ba73fd2bd66211cf",
    "d9ff76814e672698e08452e924955348fb47bcbe6667d427f7190dd40b450857",
    "da50643664a71312c9d5257292f784fd2bda2c9eae0f1e2ed4c1720b11409110",
    "da5adcb8f018db44d7d4d28731f84bee19eab423001502e0a0279aa218b55b98",
    "e26fdede7f2bcab10b19a2f85e8761a28b61eb0d1389ff467b8c8d3cb4917b0b",
    "e336e23d8a1fc0bb0a442d8237ee28b97ce56b5ae7c5c198eed534672838bbec",
    "f4f4fb8f6fa7c0064a31e1105b2653c5ebf765ef3fff2e3cabf30fc6dbe24438",
}


def _is_initial_description(description: str | None) -> bool:
    text = (description or "").strip()
    return not text or sha256(text.encode()).hexdigest() in INITIAL_DESCRIPTIONS


def _resolve_profile_id(row, alias_map: dict[str, str]) -> str | None:
    if row.visual_profile_id in CULTIVAR_DESCRIPTIONS:
        return row.visual_profile_id
    for candidate in (row.name_ru, row.name, row.original_name):
        if candidate:
            found = alias_map.get(candidate.strip().casefold())
            if found:
                return found
    return None


def upgrade() -> None:
    bind = op.get_bind()
    table = sa.table(
        "flower_varieties",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("name_ru", sa.String),
        sa.column("original_name", sa.String),
        sa.column("visual_profile_id", sa.String),
        sa.column("description", sa.Text),
    )
    alias_map = {
        alias.casefold(): profile_id
        for profile_id, aliases in ALIASES.items()
        for alias in aliases
    }
    rows = bind.execute(
        sa.select(
            table.c.id,
            table.c.name,
            table.c.name_ru,
            table.c.original_name,
            table.c.visual_profile_id,
            table.c.description,
        )
    ).all()
    for row in rows:
        profile_id = _resolve_profile_id(row, alias_map)
        updates: dict[str, str | None] = {}
        if profile_id is not None:
            if _is_initial_description(row.description):
                updates["description"] = CULTIVAR_DESCRIPTIONS[profile_id]
            placeholder = UNCONFIRMED_ORIGINAL_NAMES.get(profile_id)
            if placeholder and (row.original_name or "").strip() == placeholder:
                updates["original_name"] = None
        elif row.description and _is_initial_description(row.description):
            # Remove initial technical template and external attribution links from descriptions.
            updates["description"] = ""
        if updates:
            bind.execute(sa.update(table).where(table.c.id == row.id).values(**updates))


def downgrade() -> None:
    # Seller edits and catalog descriptions remain intact on rollback.
    pass
