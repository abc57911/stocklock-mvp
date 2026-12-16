"""Bearer Token 身份驗證與賣家／買家角色權限檢查。"""

import hmac
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.errors import AuthError, ForbiddenError

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    """當前已驗證之使用者身份。"""

    id: str
    role: Literal["seller", "buyer"]


def _match_token(token: str, token_map: dict[str, str]) -> str | None:
    """使用常數時間比對尋找對應的使用者 ID。"""
    matched_user_id: str | None = None
    for expected_token, user_id in token_map.items():
        if hmac.compare_digest(token, expected_token):
            matched_user_id = user_id
    return matched_user_id


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> CurrentUser:
    """驗證 Authorization: Bearer <token> 並解析角色。"""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AuthError("AUTH_MISSING_TOKEN", "缺少有效的 Bearer Token")

    settings: Settings = request.app.state.settings
    token = credentials.credentials

    seller_id = _match_token(token, settings.seller_token_map)
    if seller_id is not None:
        return CurrentUser(id=seller_id, role="seller")

    buyer_id = _match_token(token, settings.buyer_token_map)
    if buyer_id is not None:
        return CurrentUser(id=buyer_id, role="buyer")

    raise AuthError("AUTH_INVALID_TOKEN", "無效的存取權杖")


def require_seller(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """限定賣家角色存取。"""
    if user.role != "seller":
        raise ForbiddenError("FORBIDDEN_ROLE", "此操作僅限賣家執行")
    return user


def require_buyer(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """限定買家角色存取。"""
    if user.role != "buyer":
        raise ForbiddenError("FORBIDDEN_ROLE", "此操作僅限買家執行")
    return user
