"""Pydantic v2 請求與回應 Schema（強制 extra='forbid' 防止欄位注入）。"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import ReservationStatus


def _reject_bool(value: Any) -> Any:
    """拒絕布林值隱式轉換為整數（例如 quantity: true）。"""
    if isinstance(value, bool):
        raise ValueError("數值欄位不可為布林值")
    return value


class HealthResponse(BaseModel):
    status: str


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100, description="開團商品名稱")
    price_cents: int = Field(gt=0, le=100_000_000, description="單價（以分為單位）")
    total_stock: int = Field(gt=0, le=100_000, description="開團總庫存")
    reservation_ttl_seconds: int | None = Field(
        default=None,
        gt=0,
        le=86_400,
        description="保留單有效秒數（未提供則採系統預設 900 秒）",
    )

    @field_validator("price_cents", "total_stock", "reservation_ttl_seconds", mode="before")
    @classmethod
    def _validate_int_fields(cls, value: Any) -> Any:
        return _reject_bool(value)


class ItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    seller_id: str
    name: str
    price_cents: int
    total_stock: int
    available_stock: int
    reservation_ttl_seconds: int
    created_at: datetime


class ReservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: int = Field(gt=0, description="目標開團商品 ID")
    quantity: int = Field(gt=0, le=100, description="欲保留商品數量（1～100）")

    @field_validator("item_id", "quantity", mode="before")
    @classmethod
    def _validate_int_fields(cls, value: Any) -> Any:
        return _reject_bool(value)


class ReservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    buyer_id: str
    quantity: int
    status: ReservationStatus
    idempotency_key: str
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
