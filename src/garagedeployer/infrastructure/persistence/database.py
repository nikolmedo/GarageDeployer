"""Database engine/session setup for the SQLAlchemy persistence adapter.

No migrations (Alembic) in this phase — schema is created via `init_db` using
`Base.metadata.create_all`. Callers (tests, and later the API layer) are
responsible for supplying the database URL explicitly; nothing here reads
`Settings` directly, keeping this module independently testable.
"""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from garagedeployer.infrastructure.persistence.models import Base


def get_engine(database_url: str) -> AsyncEngine:
    """Create an async SQLAlchemy engine for the given database URL."""
    return create_async_engine(database_url)


def get_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create an async sessionmaker bound to the given engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


async def init_db(engine: AsyncEngine) -> None:
    """Create all tables. No migrations (Alembic) in this phase."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
