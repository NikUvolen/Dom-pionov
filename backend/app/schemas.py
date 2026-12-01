from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class FlowerInput(BaseModel):
    variety_id: int
    stage: Literal["BUD", "OPEN"]
    quantity: int = Field(gt=0, le=10000)


class BouquetInput(BaseModel):
    kind: Literal["STEMS", "READY", "CUSTOM"]
    source: Literal["CATALOG", "QUIZ", "CONSTRUCTOR", "MANUAL"]
    template_id: int | None = None
    flowers: list[FlowerInput] = Field(min_length=1, max_length=100)
    packaging_id: int | None = None
    ribbon_id: int | None = None


class CheckoutInput(BaseModel):
    edit_order_id: int | None = None
    recommendation_id: int | None = None
    quote_token: str | None = None
    customer_id: int | None = None
    items: list[BouquetInput] = Field(min_length=1, max_length=100)
    fulfillment: Literal["PICKUP", "TAXI"]
    desired_date: date
    recipient_name: str | None = None
    recipient_phone: str | None = None
    address: str | None = None
    comment: str | None = None

    @model_validator(mode="after")
    def validate_delivery(self):
        if self.fulfillment == "TAXI" and not all(
            (self.address, self.recipient_name, self.recipient_phone)
        ):
            raise ValueError("Укажите адрес и получателя")
        return self


class VarietyInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    color: str = Field(min_length=1, max_length=100)
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    description: str = ""
    photo_url: str | None = None
    active: bool = True


class BatchInput(BaseModel):
    variety_id: int
    plot_id: int | None = None
    bush_id: int | None = None
    stage: Literal["BUD", "OPEN"]
    quantity: int = Field(gt=0)
    cut_date: date


class LossInput(BaseModel):
    quantity: int = Field(gt=0)
    reason: str = Field(min_length=1)


class PlotInput(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    note: str | None = None


class BushInput(BaseModel):
    code: str = Field(min_length=1, max_length=100)
    plot_id: int
    variety_id: int
    active: bool = True


class ForecastInput(BaseModel):
    variety_id: int
    plot_id: int | None = None
    stage: Literal["BUD", "OPEN"]
    start_date: date
    end_date: date
    quantity: int = Field(ge=0)


class MaterialInput(BaseModel):
    name: str
    kind: Literal["RIBBON", "FILM", "PAPER", "OTHER"]
    color: str | None = None
    unit: str
    sale_price: Decimal = Field(ge=0)


class ReceiptInput(BaseModel):
    quantity: Decimal = Field(gt=0, decimal_places=4)
    unit_cost: Decimal = Field(ge=0, decimal_places=4)


class StatusInput(BaseModel):
    status: Literal[
        "NEW",
        "AWAITING_PREPAYMENT",
        "CONFIRMED",
        "ASSEMBLING",
        "READY",
        "IN_DELIVERY",
        "COMPLETED",
        "CANCELLED",
    ]
    reason: str | None = None


class PaymentInput(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    method: Literal["CASH", "TRANSFER"]
    received_at: datetime | None = None


class RefundInput(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    reason: str = Field(min_length=1)


class TemplateFlowerInput(BaseModel):
    variety_id: int
    stage: Literal["BUD", "OPEN"]
    quantity: int = Field(gt=0)


class TemplateInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    photo_url: str | None = None
    active: bool = True
    items: list[TemplateFlowerInput] = Field(min_length=1)


class NormInput(BaseModel):
    kind: Literal["RIBBON", "FILM", "PAPER", "OTHER"]
    min_stems: int = Field(gt=0)
    max_stems: int | None = Field(default=None, gt=0)
    quantity: Decimal = Field(ge=0)
    increment_per_ten: Decimal = Field(default=Decimal(0), ge=0)


class SettingsInput(BaseModel):
    prepayment_percent: Decimal = Field(ge=0, le=100, decimal_places=2)
    reservation_hours: int = Field(gt=0, le=8760)
    preorders_enabled: bool
    plan_per_bush: Decimal = Field(ge=0, decimal_places=2)


class ManualCheckout(CheckoutInput):
    customer_id: int
    channel: Literal["WEB", "TELEGRAM", "PHONE", "IN_PERSON"]


class SalesReturnInput(BaseModel):
    order_flower_id: int
    quantity: int = Field(gt=0)
    reason: str = Field(min_length=1)


class CustomerInput(BaseModel):
    phone: str
    name: str = Field(min_length=1, max_length=200)


class LoyaltyRuleInput(BaseModel):
    threshold: int = Field(ge=0)
    percent: Decimal = Field(ge=0, le=100, decimal_places=2)


class SeasonPlanInput(BaseModel):
    year: int = Field(ge=2000, le=2100)
    per_bush: Decimal = Field(ge=0, decimal_places=2)
