from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str | None] = mapped_column(String(256))
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("role IN ('BUYER','SELLER')"),)


class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(32), unique=True)


class Plot(Base):
    __tablename__ = "plots"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str] = mapped_column(String(20), default="#b23b5d")
    points: Mapped[list | None] = mapped_column(JSONB)


class FlowerVariety(Base):
    __tablename__ = "flower_varieties"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    color_group: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    photo_url: Mapped[str | None] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    priority: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    expected_on: Mapped[date | None] = mapped_column(Date)
    expected_buds: Mapped[int] = mapped_column(default=0, server_default="0")
    expected_open: Mapped[int] = mapped_column(default=0, server_default="0")
    __table_args__ = (
        CheckConstraint("unit_price >= 0"),
        CheckConstraint("expected_buds >= 0 AND expected_open >= 0"),
    )


class Bush(Base):
    __tablename__ = "bushes"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    plot_id: Mapped[int] = mapped_column(ForeignKey("plots.id"))
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    x_norm: Mapped[Decimal] = mapped_column(Numeric(7, 6))
    y_norm: Mapped[Decimal] = mapped_column(Numeric(7, 6))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    planted_year: Mapped[int | None] = mapped_column()
    cut_status: Mapped[str] = mapped_column(String(10), default="NONE")
    __table_args__ = (
        Index(
            "bush_spot",
            "x_norm",
            "y_norm",
            unique=True,
            postgresql_where=text("is_active"),
        ),
        CheckConstraint("planted_year BETWEEN 1800 AND 9999"),
        CheckConstraint("x_norm BETWEEN 0 AND 1 AND y_norm BETWEEN 0 AND 1"),
        CheckConstraint("cut_status IN ('NONE','PARTIAL','DONE')"),
    )


class CutBatch(Base):
    __tablename__ = "cut_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    variety_id: Mapped[int] = mapped_column(
        ForeignKey("flower_varieties.id"), index=True
    )
    bush_id: Mapped[int | None] = mapped_column(ForeignKey("bushes.id"))
    stage: Mapped[str] = mapped_column(String(10))
    cut_date: Mapped[date] = mapped_column(Date)
    initial_qty: Mapped[int] = mapped_column(Integer)
    stock: Mapped[int] = mapped_column(Integer)
    expires_on: Mapped[date | None] = mapped_column(Date)
    priority: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (
        CheckConstraint("stage IN ('BUD','OPEN')"),
        CheckConstraint("initial_qty > 0 AND stock >= 0 AND stock <= initial_qty"),
    )


class FlowerWriteOff(Base):
    __tablename__ = "flower_write_offs"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("cut_batches.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    write_off_date: Mapped[date] = mapped_column(Date)
    __table_args__ = (CheckConstraint("quantity > 0"),)


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(100))
    color: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(30))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    stock: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    per_bouquet: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), default=1, server_default="1"
    )
    category: Mapped[str | None] = mapped_column(String(20))
    min_stock: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), default=0, server_default="0"
    )
    __table_args__ = (
        CheckConstraint("unit_price >= 0 AND stock >= 0"),
        CheckConstraint("per_bouquet > 0"),
    )


class MaterialMovement(Base):
    __tablename__ = "material_movements"
    id: Mapped[int] = mapped_column(primary_key=True)
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    operation_kind: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    moved_on: Mapped[date] = mapped_column(Date)
    comment: Mapped[str | None] = mapped_column(Text)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    __table_args__ = (
        CheckConstraint("quantity > 0"),
        CheckConstraint("purchase_price >= 0"),
        CheckConstraint("operation_kind IN ('IN','OUT')"),
    )


class BouquetTemplate(Base):
    __tablename__ = "bouquet_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    photo_url: Mapped[str | None] = mapped_column(Text)
    published: Mapped[bool] = mapped_column(Boolean, default=False)


class BouquetTemplateFlower(Base):
    __tablename__ = "bouquet_template_flowers"
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("bouquet_templates.id", ondelete="CASCADE")
    )
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    stage: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        CheckConstraint("stage IN ('BUD','OPEN') AND quantity > 0"),
        UniqueConstraint("template_id", "variety_id", "stage"),
    )


class BouquetTemplateMaterial(Base):
    __tablename__ = "bouquet_template_materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("bouquet_templates.id", ondelete="CASCADE")
    )
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    __table_args__ = (
        CheckConstraint("quantity > 0"),
        UniqueConstraint("template_id", "material_id"),
    )


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    status: Mapped[str] = mapped_column(String(30), index=True)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0, server_default="0"
    )
    is_preorder: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str] = mapped_column(String(30))
    fulfillment: Mapped[str] = mapped_column(String(20))
    desired_date: Mapped[date] = mapped_column(Date)
    recipient_name: Mapped[str | None] = mapped_column(String(200))
    recipient_phone: Mapped[str | None] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    photo_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint(
            "discount_percent BETWEEN 0 AND 100 AND discount_amount >= 0 AND total >= 0 AND paid_amount >= 0"
        ),
        CheckConstraint(
            "status IN ('CREATED','CONFIRMED','ASSEMBLING','ASSEMBLED','DELIVERY_PENDING','COMPLETED','CANCELLED')"
        ),
        CheckConstraint("fulfillment IN ('PICKUP','TAXI')"),
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(30))
    template_id: Mapped[int | None] = mapped_column(ForeignKey("bouquet_templates.id"))
    title_snapshot: Mapped[str] = mapped_column(String(200))


class OrderItemFlower(Base):
    __tablename__ = "order_item_flowers"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("order_items.id", ondelete="CASCADE")
    )
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    stage: Mapped[str] = mapped_column(String(10))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    __table_args__ = (
        CheckConstraint(
            "stage IN ('BUD','OPEN') AND quantity > 0 AND unit_price_snapshot >= 0"
        ),
    )


class OrderItemMaterial(Base):
    __tablename__ = "order_item_materials"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("order_items.id", ondelete="CASCADE")
    )
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    __table_args__ = (CheckConstraint("quantity > 0 AND unit_price_snapshot >= 0"),)


class LoyaltyRule(Base):
    __tablename__ = "loyalty_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    min_orders: Mapped[int] = mapped_column(Integer, unique=True)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    __table_args__ = (
        CheckConstraint("min_orders >= 0 AND discount_percent BETWEEN 0 AND 100"),
    )


class SeasonPlan(Base):
    __tablename__ = "season_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(Integer, unique=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    planned_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    __table_args__ = (
        CheckConstraint("start_date <= end_date AND planned_revenue >= 0"),
    )


class PlanLine(Base):
    __tablename__ = "plan_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("season_plans.id", ondelete="CASCADE")
    )
    variety_id: Mapped[int] = mapped_column(ForeignKey("flower_varieties.id"))
    quantity: Mapped[int] = mapped_column()
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    __table_args__ = (
        UniqueConstraint("plan_id", "variety_id"),
        CheckConstraint("quantity>0 and unit_price>=0"),
    )


class PlanVersion(Base):
    __tablename__ = "plan_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    planned_revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    lines: Mapped[list] = mapped_column(JSONB, default=list)


class Operation(Base):
    __tablename__ = "operations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("user_id", "token"),)
