"""領域例外定義與全域安全錯誤處理。"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("stocklock.errors")


class AppError(Exception):
    """可安全對外回傳標準錯誤碼的領域例外。"""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class BadRequestError(AppError):
    def __init__(self, code: str = "BAD_REQUEST", message: str = "無效的請求") -> None:
        super().__init__(400, code, message)


class AuthError(AppError):
    def __init__(self, code: str = "UNAUTHORIZED", message: str = "身份驗證失敗") -> None:
        super().__init__(401, code, message)


class ForbiddenError(AppError):
    def __init__(self, code: str = "FORBIDDEN", message: str = "無權限執行此操作") -> None:
        super().__init__(403, code, message)


class NotFoundError(AppError):
    def __init__(self, code: str = "NOT_FOUND", message: str = "找不到指定資源") -> None:
        super().__init__(404, code, message)


class ConflictError(AppError):
    def __init__(self, code: str = "CONFLICT", message: str = "資源狀態衝突") -> None:
        super().__init__(409, code, message)


_HTTP_STATUS_CODES: dict[int, tuple[str, str]] = {
    400: ("BAD_REQUEST", "無效的請求"),
    401: ("UNAUTHORIZED", "身份驗證失敗"),
    403: ("FORBIDDEN", "無權限執行此操作"),
    404: ("NOT_FOUND", "找不到指定路徑或資源"),
    405: ("METHOD_NOT_ALLOWED", "不支援的 HTTP 方法"),
    409: ("CONFLICT", "資源狀態衝突"),
    422: ("VALIDATION_ERROR", "請求參數驗證失敗"),
}


def register_exception_handlers(app: FastAPI) -> None:
    """註冊全域例外處理器，避免對外暴露堆疊追蹤、SQL 或檔案路徑。"""

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_details: list[dict[str, Any]] = []
        for err in exc.errors():
            safe_details.append(
                {
                    "loc": [str(part) for part in err.get("loc", ())],
                    "msg": str(err.get("msg", "Invalid value")),
                    "type": str(err.get("type", "validation_error")),
                }
            )
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "請求參數驗證失敗",
                "details": safe_details,
            },
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code, default_message = _HTTP_STATUS_CODES.get(
            exc.status_code, ("HTTP_ERROR", "請求處理失敗")
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": code, "message": default_message},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error on %s %s: %s",
            request.method,
            request.url.path,
            exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_SERVER_ERROR",
                "message": "系統發生內部錯誤，請稍後再試",
            },
        )
