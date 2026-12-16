"""限時庫存保留單路由（/api/v1/reservations）。"""

from fastapi import APIRouter, Depends, Header, Path, Response, status
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user, require_buyer
from app.database import get_db
from app.schemas import ReservationCreate, ReservationResponse
from app.services import inventory

router = APIRouter(prefix="/api/v1/reservations", tags=["reservations"])


@router.post(
    "",
    response_model=ReservationResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": ReservationResponse, "description": "冪等重播既有保留單"},
        201: {"model": ReservationResponse, "description": "成功建立限時保留單"},
    },
    summary="買家建立限時庫存保留單（支援 Idempotency-Key）",
)
def create_reservation_endpoint(
    payload: ReservationCreate,
    response: Response,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        description="冪等鍵（防止重複點擊導致重複扣庫存）",
    ),
    buyer: CurrentUser = Depends(require_buyer),
    db: Session = Depends(get_db),
) -> ReservationResponse:
    reservation, created = inventory.create_reservation(
        db=db,
        buyer_id=buyer.id,
        payload=payload,
        idempotency_key=idempotency_key,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return ReservationResponse.model_validate(reservation)


@router.get(
    "/{reservation_id}",
    response_model=ReservationResponse,
    summary="查詢保留單狀態（限買家本人或商品賣家）",
)
def get_reservation_endpoint(
    reservation_id: int = Path(..., gt=0, description="保留單 ID"),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReservationResponse:
    reservation = inventory.get_reservation(
        db=db,
        reservation_id=reservation_id,
        current_user=current_user,
    )
    return ReservationResponse.model_validate(reservation)


@router.post(
    "/{reservation_id}/confirm",
    response_model=ReservationResponse,
    summary="買家確認付款（模擬金流完成，轉為 CONFIRMED）",
)
def confirm_reservation_endpoint(
    reservation_id: int = Path(..., gt=0, description="保留單 ID"),
    buyer: CurrentUser = Depends(require_buyer),
    db: Session = Depends(get_db),
) -> ReservationResponse:
    reservation = inventory.confirm_reservation(
        db=db,
        reservation_id=reservation_id,
        buyer_id=buyer.id,
    )
    return ReservationResponse.model_validate(reservation)


@router.post(
    "/{reservation_id}/cancel",
    response_model=ReservationResponse,
    summary="買家取消保留單並立即歸還庫存",
)
def cancel_reservation_endpoint(
    reservation_id: int = Path(..., gt=0, description="保留單 ID"),
    buyer: CurrentUser = Depends(require_buyer),
    db: Session = Depends(get_db),
) -> ReservationResponse:
    reservation = inventory.cancel_reservation(
        db=db,
        reservation_id=reservation_id,
        buyer_id=buyer.id,
    )
    return ReservationResponse.model_validate(reservation)
