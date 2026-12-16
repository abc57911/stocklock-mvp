"""SQLAlchemy 2.0 資料庫連線、SQLite WAL 與交易設定。"""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """ORM 模型基底類別。"""


def create_db_engine(database_url: str, busy_timeout_ms: int = 5000) -> Engine:
    """建立資料庫引擎；SQLite 自動啟用 WAL、busy_timeout 與 BEGIN IMMEDIATE。"""
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict = {"future": True}

    if is_sqlite:
        kwargs["connect_args"] = {
            "check_same_thread": False,
            "timeout": max(busy_timeout_ms / 1000.0, 1.0),
        }
        if database_url.endswith(":memory:") or ":memory:" in database_url:
            kwargs["poolclass"] = StaticPool
        else:
            kwargs["pool_size"] = 20
            kwargs["max_overflow"] = 30

    engine = create_engine(database_url, **kwargs)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
            # 關閉 pysqlite 隱式交易，交由 SQLAlchemy 於 begin 事件發出 BEGIN IMMEDIATE
            dbapi_connection.isolation_level = None
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA synchronous=NORMAL")
            finally:
                cursor.close()

        @event.listens_for(engine, "begin")
        def _begin_immediate(conn) -> None:
            # 在交易開始即取得保留寫鎖，避免 SQLite 讀鎖升級寫鎖時觸發即時 SQLITE_BUSY 死鎖
            conn.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """建立 Session Factory。"""
    return sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db(request: Request) -> Iterator[Session]:
    """FastAPI Dependency：為每次請求提供獨立 Session，異常時自動回滾。"""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    db = session_factory()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
