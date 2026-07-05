"""
config.py — Konfigurasi Aplikasi

Semua konfigurasi dibaca dari environment variable atau file `.env`
menggunakan library `pydantic-settings`.

Cara kerja:
- Saat aplikasi start, `get_settings()` dipanggil untuk memuat semua nilai.
- Hasil `get_settings()` di-cache dengan `@lru_cache` sehingga file `.env`
  hanya dibaca SEKALI selama aplikasi berjalan, tidak setiap request.

Lihat `.env.example` untuk daftar lengkap variabel yang perlu diisi.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Kelas konfigurasi aplikasi.

    Pydantic akan otomatis membaca nilai dari environment variable
    (nama variabel dicocokkan case-insensitive).
    Contoh: `GEMINI_MODEL` di .env → `settings.gemini_model` di kode.
    """

    # ─── Gemini AI ────────────────────────────────────────────────────────────
    # CATATAN: gemini_api_key TIDAK perlu diisi di server/deployment.
    # API key dikirim langsung oleh user melalui HTTP Header 'X-Gemini-API-Key'
    # di setiap request, sehingga setiap user bisa pakai key mereka sendiri.
    gemini_api_key: str = ""

    # Nama model Gemini yang dipakai. Rekomendasi: gunakan varian "flash"
    # untuk latency rendah (target SLA ≤ 3 detik).
    gemini_model: str = "gemini-2.0-flash"

    # Berapa detik maksimum kita tunggu Gemini sebelum menggunakan fallback response.
    gemini_timeout_seconds: float = 5

    # Temperature mengontrol kreativitas/keacakan output Gemini (0.0 = deterministik, 1.0 = kreatif).
    # Pertanyaan: sedikit kreatif agar bervariasi
    gemini_temp_questions: float = 0.7
    # Feedback: lebih konsisten agar penilaian tidak terlalu acak
    gemini_temp_feedback: float = 0.35

    # ─── CORS ─────────────────────────────────────────────────────────────────
    # Daftar origin (domain:port) frontend yang diizinkan mengakses API ini.
    # Pisahkan dengan koma jika lebih dari satu. Contoh: "http://localhost:5173,https://myapp.com"
    allowed_origins: str = "http://localhost:5173"

    # ─── Database ─────────────────────────────────────────────────────────────
    # URL koneksi ke database. Format tergantung jenis database:
    # - PostgreSQL (Supabase): "postgresql+asyncpg://user:pass@host:6543/dbname"
    # - SQLite (lokal/testing): "sqlite+aiosqlite:///./namafile.db"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:54322/postgres"

    # Konfigurasi pydantic-settings: baca dari file `.env` di root project
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    @property
    def cors_origins(self) -> list[str]:
        """
        Mengubah string `allowed_origins` menjadi list Python.
        Contoh: "http://a.com,http://b.com" → ["http://a.com", "http://b.com"]
        """
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """
    Mengembalikan instance Settings yang sudah dikonfigurasi.

    Decorator `@lru_cache` memastikan Settings hanya dibuat SEKALI
    (singleton pattern) — file .env tidak dibaca ulang setiap request.
    """
    return Settings()
