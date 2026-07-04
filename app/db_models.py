from datetime import datetime, timezone

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SessionRecord(Base):
    """1 baris = 1 sesi wawancara (dari mulai pilih role sampai selesai)."""

    __tablename__ = "interview_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    role: Mapped[str] = mapped_column(String(255))
    level: Mapped[str] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(5))
    current_index: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(20), default="in_progress")
    # disimpan sebagai JSON string, mis. "[2, 5]" -> id soal yang sudah pernah di-probe
    probed_question_ids: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(default=_utcnow)

    questions: Mapped[list["QuestionRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    turns: Mapped[list["TurnRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class QuestionRecord(Base):
    """1 baris = 1 soal dalam bank soal suatu sesi (hasil dari /interview/questions)."""

    __tablename__ = "interview_questions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id"))
    question_id: Mapped[int]  # urutan soal di dalam sesi (1..n), sesuai QuestionItem.id
    type: Mapped[str] = mapped_column(String(20))
    topic: Mapped[str] = mapped_column(String(255))
    difficulty: Mapped[str] = mapped_column(String(10))
    question_text: Mapped[str] = mapped_column(Text)
    ideal_answer_keywords: Mapped[str] = mapped_column(Text)  # JSON list
    estimated_time_seconds: Mapped[int]

    session: Mapped["SessionRecord"] = relationship(back_populates="questions")


class TurnRecord(Base):
    """1 baris = 1 giliran tanya-jawab beserta hasil evaluasinya (hasil /interview/feedback)."""

    __tablename__ = "interview_turns"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("interview_sessions.id"))
    question_id: Mapped[int]
    question_text: Mapped[str] = mapped_column(Text)
    user_answer: Mapped[str] = mapped_column(Text)
    message_to_user: Mapped[str] = mapped_column(Text)
    follow_up_type: Mapped[str] = mapped_column(String(20))

    communication_score: Mapped[float]
    clarity_score: Mapped[float]
    technical_depth_score: Mapped[float | None]
    overall_score: Mapped[float]
    strengths: Mapped[str] = mapped_column(Text)  # JSON list
    improvements: Mapped[str] = mapped_column(Text)  # JSON list

    created_at: Mapped[datetime] = mapped_column(default=_utcnow)

    session: Mapped["SessionRecord"] = relationship(back_populates="turns")
