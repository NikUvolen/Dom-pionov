import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import (
    BouquetTemplate,
    BouquetTemplateFlower,
    Color,
    CutBatch,
    HarvestForecast,
    Material,
    MaterialKind,
    Setting,
    Variety,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _public_description(description: str | None) -> str:
    # Seller text is kept as entered in storage. The old catalog import
    # decorated the text with a price note and the reference photo credit.
    text = re.sub(
        r"^(?:Цветовая группа: [^.]+\.|Неизвестный сорт\.)\s*"
        r"Цена указана за один срезанный стебель\.\s*",
        "",
        (description or "").strip(),
    )
    text = re.sub(
        r"(?:Справочное фото сорта, не фото хозяйства\.|"
        r"Иллюстративное фото пиона: не подтверждает сорт, внешний вид цветов может отличаться\.)"
        r"\s*Фото: [^;]+; [^;]+; источник: https?://\S+",
        "",
        text,
    )
    return re.sub(r"https?://[^\s)<>]+", "", text).strip()


def _stage_metrics(
    db: Session,
    variety_id: int,
    stage: str,
    desired_date: date | None,
    today: date,
    preorders_enabled: bool,
) -> dict[str, int | str]:
    if desired_date is not None and desired_date < today:
        return {"stock": 0, "preorder": 0, "status": "UNAVAILABLE"}

    stock_stmt = select(
        func.coalesce(func.sum(CutBatch.stock - CutBatch.reserved), 0)
    ).where(CutBatch.variety_id == variety_id, CutBatch.stage == stage)
    if desired_date is not None:
        stock_stmt = stock_stmt.where(CutBatch.cut_date <= desired_date)
    stock = int(db.scalar(stock_stmt) or 0)

    preorder = 0
    if desired_date is not None and desired_date > today and preorders_enabled:
        preorder = int(
            db.scalar(
                select(
                    func.coalesce(
                        func.sum(HarvestForecast.quantity - HarvestForecast.reserved),
                        0,
                    )
                ).where(
                    HarvestForecast.variety_id == variety_id,
                    HarvestForecast.stage == stage,
                    HarvestForecast.start_date <= desired_date,
                    HarvestForecast.end_date >= desired_date,
                )
            )
            or 0
        )

    if stock > 0:
        status = "IN_STOCK"
    elif preorder > 0:
        status = "PREORDER"
    else:
        status = "UNAVAILABLE"
    return {"stock": stock, "preorder": preorder, "status": status}


@router.get("/varieties")
def varieties(
    db: Session = Depends(get_db),
    q: str | None = None,
    desired_date: date | None = None,
):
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
    today = datetime.now(ZoneInfo("Asia/Irkutsk")).date()
    settings = db.get(Setting, 1)
    preorders_enabled = True if settings is None else bool(settings.preorders_enabled)
    result = []
    for v in values:
        stage_availability = {
            stage: _stage_metrics(
                db, v.id, stage, desired_date, today, preorders_enabled
            )
            for stage in ("BUD", "OPEN")
        }
        availability = {
            stage: int(stage_availability[stage]["stock"]) for stage in ("BUD", "OPEN")
        }
        result.append(
            {
                "id": v.id,
                "name": v.name,
                "nameRu": v.name_ru or v.name,
                "originalName": v.original_name,
                "visualProfileId": v.visual_profile_id,
                "visualProfile": v.visual_profile,
                "color": v.color,
                "price": v.price,
                "description": _public_description(v.description),
                "photo_url": v.photo_url,
                "active": v.active,
                "shade": v.shade,
                "flower_form": v.flower_form,
                "fragrance_intensity": v.fragrance_intensity,
                "fragrance_description": v.fragrance_description,
                "bud_diameter_min_cm": v.bud_diameter_min_cm,
                "bud_diameter_max_cm": v.bud_diameter_max_cm,
                "bloom_diameter_min_cm": v.bloom_diameter_min_cm,
                "bloom_diameter_max_cm": v.bloom_diameter_max_cm,
                "stem_length_min_cm": v.stem_length_min_cm,
                "stem_length_max_cm": v.stem_length_max_cm,
                "availability": availability,
                "stage_availability": stage_availability,
                "available": availability["BUD"] + availability["OPEN"],
            }
        )
    return result


@router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return [
        {
            "id": m.id,
            "name": m.name,
            "kind": m.kind,
            "kind_code": kind.code if kind else m.kind,
            "color": m.color,
            "color_ref": {
                "id": color.id,
                "name": color.name,
                "hex_code": color.hex_code,
            }
            if color
            else None,
            "unit": m.unit,
            "sale_price": m.sale_price,
            "available": m.stock - m.reserved,
        }
        for m, kind, color in db.execute(
            select(Material, MaterialKind, Color)
            .outerjoin(MaterialKind, Material.kind_id == MaterialKind.id)
            .outerjoin(Color, Material.color_id == Color.id)
            .where(Material.active.is_(True))
        ).all()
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
