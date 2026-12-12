import json
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .kiosk_service import available_flowers, held_materials
from .models import (
    BouquetTemplate,
    BouquetTemplateFlower,
    BouquetTemplateMaterial,
    FlowerVariety,
    Material,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])


def row(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


@lru_cache(maxsize=1)
def profiles():
    return json.loads(
        (Path(__file__).parent / "data" / "peony_visual_profiles.json").read_text()
    )


def varieties_json(db: Session, all_rows=False):
    stock = available_flowers(db)
    rows = db.scalars(
        select(FlowerVariety).order_by(
            FlowerVariety.priority.desc(), FlowerVariety.name
        )
    ).all()
    out = []
    for v in rows:
        if not all_rows and not v.active:
            continue
        visual = next(
            (
                x
                for x in profiles()
                if x.get("nameRu", "").casefold() == v.name.casefold()
                or x.get("id", "").replace("-", "").casefold()
                == v.code.replace("-", "").casefold()
                or x.get("originalName", "").casefold() == v.name.casefold()
            ),
            None,
        )
        availability = {s: stock.get((v.id, s), 0) for s in ("BUD", "OPEN")}
        out.append(
            {
                **row(v),
                "color": v.color_group,
                "price": v.unit_price,
                "visualProfile": visual,
                "availability": availability,
                "available": sum(availability.values()),
            }
        )
    return out


def materials_json(db: Session, all_rows=False):
    held = held_materials(db)
    return [
        {
            **row(m),
            "available": max(Decimal(0), m.stock - held.get(m.id, Decimal(0))),
            "reserved": held.get(m.id, Decimal(0)),
            "kind_code": m.category or m.kind,
            "color_ref": {"hex_code": m.color, "name": m.name, "id": m.id},
            "sale_price": m.unit_price,
        }
        for m in db.scalars(select(Material).order_by(Material.name)).all()
        if all_rows or m.active
    ]


def templates_json(db: Session, all_rows=False):
    stock = available_flowers(db)
    mats = {m["id"]: m for m in materials_json(db, True)}
    varieties = {v.id: v for v in db.scalars(select(FlowerVariety)).all()}
    result = []
    for t in db.scalars(select(BouquetTemplate).order_by(BouquetTemplate.id)).all():
        if not all_rows and not t.published:
            continue
        flowers = db.scalars(
            select(BouquetTemplateFlower).where(
                BouquetTemplateFlower.template_id == t.id
            )
        ).all()
        materials = db.scalars(
            select(BouquetTemplateMaterial).where(
                BouquetTemplateMaterial.template_id == t.id
            )
        ).all()
        price = sum(
            (
                varieties[f.variety_id].unit_price * f.quantity
                for f in flowers
                if f.variety_id in varieties
            ),
            Decimal(0),
        ) + sum(
            (
                mats[m.material_id]["unit_price"] * m.quantity
                for m in materials
                if m.material_id in mats
            ),
            Decimal(0),
        )
        available = (
            bool(flowers)
            and all(
                f.variety_id in varieties
                and varieties[f.variety_id].active
                and stock.get((f.variety_id, f.stage), 0) >= f.quantity
                for f in flowers
            )
            and all(
                m.material_id in mats
                and mats[m.material_id]["active"]
                and mats[m.material_id]["available"] >= m.quantity
                for m in materials
            )
        )
        result.append(
            {
                **row(t),
                "flowers": [row(x) for x in flowers],
                "materials": [row(x) for x in materials],
                "price": price,
                "available": available,
            }
        )
    return result


@router.get("/varieties")
def varieties(db: Session = Depends(get_db)):
    return varieties_json(db)


@router.get("/materials")
def materials(db: Session = Depends(get_db)):
    return materials_json(db)


@router.get("/bouquets")
def bouquets(db: Session = Depends(get_db)):
    return templates_json(db)
