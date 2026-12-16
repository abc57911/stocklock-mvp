"""開團商品路由（/api/v1/items）。"""

from fastapi import APIRouter, Depends, Path, Request, status
from sqlalchemy.orm import Session

from app.auth import CurrentUser, require_seller
from app.database import get_db
from app.schemas import ItemCreate, ItemResponse
from app.services import inventory

router = APIRouter(prefix="/api/v1/items", tags=["items"])


@router.post(
    "",
    response_model=ItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="賣家建立開團商品與初始庫存",
)
def create_item_endpoint(
    payload: ItemCreate,
    request: Request,
    seller: CurrentUser = Depends(require_seller),
    db: Session = Depends(get_db),
) -> ItemResponse:
    default_ttl = request.app.state.settings.default_reservation_ttl_seconds
    item = inventory.create_item(
        db=db,
        seller_id=seller.id,
        payload=payload,
        default_ttl_seconds=default_ttl,
    )
    return ItemResponse.model_validate(item)


@router.get(
    "",
    response_model=list[ItemResponse],
    summary="查詢開團商品列表與即時可用庫存",
)
def list_items_endpoint(db: Session = Depends(get_db)) -> list[ItemResponse]:
    items = inventory.list_items(db)
    return [ItemResponse.model_validate(item) for item in items]


@router.get(
    "/{item_id}",
    response_model=ItemResponse,
    summary="查詢單一開團商品與即時可用庫存",
)
def get_item_endpoint(
    item_id: int = Path(..., gt=0, description="商品 ID"),
    db: Session = Depends(get_db),
) -> ItemResponse:
    item = inventory.get_item(db, item_id)
    return ItemResponse.model_validate(item)
