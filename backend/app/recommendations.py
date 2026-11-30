import json
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import csrf, current_user, require_seller
from .db import get_db
from .models import CutBatch, HarvestForecast, Recommendation, User, Variety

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
    rows = []
    for v in db.scalars(select(Variety).where(Variety.active.is_(True))).all():
        physical = (
            db.scalar(
                select(
                    func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
                ).where(CutBatch.variety_id == v.id, CutBatch.stage == data.stage)
            )
            or 0
        )
        forecast = (
            db.scalar(
                select(
                    func.coalesce(
                        func.sum(HarvestForecast.quantity - HarvestForecast.reserved), 0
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
    ranked = rank_candidates(
        rows, color=data.color, quantity=data.size, budget=data.budget
    )
    items = [
        {
            "variety_id": v["id"],
            "stage": data.stage,
            "quantity": data.size,
            "price": str(v["price"] * data.size),
            "color": v["color"],
        }
        for v in ranked[:3]
    ]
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
