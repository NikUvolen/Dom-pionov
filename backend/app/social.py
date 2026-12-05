from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import csrf, current_user, require_seller
from .db import get_db
from .models import Favorite, Review, User, Variety
from .orders import owned

router = APIRouter()


@router.get("/favorites")
def favorites(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return list(
        db.scalars(
            select(Favorite.variety_id)
            .join(Variety, Favorite.variety_id == Variety.id)
            .where(Favorite.user_id == user.id, Variety.active.is_(True))
            .order_by(Favorite.variety_id)
        ).all()
    )


@router.post("/favorites/{id}", dependencies=[Depends(csrf)])
def add_favorite(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    variety = db.get(Variety, id)
    if not variety or not variety.active:
        raise HTTPException(404, "Сорт не найден")
    if not db.get(Favorite, (user.id, id)):
        db.add(Favorite(user_id=user.id, variety_id=id))
        db.commit()
    return {"id": id}


@router.delete("/favorites/{id}", dependencies=[Depends(csrf)])
def remove_favorite(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    value = db.get(Favorite, (user.id, id))
    if value:
        db.delete(value)
        db.commit()
    return {"ok": True}


class ReviewInput(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str = Field(min_length=1, max_length=3000)


@router.get("/reviews")
def reviews(db: Session = Depends(get_db)):
    return [
        {"id": r.id, "rating": r.rating, "text": r.text}
        for r in db.scalars(select(Review).where(Review.approved.is_(True))).all()
    ]


@router.post("/orders/{id}/review", dependencies=[Depends(csrf)])
def review(
    id: int,
    data: ReviewInput,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    order = owned(db, id, user)
    if order.status != "COMPLETED":
        raise HTTPException(409, "Отзыв доступен после выполнения заказа")
    row = db.scalar(select(Review).where(Review.order_id == id))
    if row and row.user_id != user.id:
        raise HTTPException(403, "Недостаточно прав")
    if not row:
        row = Review(order_id=id, user_id=user.id, rating=data.rating, text=data.text)
        db.add(row)
    else:
        row.rating = data.rating
        row.text = data.text
        row.approved = False
    db.commit()
    db.refresh(row)
    return {"id": row.id, "approved": row.approved}


class ModerateInput(BaseModel):
    approved: bool


@router.patch("/admin/reviews/{id}", dependencies=[Depends(csrf)])
def moderate(
    id: int,
    data: ModerateInput,
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    row = db.get(Review, id)
    if not row:
        raise HTTPException(404, "Отзыв не найден")
    row.approved = data.approved
    db.commit()
    return {"id": row.id, "approved": row.approved}


@router.get("/admin/reviews")
def admin_reviews(db: Session = Depends(get_db), user: User = Depends(require_seller)):
    return [
        {
            "id": r.id,
            "order_id": r.order_id,
            "rating": r.rating,
            "text": r.text,
            "approved": r.approved,
        }
        for r in db.scalars(select(Review).order_by(Review.id.desc())).all()
    ]
