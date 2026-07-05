import json
import logging
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import repository
from app.config import Settings, get_settings
from app.db import get_db
from app.schemas import (
    FeedbackRequest,
    FeedbackResponse,
    QuestionsRequest,
    QuestionsResponse,
    SummaryResponse,
)
from app.services.gemini_service import (
    GeminiInterviewService,
    GeminiParseError,
    GeminiTimeoutError,
)

logger = logging.getLogger("interview_coach.router")
router = APIRouter(prefix="/interview", tags=["interview"])


def get_gemini_service(
    x_gemini_api_key: str | None = Header(default=None, alias="X-Gemini-API-Key"),
    settings: Settings = Depends(get_settings),
) -> GeminiInterviewService:
    api_key = x_gemini_api_key
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Header 'X-Gemini-API-Key' wajib diisi dengan API key Google Gemini Anda.",
        )
    return GeminiInterviewService(api_key=api_key, settings=settings)


@router.post("/questions", response_model=QuestionsResponse)
async def create_questions(
    payload: QuestionsRequest,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiInterviewService = Depends(get_gemini_service),
) -> QuestionsResponse:
    try:
        questions = await gemini.generate_questions(
            role=payload.role,
            level=payload.level,
            tech_stack=payload.tech_stack,
            question_count=payload.question_count,
            ratio_technical=payload.ratio_technical,
            language=payload.language,
        )
    except GeminiTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except (GeminiParseError, KeyError, Exception) as exc:  # noqa: BLE001
        logger.exception("Gagal generate pertanyaan")
        raise HTTPException(status_code=502, detail="Gagal menghasilkan pertanyaan dari Gemini") from exc

    session_id = str(uuid.uuid4())
    await repository.create_session(
        db,
        session_id=session_id,
        role=payload.role,
        level=payload.level,
        language=payload.language,
        questions=questions,
    )

    return QuestionsResponse(session_id=session_id, questions=questions)


@router.post("/feedback", response_model=FeedbackResponse)
async def submit_answer(
    payload: FeedbackRequest,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiInterviewService = Depends(get_gemini_service),
) -> FeedbackResponse:
    session_record = await repository.get_session(db, payload.session_id)
    if session_record is None:
        raise HTTPException(status_code=404, detail="Session tidak ditemukan")
    if session_record.status == "finished":
        raise HTTPException(status_code=400, detail="Sesi wawancara sudah selesai")

    current_question = repository.get_current_question(session_record)
    if current_question is None or current_question.id != payload.question_id:
        raise HTTPException(
            status_code=400,
            detail="question_id tidak sesuai dengan pertanyaan aktif saat ini",
        )

    already_probed = current_question.id in repository.get_probed_ids(session_record)
    next_question = repository.get_next_question(session_record)

    try:
        result = await gemini.generate_feedback(
            role=session_record.role,
            level=session_record.level,
            language=session_record.language,
            current_index=session_record.current_index,
            total_questions=len(session_record.questions),
            already_probed=already_probed,
            current_question=current_question,
            user_answer_text=payload.user_answer,
            short_transcript=repository.short_transcript(session_record),
            next_question=next_question,
        )
    except (GeminiTimeoutError, GeminiParseError) as exc:
        logger.warning("Fallback dipakai karena: %s", exc)
        result = gemini.fallback_feedback(next_question, session_record.language)

    await repository.append_turn_and_update_state(
        db, session_record, current_question, payload.user_answer, result
    )
    return result


@router.get("/summary/{session_id}", response_model=SummaryResponse)
async def get_summary(session_id: str, db: AsyncSession = Depends(get_db)) -> SummaryResponse:
    session_record = await repository.get_session(db, session_id)
    if session_record is None:
        raise HTTPException(status_code=404, detail="Session tidak ditemukan")

    turns = sorted(session_record.turns, key=lambda t: t.id)
    if not turns:
        raise HTTPException(status_code=400, detail="Belum ada jawaban yang dievaluasi")

    technical_scores = [t.technical_depth_score for t in turns if t.technical_depth_score is not None]
    all_strengths = [s for t in turns for s in json.loads(t.strengths)]
    all_improvements = [s for t in turns for s in json.loads(t.improvements)]

    return SummaryResponse(
        session_id=session_record.id,
        role=session_record.role,
        level=session_record.level,
        total_questions=len(session_record.questions),
        answered_questions=len(turns),
        average_communication=round(sum(t.communication_score for t in turns) / len(turns), 2),
        average_clarity=round(sum(t.clarity_score for t in turns) / len(turns), 2),
        average_technical_depth=(
            round(sum(technical_scores) / len(technical_scores), 2) if technical_scores else None
        ),
        average_overall=round(sum(t.overall_score for t in turns) / len(turns), 2),
        all_strengths=all_strengths,
        all_improvements=all_improvements,
        status=session_record.status,
    )
