"""
Laporan pengujian dasar untuk layanan Interview Coach.

Gemini API di-mock (FakeGeminiService) supaya test deterministik & tidak
bergantung pada API key/kuota asli. Database yang dipakai adalah file SQLite
terpisah khusus test (test_interview_coach.db) supaya tidak menyentuh data
development, dan dihapus otomatis setelah semua test selesai.
"""

import asyncio
import os

os.environ.setdefault("GEMINI_API_KEY", "dummy-for-tests")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_interview_coach.db")

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import init_db
from app.main import app
from app.routers.interview import get_gemini_service
from app.schemas import Evaluation, FeedbackResponse, InterviewerResponse, QuestionItem

TEST_DB_PATH = "./test_interview_coach.db"


@pytest.fixture(scope="session", autouse=True)
def _init_database():
    asyncio.run(init_db())
    yield
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)


class FakeGeminiService:
    """Pengganti GeminiInterviewService asli untuk kebutuhan test."""

    async def generate_questions(self, **kwargs) -> list[QuestionItem]:
        return [
            QuestionItem(
                id=1,
                type="behavioral",
                topic="perkenalan",
                difficulty="easy",
                question_text="Ceritakan tentang diri Anda.",
                ideal_answer_keywords=["latar belakang", "motivasi"],
                estimated_time_seconds=60,
            ),
            QuestionItem(
                id=2,
                type="technical",
                topic="REST API",
                difficulty="medium",
                question_text="Bagaimana Anda merancang API yang aman?",
                ideal_answer_keywords=["validasi input", "rate limiting"],
                estimated_time_seconds=90,
            ),
        ]

    async def generate_feedback(self, current_index, **kwargs) -> FeedbackResponse:
        is_last = current_index == 1
        return FeedbackResponse(
            evaluation=Evaluation(
                communication_score=8,
                clarity_score=7,
                technical_depth_score=7 if kwargs["current_question"].type == "technical" else None,
                overall_score=7.5,
                strengths=["Jawaban terstruktur"],
                improvements=["Bisa lebih detail di bagian contoh nyata"],
            ),
            interviewer_response=InterviewerResponse(
                follow_up_type="closing" if is_last else "next_question",
                acknowledgment="Baik, jawaban yang solid.",
                message_to_user="Baik, jawaban yang solid. " + (
                    "Terima kasih, sesi wawancara selesai." if is_last else "Lanjut ke pertanyaan berikutnya."
                ),
                next_question_id=None if is_last else 2,
            ),
        )

    @staticmethod
    def fallback_feedback(next_question, language):
        raise AssertionError("fallback tidak seharusnya terpanggil pada test happy-path")


@pytest.fixture(autouse=True)
def override_gemini_dependency():
    app.dependency_overrides[get_gemini_service] = lambda: FakeGeminiService()
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_health_check():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_full_interview_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Generate pertanyaan
        resp = await client.post(
            "/interview/questions",
            json={
                "role": "Backend Engineer",
                "level": "mid",
                "tech_stack": "Laravel, MySQL",
                "question_count": 5,
                "ratio_technical": 60,
                "language": "id",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        session_id = data["session_id"]
        assert len(data["questions"]) == 2  # dari FakeGeminiService

        # 2. Jawab pertanyaan pertama -> harus lanjut ke soal ke-2
        resp = await client.post(
            "/interview/feedback",
            json={"session_id": session_id, "question_id": 1, "user_answer": "Saya lulusan..."},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["interviewer_response"]["follow_up_type"] == "next_question"

        # 3. Jawab pertanyaan kedua (terakhir) -> harus closing
        resp = await client.post(
            "/interview/feedback",
            json={"session_id": session_id, "question_id": 2, "user_answer": "Saya pakai rate limiting..."},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["interviewer_response"]["follow_up_type"] == "closing"

        # 4. Ambil summary -> rata-rata skor harus sesuai FakeGeminiService,
        #    dan data ini dibaca ulang dari DB (membuktikan sudah persisten)
        resp = await client.get(f"/interview/summary/{session_id}")
        assert resp.status_code == 200
        summary = resp.json()
        assert summary["answered_questions"] == 2
        assert summary["status"] == "finished"
        assert summary["average_overall"] == 7.5


@pytest.mark.asyncio
async def test_feedback_rejects_wrong_question_id():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/interview/questions",
            json={
                "role": "Backend Engineer",
                "level": "mid",
                "tech_stack": "Laravel, MySQL",
                "question_count": 5,
                "ratio_technical": 60,
                "language": "id",
            },
        )
        session_id = resp.json()["session_id"]

        resp = await client.post(
            "/interview/feedback",
            json={"session_id": session_id, "question_id": 99, "user_answer": "test"},
        )
        assert resp.status_code == 400


@pytest.mark.asyncio
async def test_summary_not_found_for_unknown_session():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/interview/summary/unknown-session-id")
        assert resp.status_code == 404
