import json
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from itertools import pairwise
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import optional_csrf, optional_current_user, require_seller
from .db import get_db
from .models import (
    CutBatch,
    HarvestForecast,
    Material,
    MaterialNorm,
    Recommendation,
    Setting,
    User,
    Variety,
)
from .order_service import calculate, resolve_material_quantity
from .schemas import CheckoutInput

router = APIRouter(tags=["recommendations"])

COLOR_GROUP_KEYWORDS: dict[str, tuple[str, ...]] = {
    "LIGHT": (
        "бел",
        "крем",
        "светл",
        "айвор",
        "молоч",
        "слонов",
        "шампан",
        "white",
        "cream",
        "light",
    ),
    "PINK": ("роз", "пудр", "сирен", "нежн", "pink", "blush"),
    "RED": ("красн", "борд", "ал", "вишн", "малин", "рубин", "red", "burgundy"),
    "OTHER": (
        "жёлт",
        "желт",
        "корал",
        "персик",
        "оранж",
        "другой",
        "yellow",
        "coral",
        "peach",
    ),
}

ANY_COLOR_MARKERS = {
    "",
    "любая",
    "любой",
    "любой цвет",
    "любая гамма",
    "микс",
    "все",
    "не важно",
    "any",
    "mix",
}


def resolve_color_group(color_text: str, profile: dict | None = None) -> str | None:
    """Resolve normalized color bucket (LIGHT/PINK/RED/OTHER) from text or visual profile."""
    if isinstance(profile, dict):
        cat = str(profile.get("category") or "").upper()
        if cat in COLOR_GROUP_KEYWORDS:
            return cat
    low = (color_text or "").casefold()
    for group, keywords in COLOR_GROUP_KEYWORDS.items():
        if any(k in low for k in keywords):
            return group
    return None


def is_any_color(color: str) -> bool:
    return (color or "").strip().casefold() in ANY_COLOR_MARKERS


def color_match_rank(row: dict, requested_color: str) -> int | None:
    """Return 0 for direct/lexical match, 1 for palette-group match, None if incompatible."""
    if is_any_color(requested_color):
        return 0
    req = requested_color.strip().casefold()
    row_color = str(row.get("color") or "").casefold()
    row_name = str(row.get("name") or "").casefold()
    if req in row_color or req in row_name:
        return 0
    tokens = [t for t in req.replace(",", " ").split() if len(t) >= 4]
    for token in tokens:
        stem = token[:4]
        if stem in row_color or stem in row_name:
            return 0
    req_group = resolve_color_group(req)
    row_group = row.get("color_group") or resolve_color_group(row_color)
    if req_group and row_group == req_group:
        return 1
    return None


def _mood_preferences(mood: str, occasion: str) -> tuple[str, ...]:
    tone = f"{mood} {occasion}".casefold()
    if any(x in tone for x in ("неж", "спокой", "свадьб", "романт")):
        return ("бел", "крем", "светл", "роз", "пудр", "white", "pink", "light")
    if any(x in tone for x in ("ярк", "страст", "юбилей", "празд")):
        return (
            "крас",
            "борд",
            "жёлт",
            "желт",
            "корал",
            "ярко",
            "red",
            "coral",
            "yellow",
        )
    return ()


def rank_candidates(
    rows: list[dict], *, color: str, quantity: int, budget: Decimal
) -> list[dict]:
    fits = [
        row
        for row in rows
        if row["available"] >= quantity and row["price"] * quantity <= budget
    ]
    return sorted(
        fits,
        key=lambda row: (
            row["color"].casefold() != color.casefold(),
            row["price"],
            row["id"],
        ),
    )


def build_suggestions(
    rows: list[dict],
    *,
    color: str,
    mood: str,
    occasion: str,
    quantity: int,
    budget: Decimal,
    price_for,
    segments: list[tuple[int, int]] | None = None,
) -> list[dict]:
    preferred = _mood_preferences(mood, occasion)
    candidates = []
    for row in rows:
        maximum = min(quantity, row["available"])
        if maximum <= 0:
            continue
        if segments is None:
            # Without norm ranges no monotonicity is assumed.
            chosen = next(
                (n for n in range(maximum, 0, -1) if price_for(row, n) <= budget), 0
            )
        else:
            chosen = 0
            for lower, upper in segments:
                lo, hi = max(1, lower), min(maximum, upper)
                while lo <= hi:
                    mid = (lo + hi) // 2
                    if price_for(row, mid) <= budget:
                        chosen = max(chosen, mid)
                        lo = mid + 1
                    else:
                        hi = mid - 1
        if chosen <= 0:
            continue
        price = price_for(row, chosen)
        color_value = row["color"].casefold()
        match_rank = color_match_rank(row, color)
        color_penalty = 2 if match_rank is None else match_rank
        mood_penalty = (
            not any(c in color_value for c in preferred) if preferred else False
        )
        candidates.append(
            (
                chosen != quantity,
                (color_penalty, mood_penalty),
                price,
                row["id"],
                {
                    "variety_id": row["id"],
                    "quantity": chosen,
                    "quantity_difference": chosen - quantity,
                    "price": str(price),
                    "color": row["color"],
                },
            )
        )
    result = [v[-1] for v in sorted(candidates, key=lambda item: item[:-1])]
    if result:
        base = Decimal(result[0]["price"])
        for item in result:
            item["price_difference"] = str(Decimal(item["price"]) - base)
    return result


def _distribute_mix(picks: list[dict], target_total: int) -> list[tuple[dict, int]]:
    """Split `target_total` stems across `picks` proportionally within available stock."""
    if target_total < len(picks):
        return []
    weights = [3, 2, 2][: len(picks)]
    total_w = sum(weights)
    counts = [1] * len(picks)
    remaining = target_total - len(picks)

    # First pass proportional to weights, capped by each variety's stock.
    for idx, row in enumerate(picks):
        cap_extra = max(0, row["available"] - counts[idx])
        share = min(cap_extra, (remaining * weights[idx]) // total_w)
        counts[idx] += share

    leftover = target_total - sum(counts)
    while leftover > 0:
        progressed = False
        for idx, row in enumerate(picks):
            if leftover == 0:
                break
            if counts[idx] < row["available"]:
                counts[idx] += 1
                leftover -= 1
                progressed = True
        if not progressed:
            break

    if sum(counts) != target_total:
        return []
    return [(picks[idx], counts[idx]) for idx in range(len(picks)) if counts[idx] > 0]


def build_mix_suggestions(
    rows: list[dict],
    *,
    stage: str,
    quantity: int,
    budget: Decimal,
    price_for_flowers,
) -> list[dict]:
    """Build multi-variety bouquet mixes from available matching varieties within budget."""
    if len(rows) < 2 or quantity < 2:
        return []

    mix_groups: list[list[dict]] = [rows[:2]]
    if len(rows) >= 3 and quantity >= 3:
        mix_groups.append(rows[:3])
    # Add a contrasting/diverse pair if 3+ varieties exist.
    if len(rows) >= 3:
        diverse = [rows[0], rows[2]]
        if diverse != mix_groups[0]:
            mix_groups.append(diverse)

    results: list[dict] = []
    seen_keys: set[tuple[tuple[int, int], ...]] = set()

    for picks in mix_groups:
        max_total = min(quantity, sum(r["available"] for r in picks))
        if max_total < len(picks):
            continue

        lo, hi = len(picks), max_total
        best_alloc: list[tuple[dict, int]] | None = None
        best_price = Decimal("Infinity")

        while lo <= hi:
            mid = (lo + hi) // 2
            alloc = _distribute_mix(picks, mid)
            if not alloc:
                hi = mid - 1
                continue
            flowers_payload = [
                {"variety_id": r["id"], "stage": stage, "quantity": q} for r, q in alloc
            ]
            price = price_for_flowers(flowers_payload)
            if price <= budget:
                best_alloc = alloc
                best_price = price
                lo = mid + 1
            else:
                hi = mid - 1

        if not best_alloc:
            continue

        key = tuple(sorted((r["id"], q) for r, q in best_alloc))
        if key in seen_keys:
            continue
        seen_keys.add(key)

        total_qty = sum(q for _, q in best_alloc)
        lead = max(best_alloc, key=lambda pair: pair[1])[0]
        colors_unique = list(dict.fromkeys(r["color"] for r, _ in best_alloc))
        names = [r["name"] for r, _ in best_alloc]
        title = (
            f"Микс: {names[0]} и {names[1]}"
            if len(names) == 2
            else f"Авторский микс из {len(names)} сортов"
        )
        results.append(
            {
                "title": title,
                "composition_type": "MIX",
                "variety_id": lead["id"],
                "quantity": total_qty,
                "quantity_difference": total_qty - quantity,
                "price": str(best_price),
                "color": ", ".join(colors_unique),
                "flowers": [
                    {
                        "variety_id": r["id"],
                        "name": r["name"],
                        "stage": stage,
                        "quantity": q,
                        "color": r["color"],
                    }
                    for r, q in best_alloc
                ],
            }
        )

    return results


class RecommendationInput(BaseModel):
    occasion: str
    mood: str
    color: str
    size: int = Field(gt=0, le=10000)
    budget: Decimal = Field(gt=0)
    packaging_id: int | None = None
    desired_date: date
    stage: str = "BUD"


def _available_for_stage(
    db: Session,
    varieties: Sequence[Variety],
    *,
    stage: str,
    desired_date: date,
    today: date,
    preorders_enabled: bool,
) -> list[dict]:
    rows = []
    for v in varieties:
        physical = (
            db.scalar(
                select(
                    func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
                ).where(
                    CutBatch.variety_id == v.id,
                    CutBatch.stage == stage,
                    CutBatch.cut_date <= desired_date,
                )
            )
            or 0
        )
        forecast = 0
        if desired_date > today and preorders_enabled:
            forecast = (
                db.scalar(
                    select(
                        func.coalesce(
                            func.sum(
                                HarvestForecast.quantity - HarvestForecast.reserved
                            ),
                            0,
                        )
                    ).where(
                        HarvestForecast.variety_id == v.id,
                        HarvestForecast.stage == stage,
                        HarvestForecast.start_date <= desired_date,
                        HarvestForecast.end_date >= desired_date,
                    )
                )
                or 0
            )
        rows.append(
            {
                "id": v.id,
                "name": v.name_ru or v.name,
                "color": v.color,
                "color_group": resolve_color_group(v.color, v.visual_profile),
                "price": v.price,
                "available": physical + forecast,
            }
        )
    return rows


@router.post("/recommendations", dependencies=[Depends(optional_csrf)])
def recommend(
    data: RecommendationInput,
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_current_user),
):
    if data.stage not in {"BUD", "OPEN"}:
        raise HTTPException(422, "Некорректная стадия раскрытия")
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    if data.desired_date < today:
        raise HTTPException(422, "Дата уже прошла")
    material = db.get(Material, data.packaging_id) if data.packaging_id else None
    if data.packaging_id and (
        not material or not material.active or material.kind not in {"FILM", "PAPER"}
    ):
        raise HTTPException(409, "Оформление недоступно")
    settings = db.get(Setting, 1)
    preorders_enabled = not settings or settings.preorders_enabled
    varieties = db.scalars(select(Variety).where(Variety.active.is_(True))).all()

    rows = _available_for_stage(
        db,
        varieties,
        stage=data.stage,
        desired_date=data.desired_date,
        today=today,
        preorders_enabled=preorders_enabled,
    )
    available_rows = [r for r in rows if r["available"] > 0]

    norms = (
        db.scalars(
            select(MaterialNorm).where(
                MaterialNorm.kind == material.kind,
                MaterialNorm.active.is_(True),
                (MaterialNorm.unit_id == material.unit_id)
                | (
                    MaterialNorm.unit_id.is_(None)
                    if material.legacy_norm_allowed
                    else False
                ),
            )
        ).all()
        if material
        else []
    )
    boundaries = {1, data.size + 1}
    if material and norms:
        for norm in norms:
            boundaries.add(max(1, min(data.size + 1, norm.min_stems)))
            if norm.max_stems is not None:
                boundaries.add(max(1, min(data.size + 1, norm.max_stems + 1)))
        edges = sorted(boundaries)
        segments = [
            (start, end - 1)
            for start, end in pairwise(edges)
            if any(
                n.min_stems <= start and (n.max_stems is None or n.max_stems >= start)
                for n in norms
            )
        ] or [(1, data.size)]
    elif material:
        for step in (1, 10, 20, 30, 40):
            boundaries.add(max(1, min(data.size + 1, step)))
        edges = sorted(boundaries)
        segments = [(start, end - 1) for start, end in pairwise(edges)]
    else:
        segments = [(1, data.size)]

    def price_for_flowers(flowers_payload: list[dict]) -> Decimal:
        total_stems = sum(f["quantity"] for f in flowers_payload)
        if material:
            used = resolve_material_quantity(
                db,
                material.kind,
                total_stems,
                material.unit_id,
                material.legacy_norm_allowed,
            )
            if material.stock - material.reserved < used:
                return Decimal("Infinity")
        checkout = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "QUIZ",
                        "flowers": flowers_payload,
                        "packaging_id": data.packaging_id,
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": data.desired_date,
            }
        )
        return calculate(db, checkout, user)["goods_total"]

    def price_for(row: dict, amount: int) -> Decimal:
        return price_for_flowers(
            [{"variety_id": row["id"], "stage": data.stage, "quantity": amount}]
        )

    def save_and_return(
        items: list[dict],
        *,
        status_reason: str | None = None,
        message: str | None = None,
        available_colors: list[str] | None = None,
        suggested_stage: str | None = None,
        min_budget_required: str | None = None,
    ) -> dict:
        record = Recommendation(
            user_id=user.id if user else None,
            preferences=data.model_dump_json(),
            result=json.dumps(items, ensure_ascii=False),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return {
            "id": record.id,
            "items": items[:1],
            "total": items[0]["price"] if items else None,
            "alternatives": items[1:],
            "status_reason": status_reason,
            "message": message,
            "available_colors": available_colors or [],
            "suggested_stage": suggested_stage,
            "min_budget_required": min_budget_required,
        }

    # 1. Check whether any stems exist on the selected date & stage.
    if not available_rows:
        other_stage = "OPEN" if data.stage == "BUD" else "BUD"
        other_rows = [
            r
            for r in _available_for_stage(
                db,
                varieties,
                stage=other_stage,
                desired_date=data.desired_date,
                today=today,
                preorders_enabled=preorders_enabled,
            )
            if r["available"] > 0
        ]
        if other_rows:
            stage_label = "«Раскрытый»" if data.stage == "BUD" else "«Бутон»"
            other_label = "«Бутон»" if data.stage == "BUD" else "«Раскрытый»"
            return save_and_return(
                [],
                status_reason="NO_STOCK_FOR_STAGE",
                suggested_stage=other_stage,
                available_colors=list(dict.fromkeys(r["color"] for r in other_rows)),
                message=(
                    f"Невозможно подобрать букет: на {data.desired_date.strftime('%d.%m.%Y')} "
                    f"нет цветов в стадии {stage_label}. Попробуйте переключить раскрытие на {other_label}."
                ),
            )
        return save_and_return(
            [],
            status_reason="NO_STOCK_ON_DATE",
            message=(
                f"Невозможно подобрать букет: на {data.desired_date.strftime('%d.%m.%Y')} "
                "сейчас нет свободных стеблей в наличии или прогнозе урожая."
            ),
        )

    # 2. Strict color-availability gate: do not silently substitute requested colors when none exist.
    available_colors = list(dict.fromkeys(r["color"] for r in available_rows))
    eligible = [
        r for r in available_rows if color_match_rank(r, data.color) is not None
    ]
    if not eligible:
        return save_and_return(
            [],
            status_reason="NO_MATCHING_COLOR",
            available_colors=available_colors,
            message=(
                f"Невозможно подобрать букет в гамме «{data.color}» — подходящих цветов "
                f"на {data.desired_date.strftime('%d.%m.%Y')} нет в наличии. "
                f"Доступные оттенки: {', '.join(available_colors)}."
            ),
        )

    # 3. Check if selected packaging has enough stock even for 1 stem.
    if material:
        min_mat_qty = resolve_material_quantity(
            db, material.kind, 1, material.unit_id, material.legacy_norm_allowed
        )
        if material.stock - material.reserved < min_mat_qty:
            return save_and_return(
                [],
                status_reason="PACKAGING_OUT_OF_STOCK",
                available_colors=available_colors,
                message=(
                    f"Оформление «{material.name}» сейчас отсутствует на складе. "
                    "Выберите другую упаковку или «Без упаковки»."
                ),
            )

    # 4. Sort eligible varieties by color specificity, mood fit, price, id.
    preferred = _mood_preferences(data.mood, data.occasion)
    eligible_sorted = sorted(
        eligible,
        key=lambda r: (
            color_match_rank(r, data.color) or 0,
            not any(c in r["color"].casefold() for c in preferred)
            if preferred
            else False,
            r["price"],
            r["id"],
        ),
    )
    by_id = {r["id"]: r for r in eligible_sorted}

    mono_raw = build_suggestions(
        eligible_sorted,
        color=data.color,
        mood=data.mood,
        occasion=data.occasion,
        quantity=data.size,
        budget=data.budget,
        price_for=price_for,
        segments=segments,
    )
    mono_items = []
    for item in mono_raw:
        row = by_id[item["variety_id"]]
        mono_items.append(
            {
                **item,
                "title": f"Монобукет «{row['name']}»",
                "composition_type": "MONO",
                "flowers": [
                    {
                        "variety_id": row["id"],
                        "name": row["name"],
                        "stage": data.stage,
                        "quantity": item["quantity"],
                        "color": row["color"],
                    }
                ],
            }
        )

    mix_items = build_mix_suggestions(
        eligible_sorted,
        stage=data.stage,
        quantity=data.size,
        budget=data.budget,
        price_for_flowers=price_for_flowers,
    )

    prefer_mix = (
        is_any_color(data.color)
        or "ярк" in data.mood.casefold()
        or "празд" in data.occasion.casefold()
    )
    combined: list[dict] = []
    seen_compositions: set[tuple[tuple[int, int], ...]] = set()
    for item in mono_items + mix_items:
        comp_key = tuple(
            sorted((f["variety_id"], f["quantity"]) for f in item["flowers"])
        )
        if comp_key in seen_compositions:
            continue
        seen_compositions.add(comp_key)
        combined.append(item)

    def sort_key(item: dict) -> tuple:
        exact_qty = item["quantity"] == data.size
        qty_gap = abs(item["quantity"] - data.size)
        is_mix = item["composition_type"] == "MIX"
        best_color = min(
            (color_match_rank(by_id[f["variety_id"]], data.color) or 0)
            for f in item["flowers"]
        )
        return (
            not exact_qty,
            qty_gap,
            (not is_mix) if prefer_mix else is_mix,
            best_color,
            Decimal(item["price"]),
            item["variety_id"],
        )

    combined.sort(key=sort_key)
    items = combined[:4]

    if not items:
        min_one = min(price_for(r, 1) for r in eligible_sorted)
        min_str = str(min_one) if min_one.is_finite() else None
        return save_and_return(
            [],
            status_reason="BUDGET_TOO_LOW",
            available_colors=available_colors,
            min_budget_required=min_str,
            message=(
                f"Невозможно уложиться в бюджет {data.budget} ₽: минимальный подходящий букет "
                f"с выбранным оформлением стоит от {min_one} ₽."
                if min_str
                else "Невозможно подобрать букет в заданный бюджет."
            ),
        )

    base = Decimal(items[0]["price"])
    for item in items:
        item["price_difference"] = str(Decimal(item["price"]) - base)
        item["stage"] = data.stage
        item["desired_date"] = data.desired_date.isoformat()
        item["date_difference_days"] = 0

    return save_and_return(items)


@router.get("/admin/recommendations")
def list_recommendations(
    db: Session = Depends(get_db), user: User = Depends(require_seller)
):
    return [
        {
            "id": r.id,
            "preferences": json.loads(r.preferences),
            "result": json.loads(r.result),
            "created_at": r.created_at,
        }
        for r in db.scalars(
            select(Recommendation).order_by(Recommendation.id.desc()).limit(100)
        ).all()
    ]
