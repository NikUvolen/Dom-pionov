from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(20), default="BUYER")
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Variety(Base):
    __tablename__ = "flower_varieties"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    name_ru: Mapped[str | None] = mapped_column(String(200))
    original_name: Mapped[str | None] = mapped_column(String(200))
    visual_profile_id: Mapped[str | None] = mapped_column(String(80))
    visual_profile: Mapped[dict | None] = mapped_column(JSON)
    color: Mapped[str] = mapped_column(String(100))
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    description: Mapped[str] = mapped_column(Text, default="")
    photo_url: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    shade: Mapped[str | None] = mapped_column(String(100))
    flower_form: Mapped[str | None] = mapped_column(String(100))
    fragrance_intensity: Mapped[str | None] = mapped_column(String(30))
    fragrance_description: Mapped[str | None] = mapped_column(Text)
    bud_diameter_min_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    bud_diameter_max_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    bloom_diameter_min_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    bloom_diameter_max_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    stem_length_min_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    stem_length_max_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    __table_args__ = (
        CheckConstraint("price >= 0"),
        CheckConstraint(
            "bud_diameter_min_cm BETWEEN 0.01 AND 9999.99"
            " AND bud_diameter_max_cm BETWEEN 0.01 AND 9999.99"
            " AND bud_diameter_max_cm >= bud_diameter_min_cm",
            name="ck_varieties_bud_diameter_range",
        ),
        CheckConstraint(
            "bloom_diameter_min_cm BETWEEN 0.01 AND 9999.99"
            " AND bloom_diameter_max_cm BETWEEN 0.01 AND 9999.99"
            " AND bloom_diameter_max_cm >= bloom_diameter_min_cm",
            name="ck_varieties_bloom_diameter_range",
        ),
        CheckConstraint(
            "stem_length_min_cm BETWEEN 0.01 AND 9999.99"
            " AND stem_length_max_cm BETWEEN 0.01 AND 9999.99"
            " AND stem_length_max_cm >= stem_length_min_cm",
            name="ck_varieties_stem_length_range",
        ),
    )


class Plot(Base):
    __tablename__ = "plots"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    note: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class Bush(Base):
    __tablename__ = "bushes"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    plot_id: Mapped[int] = mapped_column(ForeignKey("plots.id"))
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class CutBatch(Base):
    __tablename__ = "cut_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    variety_id: Mapped[int] = mapped_column(
        ForeignKey("flower_varieties.id"), index=True
    )
    plot_id: Mapped[int | None] = mapped_column(ForeignKey("plots.id"))
    bush_id: Mapped[int | None] = mapped_column(ForeignKey("bushes.id"))
    stage: Mapped[str] = mapped_column(String(10))
    cut_date: Mapped[date] = mapped_column(Date)
    stock: Mapped[int] = mapped_column(Integer)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        CheckConstraint("stock >= 0 AND reserved >= 0 AND reserved <= stock"),
    )


class HarvestForecast(Base):
    __tablename__ = "harvest_forecasts"
    id: Mapped[int] = mapped_column(primary_key=True)
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    plot_id: Mapped[int | None] = mapped_column(ForeignKey("plots.id"))
    stage: Mapped[str] = mapped_column(String(10))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    quantity: Mapped[int] = mapped_column(Integer)
    reserved: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (
        CheckConstraint("quantity >= 0 AND reserved >= 0 AND reserved <= quantity"),
        CheckConstraint("end_date >= start_date"),
    )


def _dictionary_name_index(table_name, name):
    return Index(
        f"uq_{table_name}_normalized_name",
        func.lower(
            func.regexp_replace(name.collate("pg_c_utf8"), "[[:space:]]+", "", "g")
        ),
        unique=True,
    ).ddl_if(dialect="postgresql")


class ColorGroup(Base):
    __tablename__ = "color_groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    __table_args__ = (
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_color_groups_name").ddl_if(
            dialect="postgresql"
        ),
        _dictionary_name_index(__tablename__, name),
    )


class Color(Base):
    __tablename__ = "colors"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("color_groups.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    hex_code: Mapped[str] = mapped_column(String(7))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    __table_args__ = (
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_colors_name").ddl_if(
            dialect="postgresql"
        ),
        CheckConstraint(
            "hex_code ~ '^#[0-9A-F]{6}$'", name="ck_colors_hex_code"
        ).ddl_if(dialect="postgresql"),
        _dictionary_name_index(__tablename__, name),
    )


class MaterialKind(Base):
    __tablename__ = "material_kinds"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    __table_args__ = (
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_material_kinds_name").ddl_if(
            dialect="postgresql"
        ),
        _dictionary_name_index(__tablename__, name),
    )


class MeasurementUnit(Base):
    __tablename__ = "measurement_units"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    symbol: Mapped[str] = mapped_column(String(20))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    __table_args__ = (
        CheckConstraint(
            "name ~ '[^[:space:]]'", name="ck_measurement_units_name"
        ).ddl_if(dialect="postgresql"),
        _dictionary_name_index(__tablename__, name),
    )


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(30))
    color: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(20))
    kind_id: Mapped[int | None] = mapped_column(
        ForeignKey("material_kinds.id"), index=True
    )
    color_id: Mapped[int | None] = mapped_column(ForeignKey("colors.id"), index=True)
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("measurement_units.id"), index=True
    )
    legacy_norm_allowed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    sale_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0)
    stock: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0)
    reserved: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (
        CheckConstraint("stock >= 0 AND reserved >= 0 AND reserved <= stock"),
    )


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    request_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), default="NEW", index=True)
    resource_status: Mapped[str] = mapped_column(String(30), default="ALLOCATED")
    preordered: Mapped[bool | None]
    channel: Mapped[str] = mapped_column(String(20), default="WEB")
    fulfillment: Mapped[str] = mapped_column(String(20))
    desired_date: Mapped[date] = mapped_column(Date)
    address: Mapped[str | None] = mapped_column(Text)
    recipient_name: Mapped[str | None] = mapped_column(String(200))
    recipient_phone: Mapped[str | None] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)
    flower_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    goods_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    prepayment_required: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("customer_id", "idempotency_key"),)


class OrderItem(Base):
    __tablename__ = "order_items"
    decoration_total: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))
    packaging_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"))
    ribbon_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"))


class OrderFlower(Base):
    __tablename__ = "order_item_flowers"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("order_items.id"), index=True)
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    stage: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    __table_args__ = (CheckConstraint("quantity > 0"),)


class FlowerReservation(Base):
    __tablename__ = "flower_reservations"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    flower_id: Mapped[int] = mapped_column(ForeignKey("order_item_flowers.id"))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("cut_batches.id"))
    forecast_id: Mapped[int | None] = mapped_column(ForeignKey("harvest_forecasts.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (
        CheckConstraint("quantity > 0"),
        CheckConstraint("(batch_id IS NULL) != (forecast_id IS NULL)"),
    )


class MaterialReservation(Base):
    __tablename__ = "material_reservations"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("order_items.id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Movement(Base):
    __tablename__ = "inventory_movements"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("cut_batches.id"))
    material_id: Mapped[int | None] = mapped_column(ForeignKey("materials.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    method: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(20), default="PAYMENT")
    reason: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("order_id", "idempotency_key"),
        CheckConstraint("amount > 0"),
    )


class OrderHistory(Base):
    __tablename__ = "order_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    status: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class BouquetTemplate(Base):
    __tablename__ = "bouquet_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    photo_url: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class BouquetTemplateFlower(Base):
    __tablename__ = "bouquet_template_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("bouquet_templates.id"))
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    stage: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[int] = mapped_column(Integer)
    __table_args__ = (CheckConstraint("quantity > 0"),)


class MaterialNorm(Base):
    __tablename__ = "material_norms"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    kind_id: Mapped[int | None] = mapped_column(
        ForeignKey("material_kinds.id"), index=True
    )
    unit_id: Mapped[int | None] = mapped_column(
        ForeignKey("measurement_units.id"), index=True
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    min_stems: Mapped[int] = mapped_column(Integer)
    max_stems: Mapped[int | None] = mapped_column(Integer)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    increment_per_ten: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0)
    __table_args__ = (
        CheckConstraint("min_stems > 0 AND quantity >= 0 AND increment_per_ten >= 0"),
    )


class SeasonPlan(Base):
    __tablename__ = "season_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(Integer, unique=True)
    bush_count: Mapped[int] = mapped_column(Integer)
    per_bush: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), server_default="APPROVED")
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        CheckConstraint(
            "(status = 'DRAFT' AND approved_at IS NULL) OR "
            "(status = 'APPROVED' AND approved_at IS NOT NULL)",
            name="ck_season_plans_status",
        ),
        CheckConstraint("end_date >= start_date", name="ck_season_plans_date_range"),
    )


class SeasonPlanVariety(Base):
    __tablename__ = "season_plan_varieties"
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("season_plans.id"), primary_key=True
    )
    variety_id: Mapped[int] = mapped_column(
        ForeignKey("flower_varieties.id"), primary_key=True, index=True
    )
    bush_count: Mapped[int]
    opening_stems: Mapped[int]
    planned_cut_stems: Mapped[int]
    planned_sold_stems: Mapped[int]
    revenue_override: Mapped[Decimal | None] = mapped_column(Numeric(24, 2))
    __table_args__ = (
        CheckConstraint(
            "bush_count >= 0 AND opening_stems >= 0 AND planned_cut_stems >= 0 "
            "AND planned_sold_stems >= 0 AND revenue_override >= 0",
            name="ck_season_plan_varieties_nonnegative",
        ),
        CheckConstraint(
            "planned_sold_stems <= CAST(planned_cut_stems AS BIGINT) + opening_stems",
            name="ck_season_plan_varieties_sales_supply",
        ),
    )


class SeasonPlanVersion(Base):
    __tablename__ = "season_plan_versions"
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("season_plans.id"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    bush_count: Mapped[int]
    per_bush: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    planned_revenue: Mapped[Decimal] = mapped_column(Numeric(24, 2))
    variety_snapshot: Mapped[list[dict] | None] = mapped_column(JSON(none_as_null=True))
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("version > 0", name="ck_season_plan_versions_number"),
        CheckConstraint(
            "end_date >= start_date", name="ck_season_plan_versions_date_range"
        ),
        CheckConstraint(
            "json_typeof(variety_snapshot) = 'array'",
            name="ck_season_plan_versions_variety_snapshot",
        ).ddl_if(dialect="postgresql"),
    )


class OrderPhoto(Base):
    __tablename__ = "order_photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    path: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(String(100))


class Favorite(Base):
    __tablename__ = "favorites"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    variety_id: Mapped[int] = mapped_column(
        ForeignKey("flower_varieties.id"), primary_key=True
    )


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (CheckConstraint("rating >= 1 AND rating <= 5"),)


class Setting(Base):
    __tablename__ = "settings"
    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    prepayment_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=30)
    reservation_hours: Mapped[int] = mapped_column(Integer, default=24)
    preorders_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    plan_per_bush: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=5000)
    __table_args__ = (
        CheckConstraint("id = 1"),
        CheckConstraint("prepayment_percent >= 0 AND prepayment_percent <= 100"),
        CheckConstraint("reservation_hours > 0"),
        CheckConstraint("plan_per_bush >= 0"),
    )


class SalesReturn(Base):
    __tablename__ = "sales_returns"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    order_flower_id: Mapped[int] = mapped_column(ForeignKey("order_item_flowers.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        UniqueConstraint("order_id", "idempotency_key"),
        CheckConstraint("quantity > 0 AND amount >= 0"),
    )


class AuthAttempt(Base):
    __tablename__ = "auth_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class LoyaltyRule(Base):
    __tablename__ = "loyalty_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    threshold: Mapped[int] = mapped_column(Integer, unique=True)
    percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    __table_args__ = (
        CheckConstraint("threshold >= 0 AND percent >= 0 AND percent <= 100"),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), unique=True)
    preferences: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PasswordRecovery(Base):
    __tablename__ = "password_recoveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)


class OrderChange(Base):
    __tablename__ = "order_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    request_hash: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (UniqueConstraint("order_id", "idempotency_key"),)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    target_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    event: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
