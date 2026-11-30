import hashlib

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import csrf, current_user, require_seller
from .db import get_db
from .events import dispatch, order_event
from .models import (
    Customer,
    Order,
    OrderFlower,
    OrderHistory,
    OrderItem,
    OrderPhoto,
    Payment,
    User,
)
from .order_service import calculate, create_order, paid_total, transition
from .schemas import CheckoutInput, PaymentInput, RefundInput, StatusInput

router = APIRouter(tags=["orders"])


def owned(db: Session, id: int, user: User) -> Order:
    order = db.get(Order, id)
    customer = db.get(Customer, order.customer_id) if order else None
    if not order or (
        user.role != "SELLER" and (not customer or customer.user_id != user.id)
    ):
        raise HTTPException(404, "Заказ не найден")
    return order


def serialize(db: Session, order: Order) -> dict:
    items = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    history = db.scalars(
        select(OrderHistory)
        .where(OrderHistory.order_id == order.id)
        .order_by(OrderHistory.id)
    ).all()
    paid = paid_total(db, order.id)
    return {
        "id": order.id,
        "number": str(order.id),
        "status": order.status,
        "resource_status": order.resource_status,
        "customer_id": order.customer_id,
        "channel": order.channel,
        "fulfillment": order.fulfillment,
        "desired_date": order.desired_date,
        "created_at": order.created_at,
        "completed_at": order.completed_at,
        "flower_total": order.flower_total,
        "goods_total": order.goods_total,
        "total": order.total,
        "discount_amount": order.discount_amount,
        "discount_percent": order.discount_percent,
        "prepayment_required": order.prepayment_required,
        "paid_total": paid,
        "balance_due": order.total - paid,
        "items": [
            {
                "id": i.id,
                "kind": i.kind,
                "source": i.source,
                "packaging_id": i.packaging_id,
                "ribbon_id": i.ribbon_id,
                "flowers": [
                    {
                        "variety_id": f.variety_id,
                        "stage": f.stage,
                        "quantity": f.quantity,
                        "unit_price": f.unit_price,
                    }
                    for f in db.scalars(
                        select(OrderFlower).where(OrderFlower.item_id == i.id)
                    ).all()
                ],
            }
            for i in items
        ],
        "history": [
            {"status": h.status, "created_at": h.created_at, "reason": h.reason}
            for h in history
        ],
    }


@router.post("/orders/quote")
def quote(
    data: CheckoutInput,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    from .quote_token import sign_quote

    customer = None
    if data.customer_id is not None:
        if user.role != "SELLER":
            raise HTTPException(403, "Недостаточно прав")
        customer = db.get(Customer, data.customer_id)
        if not customer:
            raise HTTPException(404, "Покупатель не найден")
    result = calculate(db, data, user, customer)
    result.pop("resolved")
    payload = data.model_dump(mode="json", exclude={"quote_token", "customer_id"})
    result["quote_token"] = sign_quote(
        payload, result, -customer.id if customer else user.id
    )
    result["items"] = payload["items"]
    return result


@router.post("/orders", status_code=201, dependencies=[Depends(csrf)])
def create(
    data: CheckoutInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if not data.quote_token:
        raise HTTPException(422, "Подтвердите расчёт заказа")
    if data.customer_id is not None:
        raise HTTPException(403, "Недостаточно прав")
    return serialize(
        db, create_order(db, data, user, key, quote_token=data.quote_token)
    )


@router.get("/orders")
def list_orders(db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = select(Order).order_by(Order.id.desc())
    if user.role != "SELLER":
        query = query.join(Customer, Order.customer_id == Customer.id).where(
            Customer.user_id == user.id
        )
    return [serialize(db, v) for v in db.scalars(query).all()]


@router.get("/orders/{id}")
def get_order(
    id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return serialize(db, owned(db, id, user))


@router.post("/orders/{id}/cancel", dependencies=[Depends(csrf)])
def cancel(
    id: int,
    data: dict,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    order = owned(db, id, user)
    if user.role != "SELLER" and order.status not in {
        "NEW",
        "AWAITING_PREPAYMENT",
        "CONFIRMED",
    }:
        raise HTTPException(409, "Обратитесь к продавцу для отмены")
    return serialize(db, transition(db, order, "CANCELLED", user, data.get("reason")))


@router.post("/admin/orders/{id}/status", dependencies=[Depends(csrf)])
def status(
    id: int,
    data: StatusInput,
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    order = owned(db, id, user)
    photo = (
        db.scalar(select(OrderPhoto.id).where(OrderPhoto.order_id == id)) is not None
    )
    return serialize(db, transition(db, order, data.status, user, data.reason, photo))


@router.post("/admin/orders/{id}/payments", dependencies=[Depends(csrf)])
def payment(
    id: int,
    data: PaymentInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    order = db.scalar(select(Order).where(Order.id == id).with_for_update())
    if not order:
        raise HTTPException(404, "Заказ не найден")
    prior = db.scalar(
        select(Payment).where(Payment.order_id == id, Payment.idempotency_key == key)
    )
    if prior:
        if (
            prior.amount != data.amount
            or prior.method != data.method
            or prior.kind != "PAYMENT"
        ):
            raise HTTPException(409, "Ключ уже использован")
        return serialize(db, order)
    if order.status == "CANCELLED" or paid_total(db, id) + data.amount > order.total:
        raise HTTPException(409, "Недопустимая сумма платежа")
    params = data.model_dump(exclude_none=True)
    db.add(
        Payment(
            order_id=id, actor_id=user.id, idempotency_key=key, kind="PAYMENT", **params
        )
    )
    db.flush()
    event_id = order_event(
        db,
        order,
        f"order:{id}:payment:{hashlib.sha256(key.encode()).hexdigest()}",
        f"Подтверждён платёж по заказу №{id}",
    )
    db.commit()
    dispatch(event_id)
    return serialize(db, order)


@router.post("/admin/orders/{id}/refunds", dependencies=[Depends(csrf)])
def refund(
    id: int,
    data: RefundInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    order = db.scalar(select(Order).where(Order.id == id).with_for_update())
    if not order:
        raise HTTPException(404, "Заказ не найден")
    prior = db.scalar(
        select(Payment).where(Payment.order_id == id, Payment.idempotency_key == key)
    )
    if prior:
        if (
            prior.amount != data.amount
            or prior.reason != data.reason
            or prior.kind != "REFUND"
        ):
            raise HTTPException(409, "Ключ уже использован")
        return serialize(db, order)
    if paid_total(db, id) < data.amount:
        raise HTTPException(409, "Возврат больше полученной суммы")
    db.add(
        Payment(
            order_id=id,
            actor_id=user.id,
            idempotency_key=key,
            kind="REFUND",
            method="TRANSFER",
            amount=data.amount,
            reason=data.reason,
        )
    )
    db.commit()
    return serialize(db, order)


from .schemas import ManualCheckout


@router.post("/admin/orders", status_code=201, dependencies=[Depends(csrf)])
def manual_order(
    data: ManualCheckout,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    customer = db.get(Customer, data.customer_id)
    if not customer:
        raise HTTPException(404, "Покупатель не найден")
    payload = CheckoutInput.model_validate(data.model_dump())
    if not data.quote_token:
        raise HTTPException(422, "Подтвердите расчёт заказа")
    return serialize(
        db,
        create_order(
            db, payload, user, key, customer, data.channel, quote_token=data.quote_token
        ),
    )


from sqlalchemy import func

from .models import SalesReturn
from .schemas import SalesReturnInput


@router.post("/admin/orders/{id}/sales-returns", dependencies=[Depends(csrf)])
def sales_return(
    id: int,
    data: SalesReturnInput,
    key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_seller),
):
    order = db.scalar(select(Order).where(Order.id == id).with_for_update())
    if not order:
        raise HTTPException(404, "Заказ не найден")
    if order.status != "COMPLETED":
        raise HTTPException(409, "Товарный возврат доступен после выполнения")
    previous = db.scalar(
        select(SalesReturn).where(
            SalesReturn.order_id == id, SalesReturn.idempotency_key == key
        )
    )
    if previous:
        if (
            previous.quantity != data.quantity
            or previous.order_flower_id != data.order_flower_id
            or previous.reason != data.reason
        ):
            raise HTTPException(409, "Ключ уже использован")
        return {"id": previous.id, "amount": previous.amount}
    flower = db.scalar(
        select(OrderFlower)
        .join(OrderItem, OrderFlower.item_id == OrderItem.id)
        .where(OrderFlower.id == data.order_flower_id, OrderItem.order_id == id)
    )
    if not flower:
        raise HTTPException(404, "Позиция не найдена")
    returned = db.scalar(
        select(func.coalesce(func.sum(SalesReturn.quantity), 0)).where(
            SalesReturn.order_flower_id == flower.id
        )
    )
    if data.quantity + returned > flower.quantity:
        raise HTTPException(409, "Количество превышает проданное")
    from .rules import allocate_discount, refund_for_units

    lines = db.scalars(
        select(OrderFlower)
        .join(OrderItem, OrderFlower.item_id == OrderItem.id)
        .where(OrderItem.order_id == id)
    ).all()
    discounts = allocate_discount(
        [(line.id, line.unit_price * line.quantity) for line in lines],
        order.discount_amount,
    )
    amount = refund_for_units(
        flower.unit_price,
        flower.quantity,
        order.discount_percent,
        returned,
        data.quantity,
        discounts[flower.id],
    )
    row = SalesReturn(
        order_id=id,
        order_flower_id=flower.id,
        quantity=data.quantity,
        amount=amount,
        actor_id=user.id,
        reason=data.reason,
        idempotency_key=key,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "amount": row.amount}


@router.post("/orders/{id}/repeat", dependencies=[Depends(csrf)])
def repeat(id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    order = owned(db, id, user)
    result = serialize(db, order)
    return {
        "items": [
            {
                "kind": "CUSTOM" if item["kind"] == "READY" else item["kind"],
                "source": item["source"],
                "flowers": [
                    {
                        "variety_id": flower["variety_id"],
                        "stage": flower["stage"],
                        "quantity": flower["quantity"],
                    }
                    for flower in item["flowers"]
                ],
                "packaging_id": item["packaging_id"],
                "ribbon_id": item["ribbon_id"],
            }
            for item in result["items"]
        ],
        "fulfillment": order.fulfillment,
        "desired_date": order.desired_date,
        "recipient_name": order.recipient_name,
        "recipient_phone": order.recipient_phone,
        "address": order.address,
        "comment": order.comment,
    }
