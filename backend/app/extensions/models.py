from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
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
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db import Base
from backend.app.models import Order, User, Variety


class LegacySale(Base):
    __tablename__ = "legacy_sales"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(200))
    source_id: Mapped[str] = mapped_column(String(200))
    variety: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer)
    sold_on: Mapped[date | None] = mapped_column(Date)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    variety_id: Mapped[int | None] = mapped_column(
        ForeignKey(Variety.id, name="fk_legacy_sales_variety_id")
    )
    linked_order_id: Mapped[int | None] = mapped_column(
        ForeignKey(Order.id, name="fk_legacy_sales_linked_order_id"), index=True
    )
    revenue_basis: Mapped[str] = mapped_column(String(12), server_default="UNKNOWN")
    __table_args__ = (
        UniqueConstraint("source", "source_id"),
        CheckConstraint(
            "revenue_basis IN ('UNKNOWN', 'FLOWERS_ONLY', 'TOTAL')",
            name="ck_legacy_sales_revenue_basis",
        ),
        Index("ix_legacy_sales_sold_on", "sold_on"),
        Index("ix_legacy_sales_variety_id_sold_on", "variety_id", "sold_on"),
    )


class HistoricalSeason(Base):
    __tablename__ = "historical_seasons"
    year: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    __table_args__ = (
        CheckConstraint("year BETWEEN 1 AND 9999", name="ck_historical_seasons_year"),
        CheckConstraint("start_date <= end_date", name="ck_historical_seasons_dates"),
    )


class HistoricalSeasonCoverage(Base):
    __tablename__ = "historical_season_coverage"
    season_year: Mapped[int] = mapped_column(
        ForeignKey(HistoricalSeason.year), primary_key=True
    )
    metric: Mapped[str] = mapped_column(String(16), primary_key=True)
    confirmed_by: Mapped[int] = mapped_column(ForeignKey(User.id))
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    __table_args__ = (
        CheckConstraint(
            "metric IN ('SOLD_STEMS', 'FLOWER_REVENUE', 'CUT_STEMS')",
            name="ck_historical_season_coverage_metric",
        ),
    )


class Outbox(Base):
    __tablename__ = "notification_outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(String(200), unique=True)
    recipient: Mapped[str] = mapped_column(String(40))
    text: Mapped[str] = mapped_column(Text)
    request_contact: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_token: Mapped[str | None] = mapped_column(String(36))
    telegram_message_id: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TelegramVerification(Base):
    __tablename__ = "telegram_verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    chat_id: Mapped[str | None] = mapped_column(String(40), index=True)
    consumed: Mapped[bool] = mapped_column(default=False)


class TelegramLink(Base):
    __tablename__ = "telegram_links"
    notifications_enabled: Mapped[bool] = mapped_column(
        default=True, server_default="true"
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, unique=True)
    telegram_id: Mapped[str] = mapped_column(String(40), unique=True)
    chat_id: Mapped[str] = mapped_column(String(40), unique=True)


class TelegramUpdate(Base):
    __tablename__ = "telegram_updates"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TelegramDraft(Base):
    __tablename__ = "telegram_drafts"
    telegram_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    payload: Mapped[str] = mapped_column(Text)
    quoted_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReportRun(Base):
    __tablename__ = "report_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey(User.id, ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    payload: Mapped[dict] = mapped_column(JSON)
