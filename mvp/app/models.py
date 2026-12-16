"""ORM 資料模型：開團商品（Item）與限時保留單（Reservation）。"""

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.database import Base


def utcnow() -> datetime:
    """回傳帶 UTC 時區資訊的當前時間。"""
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """在 SQLite 中以統一 UTC naive 格式儲存，讀取時補回 timezone.utc。"""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class ReservationStatus(str, enum.Enum):
    """限時庫存保留單狀態機。"""

    RESERVED = "RESERVED"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class Item(Base):
    """開團商品與庫存主檔。"""

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("price_cents > 0", name="ck_items_price_positive"),
        CheckConstraint("total_stock > 0", name="ck_items_total_stock_positive"),
        CheckConstraint("available_stock >= 0", name="ck_items_available_non_negative"),
        CheckConstraint(
            "available_stock <= total_stock",
            name="ck_items_available_lte_total",
        ),
        CheckConstraint(
            "reservation_ttl_seconds > 0",
            name="ck_items_ttl_positive",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    total_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    available_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    reservation_ttl_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=900
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow
    )

    reservations: Mapped[list["Reservation"]] = relationship(
        "Reservation", back_populates="item"
    )


class Reservation(Base):
    """限時庫存保留單。"""

    __tablename__ = "reservations"
    __table_args__ = (
        UniqueConstraint(
            "buyer_id",
            "idempotency_key",
            name="uq_reservations_buyer_idempotency",
        ),
        CheckConstraint("quantity > 0", name="ck_reservations_quantity_positive"),
        Index(
            "ix_reservations_item_status_expires",
            "item_id",
            "status",
            "expires_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("items.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    buyer_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ReservationStatus] = mapped_column(
        SAEnum(ReservationStatus, native_enum=False, length=20),
        nullable=False,
        default=ReservationStatus.RESERVED,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        UTCDateTime, index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utcnow, onupdate=utcnow
    )

    item: Mapped[Item] = relationship("Item", back_populates="reservations")
