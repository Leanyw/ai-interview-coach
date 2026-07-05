"""
db.py — Koneksi dan Setup Database

File ini bertanggung jawab untuk:
1. Membuat koneksi ke database (engine)
2. Menyediakan 'session' database untuk setiap request (get_db)
3. Membuat semua tabel saat aplikasi pertama kali dijalankan (init_db)

Istilah penting:
- Engine   : objek utama SQLAlchemy yang tahu cara berbicara dengan database.
- Session  : seperti 'keranjang belanja' transaksi DB — semua perubahan dikumpulkan
              di sini dulu, baru dikirim ke DB saat commit().
- NullPool : konfigurasi pool koneksi yang sengaja TIDAK menyimpan koneksi terbuka.
             Cocok untuk lingkungan serverless (Vercel) karena setiap function call
             bisa berjalan di proses baru.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

# ─── Konfigurasi connect_args ─────────────────────────────────────────────────
# asyncpg (driver PostgreSQL async) perlu instruksi tambahan agar kompatibel
# dengan Supabase Transaction Pooler (PgBouncer).
#
# PgBouncer mode "transaction" tidak mendukung "prepared statements" karena
# setiap transaksi bisa diteruskan ke backend connection yang berbeda.
# Solusinya: matikan statement cache di sisi asyncpg dengan cache_size = 0.
#
# Untuk SQLite (dipakai saat testing), argumen ini tidak tersedia sehingga
# harus dikosongkan berdasarkan URL database yang aktif.
_is_postgres = settings.database_url.startswith("postgresql")
_connect_args = (
    {"statement_cache_size": 0, "prepared_statement_cache_size": 0}
    if _is_postgres
    else {}
)

# ─── Engine & Session Maker ───────────────────────────────────────────────────
engine = create_async_engine(
    settings.database_url,
    echo=False,          # Ganti ke True untuk melihat query SQL di console (berguna saat debug)
    poolclass=NullPool,  # Nonaktifkan internal connection pool milik SQLAlchemy
    connect_args=_connect_args,
)

# async_session_maker adalah "pabrik" session — setiap kali dipanggil,
# ia membuat satu session baru yang siap dipakai untuk satu request.
async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


# ─── Base Model ───────────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    """
    Kelas dasar untuk semua model database (tabel).
    Setiap model di db_models.py harus mewarisi (inherit) kelas ini
    agar SQLAlchemy bisa mendeteksi dan mengelola tabel tersebut.
    """
    pass


# ─── Fungsi Inisialisasi ──────────────────────────────────────────────────────
async def init_db() -> None:
    """
    Membuat semua tabel di database jika belum ada.

    Dipanggil SEKALI saat aplikasi startup (lihat lifespan di main.py).
    Menggunakan `create_all` yang bersifat idempotent — aman dipanggil
    berulang kali karena hanya membuat tabel yang belum ada, tidak
    menghapus atau mengubah tabel yang sudah ada.
    """
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


# ─── Dependency FastAPI ───────────────────────────────────────────────────────
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI Dependency untuk mendapatkan satu database session per HTTP request.

    Cara kerjanya (Dependency Injection):
    - FastAPI memanggil fungsi ini sebelum menjalankan endpoint handler.
    - Session dibuka, lalu diteruskan ke endpoint via parameter `db: AsyncSession`.
    - Setelah endpoint selesai (sukses maupun error), session otomatis ditutup
      oleh blok `async with`.

    Penggunaan di router:
        async def my_endpoint(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with async_session_maker() as session:
        yield session
