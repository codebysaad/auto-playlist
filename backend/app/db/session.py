"""Async SQLite engine, WAL pragma hook, session factory, and auto-migration."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from sqlalchemy import URL, event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings
from app.db.models import Base


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    """Enforce WAL concurrency, busy timeout, and foreign keys on every connection."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.execute("PRAGMA foreign_keys=ON;")
    finally:
        cursor.close()


def create_sqlite_async_engine(db_path: Path | None = None) -> AsyncEngine:
    """Create a cross-platform SQLAlchemy AsyncEngine backed by aiosqlite + WAL."""
    target_path = (db_path if db_path is not None else settings.db_path).resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    sqlite_url = URL.create(drivername="sqlite+aiosqlite", database=str(target_path))
    async_engine = create_async_engine(
        sqlite_url,
        echo=False,
        future=True,
        connect_args={"timeout": 5.0},
    )
    event.listen(async_engine.sync_engine, "connect", _configure_sqlite_pragmas)
    return async_engine


def create_session_factory(
    target_engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    """Build an async session factory bound to the given AsyncEngine."""
    return async_sessionmaker(
        bind=target_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


engine: AsyncEngine = create_sqlite_async_engine()
AsyncSessionLocal: async_sessionmaker[AsyncSession] = create_session_factory(engine)


async def _ensure_playlist_variation_visual_columns(active_engine: AsyncEngine) -> None:
    """Safely add per-variation visual override columns to existing SQLite databases."""
    async with active_engine.begin() as conn:
        rows = (await conn.execute(text("PRAGMA table_info(playlist_variations);"))).all()
        existing_cols = {str(r[1]) for r in rows}
        if "visual_source_dir" not in existing_cols:
            await conn.execute(
                text("ALTER TABLE playlist_variations ADD COLUMN visual_source_dir TEXT;")
            )
        if "visual_config_json" not in existing_cols:
            await conn.execute(
                text("ALTER TABLE playlist_variations ADD COLUMN visual_config_json TEXT;")
            )


async def init_db(target_engine: AsyncEngine | None = None) -> None:
    """Auto-migrate all ORM tables and initialize WAL file on startup."""
    active_engine = target_engine if target_engine is not None else engine
    async with active_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await _ensure_playlist_variation_visual_columns(active_engine)


async def dispose_db(target_engine: AsyncEngine | None = None) -> None:
    """Cleanly dispose async database connections during shutdown."""
    active_engine = target_engine if target_engine is not None else engine
    await active_engine.dispose()


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession."""
    async with AsyncSessionLocal() as session:
        yield session
