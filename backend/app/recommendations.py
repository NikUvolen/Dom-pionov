import json
from datetime import date, datetime
from decimal import Decimal
from itertools import pairwise
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import csrf, current_user, require_seller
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
from .order_service import calculate
from .schemas import CheckoutInput

router = APIRouter(tags=["recommendations"])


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
    tone = f"{mood} {occasion}".casefold()
    preferred = (
        ("бел", "роз", "white", "pink")
        if any(x in tone for x in ("неж", "спокой", "свадьб"))
        else ("крас", "корал", "red", "coral")
        if any(x in tone for x in ("ярк", "страст", "юбилей"))
        else ()
    )
    candidates = []
    for row in rows:
        maximum = min(quantity, row["available"])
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
        score = (
            row["color"].casefold() != color.casefold() if color else False,
            not any(c in color_value for c in preferred) if preferred else False,
        )
        candidates.append(
            (
                chosen != quantity,
                score,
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


class RecommendationInput(BaseModel):
    occasion: str
    mood: str
    color: str
    size: int = Field(gt=0, le=10000)
    budget: Decimal = Field(gt=0)
    packaging_id: int | None = None
    desired_date: date
    stage: str = "BUD"


@router.post("/recommendations", dependencies=[Depends(csrf)])
def recommend(
    data: RecommendationInput,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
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
    rows = []
    for v in db.scalars(select(Variety).where(Variety.active.is_(True))).all():
        physical = (
            db.scalar(
                select(
                    func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
                ).where(
                    CutBatch.variety_id == v.id,
                    CutBatch.stage == data.stage,
                    CutBatch.cut_date <= data.desired_date,
                )
            )
            or 0
        )
        forecast = 0
        if data.desired_date > today and (not settings or settings.preorders_enabled):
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
                        HarvestForecast.stage == data.stage,
                        HarvestForecast.start_date <= data.desired_date,
                        HarvestForecast.end_date >= data.desired_date,
                    )
                )
                or 0
            )
        rows.append(
            {
                "id": v.id,
                "name": v.name,
                "color": v.color,
                "price": v.price,
                "available": physical + forecast,
            }
        )

    norms = (
        db.scalars(select(MaterialNorm).where(MaterialNorm.kind == material.kind)).all()
        if material
        else []
    )
    if material and not norms:
        raise HTTPException(409, "Не настроена норма оформления")
    boundaries = {1, data.size + 1}
    for norm in norms:
        boundaries.add(max(1, min(data.size + 1, norm.min_stems)))
        if norm.max_stems is not None:
            boundaries.add(max(1, min(data.size + 1, norm.max_stems + 1)))
    edges = sorted(boundaries)
    segments = [
        (start, end - 1)
        for start, end in pairwise(edges)
        if not material
        or any(
            n.min_stems <= start and (n.max_stems is None or n.max_stems >= start)
            for n in norms
        )
    ]

    def price_for(row, amount):
        if material:
            norm = db.scalar(
                select(MaterialNorm)
                .where(
                    MaterialNorm.kind == material.kind,
                    MaterialNorm.min_stems <= amount,
                    (
                        MaterialNorm.max_stems.is_(None)
                        | (MaterialNorm.max_stems >= amount)
                    ),
                )
                .order_by(MaterialNorm.min_stems.desc())
            )
            if not norm:
                raise HTTPException(409, "Не настроена норма оформления")
            used = norm.quantity + norm.increment_per_ten * max(
                0, (amount - 40 + 9) // 10
            )
            if material.stock - material.reserved < used:
                return Decimal("Infinity")
        checkout = CheckoutInput.model_validate(
            {
                "items": [
                    {
                        "kind": "CUSTOM",
                        "source": "QUIZ",
                        "flowers": [
                            {
                                "variety_id": row["id"],
                                "stage": data.stage,
                                "quantity": amount,
                            }
                        ],
                        "packaging_id": data.packaging_id,
                    }
                ],
                "fulfillment": "PICKUP",
                "desired_date": data.desired_date,
            }
        )
        return calculate(db, checkout, user)["goods_total"]

    items = build_suggestions(
        rows,
        color=data.color,
        mood=data.mood,
        occasion=data.occasion,
        quantity=data.size,
        budget=data.budget,
        price_for=price_for,
        segments=segments,
    )[:3]
    for item in items:
        item["stage"] = data.stage
        item["desired_date"] = data.desired_date.isoformat()
        item["date_difference_days"] = 0
    record = Recommendation(
        user_id=user.id,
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
    }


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
