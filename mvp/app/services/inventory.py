"""庫存原子扣減、逾時自動釋放、冪等重播與保留單狀態機服務。"""

from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.auth import CurrentUser
from app.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.models import Item, Reservation, ReservationStatus, utcnow
from app.schemas import ItemCreate, ReservationCreate


def expire_overdue_reservations(
    db: Session,
    item_id: int | None = None,
    now: datetime | None = None,
) -> int:
    """將已逾時的 RESERVED 保留單轉為 EXPIRED 並歸還對應商品可用庫存。

    此函式不主動 commit，交由呼叫端控制交易邊界，確保與後續扣庫存在同一交易內原子執行。
    """
    current_time = now or utcnow()
    query = select(Reservation).where(
        Reservation.status == ReservationStatus.RESERVED,
        Reservation.expires_at <= current_time,
    )
    if item_id is not None:
        query = query.where(Reservation.item_id == item_id)

    overdue_list = list(db.scalars(query).all())
    if not overdue_list:
        return 0

    restore_by_item: dict[int, int] = defaultdict(int)
    overdue_ids: list[int] = []
    for res in overdue_list:
        overdue_ids.append(res.id)
        restore_by_item[res.item_id] += res.quantity

    db.execute(
        update(Reservation)
        .where(
            Reservation.id.in_(overdue_ids),
            Reservation.status == ReservationStatus.RESERVED,
        )
        .values(status=ReservationStatus.EXPIRED, updated_at=current_time)
    )

    for target_item_id, qty in restore_by_item.items():
        db.execute(
            update(Item)
            .where(Item.id == target_item_id)
            .values(available_stock=Item.available_stock + qty)
        )

    return len(overdue_ids)


def create_item(
    db: Session,
    seller_id: str,
    payload: ItemCreate,
    default_ttl_seconds: int = 900,
) -> Item:
    """賣家建立開團商品與初始庫存。"""
    ttl = (
        payload.reservation_ttl_seconds
        if payload.reservation_ttl_seconds is not None
        else default_ttl_seconds
    )
    item = Item(
        seller_id=seller_id,
        name=payload.name,
        price_cents=payload.price_cents,
        total_stock=payload.total_stock,
        available_stock=payload.total_stock,
        reservation_ttl_seconds=ttl,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_items(db: Session) -> list[Item]:
    """查詢所有開團商品前先釋放逾時保留單，確保回傳即時可用庫存。"""
    if expire_overdue_reservations(db) > 0:
        db.commit()
    return list(db.scalars(select(Item).order_by(Item.id.asc())).all())


def get_item(db: Session, item_id: int) -> Item:
    """查詢單一開團商品與即時庫存。"""
    if expire_overdue_reservations(db, item_id=item_id) > 0:
        db.commit()
    item = db.get(Item, item_id)
    if item is None:
        raise NotFoundError("ITEM_NOT_FOUND", "找不到指定的開團商品")
    return item


def _validate_idempotency_key(raw_key: str | None) -> str:
    if raw_key is None or not raw_key.strip():
        raise BadRequestError(
            "MISSING_IDEMPOTENCY_KEY",
            "建立保留單必須提供非空的 Idempotency-Key 標頭",
        )
    cleaned = raw_key.strip()
    if len(cleaned) > 128:
        raise BadRequestError(
            "INVALID_IDEMPOTENCY_KEY",
            "Idempotency-Key 長度不得超過 128 字元",
        )
    return cleaned


def _find_existing_reservation(
    db: Session, buyer_id: str, idempotency_key: str
) -> Reservation | None:
    return db.scalar(
        select(Reservation).where(
            Reservation.buyer_id == buyer_id,
            Reservation.idempotency_key == idempotency_key,
        )
    )


def create_reservation(
    db: Session,
    buyer_id: str,
    payload: ReservationCreate,
    idempotency_key: str | None,
) -> tuple[Reservation, bool]:
    """建立限時庫存保留單，支援冪等重播、逾時釋放與併發防超賣。

    回傳 (reservation, created)：
    - created=True  -> 新建保留單（HTTP 201）
    - created=False -> 冪等重播既有保留單（HTTP 200）
    """
    cleaned_key = _validate_idempotency_key(idempotency_key)
    now = utcnow()

    existing = _find_existing_reservation(db, buyer_id, cleaned_key)
    if existing is not None:
        if existing.item_id != payload.item_id or existing.quantity != payload.quantity:
            raise ConflictError(
                "IDEMPOTENCY_CONFLICT",
                "相同的 Idempotency-Key 已用於不同商品或數量",
            )
        if expire_overdue_reservations(db, item_id=existing.item_id, now=now) > 0:
            db.commit()
            db.refresh(existing)
        return existing, False

    item = db.get(Item, payload.item_id)
    if item is None:
        raise NotFoundError("ITEM_NOT_FOUND", "找不到指定的開團商品")

    # 同一交易內先釋放該商品已逾時的保留單，再原子扣減可用庫存
    expired_count = expire_overdue_reservations(db, item_id=item.id, now=now)

    deduct_result = db.execute(
        update(Item)
        .where(Item.id == item.id, Item.available_stock >= payload.quantity)
        .values(available_stock=Item.available_stock - payload.quantity)
    )
    if deduct_result.rowcount == 0:
        if expired_count > 0:
            db.commit()
        else:
            db.rollback()
        raise ConflictError("INSUFFICIENT_STOCK", "商品可用庫存不足")

    reservation = Reservation(
        item_id=item.id,
        buyer_id=buyer_id,
        quantity=payload.quantity,
        status=ReservationStatus.RESERVED,
        idempotency_key=cleaned_key,
        expires_at=now + timedelta(seconds=item.reservation_ttl_seconds),
        created_at=now,
        updated_at=now,
    )
    db.add(reservation)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raced = _find_existing_reservation(db, buyer_id, cleaned_key)
        if raced is not None:
            if raced.item_id != payload.item_id or raced.quantity != payload.quantity:
                raise ConflictError(
                    "IDEMPOTENCY_CONFLICT",
                    "相同的 Idempotency-Key 已用於不同商品或數量",
                )
            return raced, False
        raise

    db.refresh(reservation)
    return reservation, True


def get_reservation(
    db: Session,
    reservation_id: int,
    current_user: CurrentUser,
) -> Reservation:
    """查詢保留單狀態；僅允許買家本人或該商品賣家存取。"""
    reservation = db.scalar(
        select(Reservation)
        .options(selectinload(Reservation.item))
        .where(Reservation.id == reservation_id)
    )
    if reservation is None:
        raise NotFoundError("RESERVATION_NOT_FOUND", "找不到指定的保留單")

    if current_user.role == "buyer" and reservation.buyer_id != current_user.id:
        raise ForbiddenError("FORBIDDEN_RESOURCE", "無權限檢視其他買家的保留單")
    if current_user.role == "seller" and reservation.item.seller_id != current_user.id:
        raise ForbiddenError("FORBIDDEN_RESOURCE", "無權限檢視非本人開團商品的保留單")

    if expire_overdue_reservations(db, item_id=reservation.item_id) > 0:
        db.commit()
        db.refresh(reservation)

    return reservation


def confirm_reservation(
    db: Session,
    reservation_id: int,
    buyer_id: str,
) -> Reservation:
    """買家模擬確認付款，將有效保留單轉為 CONFIRMED。"""
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotFoundError("RESERVATION_NOT_FOUND", "找不到指定的保留單")

    if reservation.buyer_id != buyer_id:
        raise ForbiddenError("FORBIDDEN_RESOURCE", "無權限確認其他買家的保留單")

    now = utcnow()
    if expire_overdue_reservations(db, item_id=reservation.item_id, now=now) > 0:
        db.commit()
        db.refresh(reservation)

    if reservation.status == ReservationStatus.EXPIRED:
        raise ConflictError("RESERVATION_EXPIRED", "保留單已逾時失效，無法確認付款")
    if reservation.status != ReservationStatus.RESERVED:
        raise ConflictError(
            "RESERVATION_INVALID_STATE",
            f"保留單目前狀態為 {reservation.status.value}，無法確認付款",
        )

    result = db.execute(
        update(Reservation)
        .where(
            Reservation.id == reservation.id,
            Reservation.status == ReservationStatus.RESERVED,
        )
        .values(status=ReservationStatus.CONFIRMED, updated_at=now)
    )
    if result.rowcount == 0:
        db.rollback()
        raise ConflictError("RESERVATION_INVALID_STATE", "保留單狀態已變更，無法確認付款")

    db.commit()
    db.refresh(reservation)
    return reservation


def cancel_reservation(
    db: Session,
    reservation_id: int,
    buyer_id: str,
) -> Reservation:
    """買家取消保留單，轉為 CANCELLED 並立即歸還庫存。"""
    reservation = db.get(Reservation, reservation_id)
    if reservation is None:
        raise NotFoundError("RESERVATION_NOT_FOUND", "找不到指定的保留單")

    if reservation.buyer_id != buyer_id:
        raise ForbiddenError("FORBIDDEN_RESOURCE", "無權限取消其他買家的保留單")

    now = utcnow()
    if expire_overdue_reservations(db, item_id=reservation.item_id, now=now) > 0:
        db.commit()
        db.refresh(reservation)

    if reservation.status != ReservationStatus.RESERVED:
        raise ConflictError(
            "RESERVATION_INVALID_STATE",
            f"保留單目前狀態為 {reservation.status.value}，無法取消",
        )

    result = db.execute(
        update(Reservation)
        .where(
            Reservation.id == reservation.id,
            Reservation.status == ReservationStatus.RESERVED,
        )
        .values(status=ReservationStatus.CANCELLED, updated_at=now)
    )
    if result.rowcount == 0:
        db.rollback()
        raise ConflictError("RESERVATION_INVALID_STATE", "保留單狀態已變更，無法取消")

    db.execute(
        update(Item)
        .where(Item.id == reservation.item_id)
        .values(available_stock=Item.available_stock + reservation.quantity)
    )

    db.commit()
    db.refresh(reservation)
    return reservation
