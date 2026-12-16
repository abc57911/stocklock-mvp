"""建立本機展示用開團商品測試資料（冪等寫入，無真實個資）。"""

from sqlalchemy import select

from app.config import load_settings
from app.database import Base, create_db_engine, create_session_factory
from app.models import Item

SAMPLE_ITEMS = [
    {
        "seller_id": "seller_1",
        "name": "京都宇治抹茶夾心餅乾禮盒（限量 5 盒）",
        "price_cents": 68000,
        "total_stock": 5,
        "reservation_ttl_seconds": 900,
    },
    {
        "seller_id": "seller_1",
        "name": "手工焦糖布丁禮盒（限量 10 盒）",
        "price_cents": 45000,
        "total_stock": 10,
        "reservation_ttl_seconds": 900,
    },
    {
        "seller_id": "seller_1",
        "name": "限時測試商品（TTL 5 秒，限量 2 件）",
        "price_cents": 19900,
        "total_stock": 2,
        "reservation_ttl_seconds": 5,
    },
]


def seed() -> None:
    settings = load_settings()
    engine = create_db_engine(
        database_url=settings.database_url,
        busy_timeout_ms=settings.sqlite_busy_timeout_ms,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = create_session_factory(engine)

    inserted = 0
    with session_factory() as db:
        for data in SAMPLE_ITEMS:
            existing = db.scalar(
                select(Item).where(
                    Item.seller_id == data["seller_id"],
                    Item.name == data["name"],
                )
            )
            if existing is not None:
                continue
            item = Item(
                seller_id=data["seller_id"],
                name=data["name"],
                price_cents=data["price_cents"],
                total_stock=data["total_stock"],
                available_stock=data["total_stock"],
                reservation_ttl_seconds=data["reservation_ttl_seconds"],
            )
            db.add(item)
            inserted += 1
        db.commit()

    engine.dispose()
    print(f"Seed 完成：新增 {inserted} 筆範例商品（資料庫：{settings.database_url}）")


if __name__ == "__main__":
    seed()
