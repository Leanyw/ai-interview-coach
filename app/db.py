from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

# NullPool dipakai supaya tiap operasi buka koneksi baru & langsung ditutup.
# Ini menghindari isu umum "attached to a different event loop" yang sering
# muncul saat SQLite/aiosqlite dipakai di lingkungan test (tiap test punya
# event loop sendiri-sendiri).
engine = create_async_engine(settings.database_url, echo=False, poolclass=NullPool)
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    """Membuat semua tabel jika belum ada. Dipanggil sekali saat app startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency FastAPI untuk mendapatkan 1 DB session per request."""
    async with async_session_maker() as session:
        yield session
