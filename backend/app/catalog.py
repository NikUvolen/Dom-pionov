from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import BouquetTemplate, BouquetTemplateFlower, CutBatch, Material, Variety

router = APIRouter(prefix="/catalog", tags=["catalog"])


@router.get("/varieties")
def varieties(db: Session = Depends(get_db), q: str | None = None):
    values = db.scalars(
        select(Variety).where(Variety.active.is_(True)).order_by(Variety.name)
    ).all()
    query = q.strip().casefold() if isinstance(q, str) else ""
    if query:
        values = [
            v
            for v in values
            if query in (v.name_ru or v.name).casefold()
            or query in (v.original_name or "").casefold()
        ]
    return [
        {
            "id": v.id,
            "name": v.name,
            "nameRu": v.name_ru or v.name,
            "originalName": v.original_name,
            "visualProfileId": v.visual_profile_id,
            "visualProfile": v.visual_profile,
            "color": v.color,
            "price": v.price,
            "description": v.description,
            "photo_url": v.photo_url,
            "active": v.active,
            "availability": {
                stage: db.scalar(
                    select(
                        func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
                    ).where(CutBatch.variety_id == v.id, CutBatch.stage == stage)
                )
                for stage in ("BUD", "OPEN")
            },
            "available": db.scalar(
                select(
                    func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
                ).where(CutBatch.variety_id == v.id)
            ),
        }
        for v in values
    ]


@router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return [
        {
            "id": m.id,
            "name": m.name,
            "kind": m.kind,
            "color": m.color,
            "unit": m.unit,
            "sale_price": m.sale_price,
            "available": m.stock - m.reserved,
        }
        for m in db.scalars(select(Material).where(Material.active.is_(True))).all()
    ]


@router.get("/bouquets")
def bouquets(db: Session = Depends(get_db)):
    result = []
    for b in db.scalars(
        select(BouquetTemplate).where(BouquetTemplate.active.is_(True))
    ).all():
        flowers = db.scalars(
            select(BouquetTemplateFlower).where(
                BouquetTemplateFlower.template_id == b.id
            )
        ).all()
        result.append(
            {
                "id": b.id,
                "name": b.name,
                "description": b.description,
                "photo_url": b.photo_url,
                "items": [
                    {
                        "variety_id": f.variety_id,
                        "stage": f.stage,
                        "quantity": f.quantity,
                    }
                    for f in flowers
                ],
                "price": sum(
                    (
                        v.price * f.quantity
                        for f in flowers
                        if (v := db.get(Variety, f.variety_id)) is not None
                    ),
                    Decimal(0),
                ),
            }
        )
    return result
