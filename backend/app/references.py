import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import csrf, require_seller
from .db import get_db
from .models import Color, ColorGroup, MaterialKind, MeasurementUnit

router = APIRouter(
    prefix="/admin/references",
    tags=["references"],
    dependencies=[Depends(require_seller)],
)
MODELS = {
    "color-groups": ColorGroup,
    "colors": Color,
    "material-kinds": MaterialKind,
    "measurement-units": MeasurementUnit,
}


class ReferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    active: bool | None = None
    code: str | None = None
    symbol: str | None = None
    group_id: int | None = None
    hex_code: str | None = None


def model_for(resource):
    if resource not in MODELS:
        raise HTTPException(404, "Справочник не найден")
    return MODELS[resource]


def serialize(row):
    return {col.name: getattr(row, col.name) for col in row.__table__.columns}


@router.get("/{resource}")
def list_references(
    resource: str,
    q: str | None = None,
    active: bool | None = None,
    db: Session = Depends(get_db),
):
    model = model_for(resource)
    stmt = select(model)
    if q:
        stmt = stmt.where(model.name.ilike(f"%{q.strip()}%"))
    if active is not None:
        stmt = stmt.where(model.active == active)
    return [
        serialize(row)
        for row in db.scalars(stmt.order_by(func.lower(model.name), model.id))
    ]


def save(resource, data, db, row=None):
    model = model_for(resource)
    values = data.model_dump(exclude_unset=True)
    allowed = {col.name for col in model.__table__.columns} - {"id"}
    if set(values) - allowed:
        raise HTTPException(422, "Недопустимые поля")
    if row is not None and "code" in values and values["code"] != row.code:
        raise HTTPException(422, "Код нельзя изменить")
    for key, limit in (
        ("name", 100),
        ("code", 20 if resource == "measurement-units" else 30),
        ("symbol", 20),
    ):
        if isinstance(values.get(key), str) and len(values[key]) > limit:
            raise HTTPException(422, "Слишком длинное значение")
    for key in ("active", "code", "symbol"):
        if key in values and (
            values[key] is None
            or (isinstance(values[key], str) and not values[key].strip())
        ):
            raise HTTPException(422, "Заполните обязательные поля")
    if "name" in values:
        values["name"] = (values["name"] or "").strip()
        if not values["name"]:
            raise HTTPException(422, "Укажите название")
    if "hex_code" in values:
        values["hex_code"] = (values["hex_code"] or "").upper()
        if not re.fullmatch(r"#[0-9A-F]{6}", values["hex_code"]):
            raise HTTPException(422, "Некорректный цвет")
    if (
        "group_id" in values
        and values["group_id"] is not None
        and not db.get(ColorGroup, values["group_id"])
    ):
        raise HTTPException(422, "Группа не найдена")
    if (
        resource == "material-kinds"
        and row is None
        and values.get("code") not in {"RIBBON", "FILM", "PAPER", "OTHER"}
    ):
        raise HTTPException(422, "Для вида материала не настроены правила расхода")
    if row is None:
        required = (
            {"name"}
            | ({"hex_code"} if resource == "colors" else set())
            | (
                {"code"}
                if resource in ("material-kinds", "measurement-units")
                else set()
            )
            | ({"symbol"} if resource == "measurement-units" else set())
        )
        if any(not values.get(key) for key in required):
            raise HTTPException(422, "Заполните обязательные поля")
        row = model(**values)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "Такое значение уже существует или используется"
        ) from None
    db.refresh(row)
    return serialize(row)


@router.post("/{resource}", status_code=201, dependencies=[Depends(csrf)])
def create_reference(
    resource: str, data: ReferenceInput, db: Session = Depends(get_db)
):
    return save(resource, data, db)


@router.patch("/{resource}/{id}", dependencies=[Depends(csrf)])
def update_reference(
    resource: str, id: int, data: ReferenceInput, db: Session = Depends(get_db)
):
    row = db.get(model_for(resource), id)
    if not row:
        raise HTTPException(404, "Значение не найдено")
    return save(resource, data, db, row)
