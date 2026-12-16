"""應用程式設定與環境變數載入。"""

from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_token_map(raw: str) -> dict[str, str]:
    """將 'token1:user1,token2:user2' 格式解析為對應字典。"""
    mapping: dict[str, str] = {}
    for entry in raw.split(","):
        cleaned = entry.strip()
        if not cleaned or ":" not in cleaned:
            continue
        token, user_id = cleaned.split(":", 1)
        token = token.strip()
        user_id = user_id.strip()
        if token and user_id:
            mapping[token] = user_id
    return mapping


class Settings(BaseSettings):
    """由環境變數或 .env 載入設定，不於程式碼內寫死任何機密。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite:///./stocklock.db"
    seller_tokens: str = ""
    buyer_tokens: str = ""
    default_reservation_ttl_seconds: int = 900
    sqlite_busy_timeout_ms: int = 5000

    @property
    def seller_token_map(self) -> dict[str, str]:
        return _parse_token_map(self.seller_tokens)

    @property
    def buyer_token_map(self) -> dict[str, str]:
        return _parse_token_map(self.buyer_tokens)


def load_settings() -> Settings:
    """讀取當前環境設定。"""
    return Settings()
