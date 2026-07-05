"""
db_models.py — Definisi Tabel Database (ORM Models)

File ini mendefinisikan struktur tabel database menggunakan SQLAlchemy ORM.
Setiap class Python di sini merepresentasikan satu tabel di database.

Relasi antar tabel:
    interview_sessions (1) ──< interview_questions (many)
    interview_sessions (1) ──< interview_turns     (many)

Alur data:
    1. POST /interview/questions  → buat SessionRecord + beberapa QuestionRecord
    2. POST /interview/feedback   → buat TurnRecord (satu per jawaban kandidat)
    3. GET  /interview/summary    → baca semua TurnRecord untuk dihitung rata-ratanya
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    """
    Mengembalikan waktu saat ini dalam timezone UTC.
    Dipakai sebagai nilai default kolom `created_at`.
    Fungsi ini dipanggil oleh SQLAlchemy saat record baru dibuat.
    """
    return datetime.now(timezone.utc)


# ─── Tabel: interview_sessions ────────────────────────────────────────────────
class SessionRecord(Base):
    """
    Merepresentasikan satu sesi wawancara — dari mulai memilih role
    hingga semua pertanyaan selesai dijawab.

    Kolom penting:
    - current_index     : indeks pertanyaan yang sedang aktif (mulai dari 0).
    - status            : 'in_progress' atau 'finished'.
    - probed_question_ids : daftar ID soal yang sudah pernah di-follow-up (probe),
                           disimpan sebagai string JSON agar tidak perlu tabel ekstra.
                           Contoh: "[1, 3]" artinya soal ID 1 dan 3 sudah di-probe.
    """

    __tablename__ = "interview_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # UUID sebagai string
    role: Mapped[str] = mapped_column(String(255))
    level: Mapped[str] = mapped_column(String(20))      # "junior", "mid", atau "senior"
    language: Mapped[str] = mapped_column(String(5))    # "id" atau "en"
    current_index: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="in_progress")

    # Disimpan sebagai JSON string karena SQLite tidak punya tipe array native.
    # Contoh nilai: "[]" (kosong) atau "[1, 3]" (soal 1 & 3 sudah di-probe)
    probed_question_ids: Mapped[str] = mapped_column(Text, default="[]")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    # Relasi ke tabel lain — SQLAlchemy akan otomatis JOIN saat di-load
    questions: Mapped[list["QuestionRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",  # Hapus questions jika sessionnya dihapus
    )
    turns: Mapped[list["TurnRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",  # Hapus turns jika sessionnya dihapus
    )


# ─── Tabel: interview_questions ───────────────────────────────────────────────
class QuestionRecord(Base):
    """
    Merepresentasikan satu pertanyaan dalam bank soal suatu sesi wawancara.
    Semua pertanyaan ini dibuat sekaligus saat POST /interview/questions dipanggil.

    Catatan: `question_id` (bukan `id`) adalah nomor urut soal dalam sesi (1, 2, 3...).
    Kolom `id` adalah primary key internal database (auto-increment).
    """

    __tablename__ = "interview_questions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id"))
    question_id: Mapped[int]             # Nomor urut soal dalam sesi (1..n)
    type: Mapped[str] = mapped_column(String(20))        # "technical" atau "behavioral"
    topic: Mapped[str] = mapped_column(String(255))
    difficulty: Mapped[str] = mapped_column(String(10))  # "easy", "medium", atau "hard"
    question_text: Mapped[str] = mapped_column(Text)
    ideal_answer_keywords: Mapped[str] = mapped_column(Text)  # Disimpan sebagai JSON list
    estimated_time_seconds: Mapped[int]

    # Relasi balik ke SessionRecord
    session: Mapped["SessionRecord"] = relationship(back_populates="questions")


# ─── Tabel: interview_turns ───────────────────────────────────────────────────
class TurnRecord(Base):
    """
    Merepresentasikan satu giliran tanya-jawab beserta hasil evaluasinya.
    Satu record dibuat setiap kali POST /interview/feedback dipanggil.

    Tabel ini adalah sumber data utama untuk endpoint GET /interview/summary —
    semua skor rata-rata dihitung dari kumpulan TurnRecord dalam satu sesi.

    Kolom skor (0-10):
    - communication_score   : kejelasan cara bicara / penulisan jawaban.
    - clarity_score         : seberapa langsung jawaban menjawab inti pertanyaan.
    - technical_depth_score : kedalaman pengetahuan teknis (null untuk soal behavioral).
    - overall_score         : nilai akhir gabungan dari ketiga skor di atas.
    """

    __tablename__ = "interview_turns"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id"))
    question_id: Mapped[int]
    question_text: Mapped[str] = mapped_column(Text)
    user_answer: Mapped[str] = mapped_column(Text)
    message_to_user: Mapped[str] = mapped_column(Text)    # Respons interviewer AI
    follow_up_type: Mapped[str] = mapped_column(String(20))  # "probe", "next_question", atau "closing"

    communication_score: Mapped[float]
    clarity_score: Mapped[float]
    technical_depth_score: Mapped[float | None]  # None untuk soal behavioral
    overall_score: Mapped[float]

    # Disimpan sebagai JSON list string. Contoh: '["Struktur bagus", "Contoh relevan"]'
    strengths: Mapped[str] = mapped_column(Text)
    improvements: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    # Relasi balik ke SessionRecord
    session: Mapped["SessionRecord"] = relationship(back_populates="turns")
