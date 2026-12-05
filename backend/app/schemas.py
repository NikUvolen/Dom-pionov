from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class VisualVariant(BaseModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    seed: int = Field(ge=0, le=2147483647)


class VisualShape(BaseModel):
    outerPetals: int = Field(ge=3, le=40)
    layers: int = Field(ge=1, le=14)
    ruffle: float = Field(ge=0, le=1)
    cup: float = Field(ge=0, le=1)
    petalWidth: float = Field(ge=0.1, le=2)
    centerRadius: float = Field(ge=0.05, le=0.8)


class VisualProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    nameRu: str = Field(default="", max_length=200)
    originalName: str = Field(default="", max_length=200)
    latinName: str = Field(default="", max_length=300)
    primaryColor: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    secondaryColors: list[str] = Field(min_length=1, max_length=4)
    flowerForm: Literal["DOUBLE", "BOMB", "JAPANESE", "ITO"]
    petalShape: Literal["BROAD", "ROUNDED", "RUFFLED", "WAVY"]
    petalDensity: int = Field(ge=1, le=400)
    centerType: Literal["CLOSED", "DOMED", "LEMON", "STAMINODES", "STAMENS", "LAYERED"]
    centerColor: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    diameterCm: float = Field(gt=0, le=40)
    bloomStage: Literal["BUD", "OPEN"]
    colorPattern: Literal[
        "NONE", "FLECKS", "BLUSH", "BASE_FLARES", "BANDED", "PALE_EDGE"
    ]
    category: Literal["LIGHT", "PINK", "RED", "OTHER"]
    preliminary: bool = False
    visualAsset: str | None = None
    visualAssetBud: str | None = None
    renderMode: Literal["ASSET", "PARAMETRIC"] = "ASSET"
    visualVariants: list[VisualVariant] = Field(min_length=1, max_length=12)
    shape: VisualShape

    @model_validator(mode="after")
    def validate_profile(self):
        import re
        from urllib.parse import urlsplit

        if any(
            not re.fullmatch(r"#[0-9a-fA-F]{6}", color)
            for color in self.secondaryColors
        ):
            raise ValueError("Некорректный дополнительный цвет")
        for asset in (self.visualAsset, self.visualAssetBud):
            if asset is None:
                continue
            local = bool(re.fullmatch(r"/assets/[A-Za-z0-9._/-]+", asset)) and all(
                part not in {".", ".."} for part in asset.split("/")
            )
            parsed = urlsplit(asset)
            external = (
                parsed.scheme == "https"
                and bool(parsed.hostname)
                and not parsed.username
                and not any(ch.isspace() or ord(ch) < 32 for ch in asset)
            )
            if not local and not external:
                raise ValueError(
                    "Ресурс должен быть HTTPS-ссылкой или находиться в /assets/"
                )
        return self


class VarietyInput(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    name: str = Field(min_length=1, max_length=200)
    color: str = Field(min_length=1, max_length=100)
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    description: str = ""
    photo_url: str | None = None
    active: bool = True
    name_ru: str | None = Field(
        default=None, alias="nameRu", min_length=1, max_length=200
    )
    original_name: str | None = Field(
        default=None, alias="originalName", max_length=200
    )
    visual_profile_id: str | None = Field(
        default=None, alias="visualProfileId", max_length=80
    )
    visual_profile: VisualProfile | None = Field(default=None, alias="visualProfile")
    shade: str | None = Field(default=None, max_length=100)
    flower_form: str | None = Field(default=None, max_length=100)
    fragrance_intensity: str | None = Field(default=None, max_length=30)
    fragrance_description: str | None = None
    bud_diameter_min_cm: Decimal | None = Field(
        default=None, gt=0, le=9999.99, decimal_places=2
    )
    bud_diameter_max_cm: Decimal | None = Field(
        default=None, gt=0, le=9999.99, decimal_places=2
    )
    bloom_diameter_min_cm: Decimal | None = Field(
        default=None, gt=0, le=9999.99, decimal_places=2
    )
    bloom_diameter_max_cm: Decimal | None = Field(
        default=None, gt=0, le=9999.99, decimal_places=2
    )
    stem_length_min_cm: Decimal | None = Field(
        default=None, gt=0, le=9999.99, decimal_places=2
    )
    stem_length_max_cm: Decimal | None = Field(
        default=None, gt=0, le=9999.99, decimal_places=2
    )

    @model_validator(mode="after")
    def profile_id_matches(self):
        if (
            self.visual_profile is not None
            and self.visual_profile_id != self.visual_profile.id
        ):
            raise ValueError("Идентификатор профиля не совпадает с профилем")
        if self.visual_profile_id and self.visual_profile is None:
            raise ValueError("Для идентификатора необходим профиль")
        for prefix in ("bud_diameter", "bloom_diameter", "stem_length"):
            min_v = getattr(self, f"{prefix}_min_cm")
            max_v = getattr(self, f"{prefix}_max_cm")
            if (min_v is None) != (max_v is None):
                raise ValueError("Укажите минимальное и максимальное значение")
            if min_v is not None and max_v is not None and max_v < min_v:
                raise ValueError(
                    "Максимальное значение не может быть меньше минимального"
                )
        return self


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
    active: bool = True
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
    name: str | None = None
    kind: Literal["RIBBON", "FILM", "PAPER", "OTHER"] | None = None
    color: str | None = None
    unit: str | None = None
    kind_id: int | None = None
    color_id: int | None = None
    unit_id: int | None = None
    active: bool | None = None
    sale_price: Decimal | None = Field(default=None, ge=0)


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
    active: bool = True
    unit_id: int | None = None
    kind: Literal["RIBBON", "FILM", "PAPER", "OTHER"] | None = None
    kind_id: int | None = None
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
