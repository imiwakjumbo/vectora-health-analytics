"""Engine/session management. Engines are created lazily per URL (tests use
their own database) and apply a statement timeout so bounded queries stay bounded."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from vectora.config import get_settings


@lru_cache(maxsize=4)
def get_engine(url: str | None = None) -> Engine:
    settings = get_settings()
    url = url or settings.database_url
    engine = create_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5, "application_name": "vectora-api"},
    )

    @event.listens_for(engine, "connect")
    def _set_timeout(dbapi_conn, _record):
        with dbapi_conn.cursor() as cur:
            cur.execute(f"SET statement_timeout = {int(settings.statement_timeout_ms)}")

    return engine


def get_session_factory(url: str | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(url), expire_on_commit=False, autoflush=False)


def get_session() -> Generator[Session, None, None]:
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def ping(url: str | None = None) -> dict[str, object]:
    try:
        with get_engine(url).connect() as conn:
            row = conn.execute(text("SELECT version(), current_database(), current_user")).one()
            return {"ok": True, "version": row[0], "database": row[1], "user": row[2]}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}
