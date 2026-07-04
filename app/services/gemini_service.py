import asyncio
import json
import logging

from google import genai
from google.genai import types

from app.config import Settings
from app.schemas import (
    Evaluation,
    FeedbackResponse,
    InterviewerResponse,
    QuestionItem,
)
from app.services import prompts

logger = logging.getLogger("interview_coach.gemini")


class GeminiTimeoutError(Exception):
    """Dilempar saat Gemini tidak merespons dalam batas waktu SLA."""


class GeminiParseError(Exception):
    """Dilempar saat response Gemini bukan JSON valid sesuai skema."""


class GeminiInterviewService:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._client = genai.Client(api_key=settings.gemini_api_key)

    # ---------- low-level call ----------

    def _sync_generate(self, system_prompt: str, user_prompt: str, temperature: float) -> str:
        response = self._client.models.generate_content(
            model=self._settings.gemini_model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=temperature,
                response_mime_type="application/json",
            ),
        )
        return response.text

    async def _call(self, system_prompt: str, user_prompt: str, temperature: float) -> dict:
        try:
            raw_text = await asyncio.wait_for(
                asyncio.to_thread(self._sync_generate, system_prompt, user_prompt, temperature),
                timeout=self._settings.gemini_timeout_seconds,
            )
        except asyncio.TimeoutError as exc:
            raise GeminiTimeoutError("Gemini tidak merespons dalam batas waktu SLA") from exc

        try:
            return json.loads(raw_text)
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("Gagal parse JSON dari Gemini: %s", raw_text)
            raise GeminiParseError("Response Gemini bukan JSON valid") from exc

    # ---------- /interview/questions ----------

    async def generate_questions(
        self,
        role: str,
        level: str,
        tech_stack: str,
        question_count: int,
        ratio_technical: int,
        language: str,
    ) -> list[QuestionItem]:
        user_prompt = prompts.QUESTIONS_USER_TEMPLATE.format(
            question_count=question_count,
            role=role,
            level=level,
            tech_stack=tech_stack,
            ratio_technical=ratio_technical,
            ratio_behavioral=100 - ratio_technical,
            language=language,
        )
        data = await self._call(
            prompts.QUESTIONS_SYSTEM_PROMPT,
            user_prompt,
            temperature=self._settings.gemini_temp_questions,
        )
        return [QuestionItem(**q) for q in data["questions"]]

    # ---------- /interview/feedback ----------

    async def generate_feedback(
        self,
        role: str,
        level: str,
        language: str,
        current_index: int,
        total_questions: int,
        already_probed: bool,
        current_question: QuestionItem,
        user_answer_text: str,
        short_transcript: str,
        next_question: QuestionItem | None,
    ) -> FeedbackResponse:
        user_prompt = prompts.FEEDBACK_USER_TEMPLATE.format(
            role=role,
            level=level,
            language=language,
            current_index=current_index,
            total_questions=total_questions,
            already_probed=already_probed,
            current_question_json=current_question.model_dump_json(),
            user_answer_text=user_answer_text,
            short_transcript=short_transcript or "(belum ada)",
            next_question_json=next_question.model_dump_json() if next_question else "null",
        )
        data = await self._call(
            prompts.FEEDBACK_SYSTEM_PROMPT,
            user_prompt,
            temperature=self._settings.gemini_temp_feedback,
        )
        return FeedbackResponse(
            evaluation=Evaluation(**data["evaluation"]),
            interviewer_response=InterviewerResponse(**data["interviewer_response"]),
        )

    # ---------- fallback saat timeout/parse error (jaga SLA & UX) ----------

    @staticmethod
    def fallback_feedback(next_question: QuestionItem | None, language: str) -> FeedbackResponse:
        """
        Dipakai saat Gemini timeout/parse gagal. evaluation diisi netral (skor tengah)
        supaya tidak merusak rata-rata laporan akhir secara ekstrem, dan proses interview
        tetap bisa lanjut tanpa membuat kandidat menunggu / stuck.
        """
        if next_question:
            msg = (
                "Terima kasih atas jawabannya. Mari kita lanjut ke pertanyaan berikutnya: "
                f"{next_question.question_text}"
                if language == "id"
                else f"Thanks for your answer. Let's move to the next question: {next_question.question_text}"
            )
            follow_up_type = "next_question"
        else:
            msg = (
                "Terima kasih, itu adalah pertanyaan terakhir kita. Sesi wawancara selesai."
                if language == "id"
                else "Thank you, that was our last question. The interview session is complete."
            )
            follow_up_type = "closing"

        return FeedbackResponse(
            evaluation=Evaluation(
                communication_score=5,
                clarity_score=5,
                technical_depth_score=None,
                overall_score=5,
                strengths=["(evaluasi tertunda -- akan diproses ulang di background)"],
                improvements=[],
            ),
            interviewer_response=InterviewerResponse(
                follow_up_type=follow_up_type,
                acknowledgment="",
                message_to_user=msg,
                next_question_id=next_question.id if next_question else None,
            ),
        )
