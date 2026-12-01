from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from . import orders_service
from .auth import csrf, current_user, require_seller
from .db import get_db
from .models import (
    Order,
    User,
)
from .schemas import CheckoutInput, PaymentInput, RefundInput, StatusInput

router = APIRouter(tags=["orders"])


def owned(db: Session, id: int, user: User) -> Order:
    return orders_service.owned(db=db, id=id, user=user)


def serialize(db: Session, order: Order) -> dict:
    return orders_service.serialize(db=db, order=order)


@router.post("/orders/quote")
def quote(
    data: CheckoutInput,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return orders_service.quote(data=data, db=db, user=user)


@router.post("/orders", status_code=201, dependencies=[Depends(csrf)])
def create(
    data: CheckoutInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return orders_service.create(data=data, key=key, db=db, user=user)


@router.get("/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return orders_service.list_orders(db=db, user=user)


@router.get("/orders/{id}")
def get_order(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return orders_service.get_order(id=id, db=db, user=user)


@router.post("/orders/{id}/cancel", dependencies=[Depends(csrf)])
def cancel(
    id: int,
    data: dict,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return orders_service.cancel(id=id, data=data, db=db, user=user)


@router.post("/admin/orders/{id}/status", dependencies=[Depends(csrf)])
def status(
    id: int,
    data: StatusInput,
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    return orders_service.status(id=id, data=data, db=db, user=user)


@router.post("/admin/orders/{id}/payments", dependencies=[Depends(csrf)])
def payment(
    id: int,
    data: PaymentInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    return orders_service.payment(id=id, data=data, key=key, db=db, user=user)


@router.post("/admin/orders/{id}/refunds", dependencies=[Depends(csrf)])
def refund(
    id: int,
    data: RefundInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    return orders_service.refund(id=id, data=data, key=key, db=db, user=user)


from .schemas import ManualCheckout


@router.post("/admin/orders", status_code=201, dependencies=[Depends(csrf)])
def manual_order(
    data: ManualCheckout,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    return orders_service.manual_order(data=data, key=key, db=db, user=user)


from .schemas import SalesReturnInput


@router.post("/admin/orders/{id}/sales-returns", dependencies=[Depends(csrf)])
def sales_return(
    id: int,
    data: SalesReturnInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    return orders_service.sales_return(id=id, data=data, key=key, db=db, user=user)


@router.post("/orders/{id}/repeat", dependencies=[Depends(csrf)])
def repeat(id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return orders_service.repeat(id=id, db=db, user=user)


@router.post("/admin/orders/{id}/composition", dependencies=[Depends(csrf)])
def edit_composition(
    id: int,
    data: CheckoutInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    return orders_service.edit_composition(id=id, data=data, key=key, db=db, user=user)
