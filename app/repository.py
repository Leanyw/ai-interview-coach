import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db_models import QuestionRecord, SessionRecord, TurnRecord
from app.schemas import FeedbackResponse, QuestionItem


async def create_session(
    db: AsyncSession,
    session_id: str,
    role: str,
    level: str,
    language: str,
    questions: list[QuestionItem],
) -> None:
    db.add(
        SessionRecord(
            id=session_id,
            role=role,
            level=level,
            language=language,
            current_index=0,
            status="in_progress",
            probed_question_ids="[]",
        )
    )
    for q in questions:
        db.add(
            QuestionRecord(
                session_id=session_id,
                question_id=q.id,
                type=q.type,
                topic=q.topic,
                difficulty=q.difficulty,
                question_text=q.question_text,
                ideal_answer_keywords=json.dumps(q.ideal_answer_keywords),
                estimated_time_seconds=q.estimated_time_seconds,
            )
        )
    await db.commit()


async def get_session(db: AsyncSession, session_id: str) -> SessionRecord | None:
    stmt = (
        select(SessionRecord)
        .options(selectinload(SessionRecord.questions), selectinload(SessionRecord.turns))
        .where(SessionRecord.id == session_id)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


def _question_record_to_item(q: QuestionRecord) -> QuestionItem:
    return QuestionItem(
        id=q.question_id,
        type=q.type,
        topic=q.topic,
        difficulty=q.difficulty,
        question_text=q.question_text,
        ideal_answer_keywords=json.loads(q.ideal_answer_keywords),
        estimated_time_seconds=q.estimated_time_seconds,
    )


def get_current_question(session_record: SessionRecord) -> QuestionItem | None:
    sorted_qs = sorted(session_record.questions, key=lambda q: q.question_id)
    idx = session_record.current_index
    if 0 <= idx < len(sorted_qs):
        return _question_record_to_item(sorted_qs[idx])
    return None


def get_next_question(session_record: SessionRecord) -> QuestionItem | None:
    sorted_qs = sorted(session_record.questions, key=lambda q: q.question_id)
    idx = session_record.current_index + 1
    if idx < len(sorted_qs):
        return _question_record_to_item(sorted_qs[idx])
    return None


def get_probed_ids(session_record: SessionRecord) -> set[int]:
    return set(json.loads(session_record.probed_question_ids))


def short_transcript(session_record: SessionRecord, last_n: int = 2) -> str:
    recent = sorted(session_record.turns, key=lambda t: t.id)[-last_n:]
    return "\n\n".join(f"Q: {t.question_text}\nA: {t.user_answer}" for t in recent)


async def append_turn_and_update_state(
    db: AsyncSession,
    session_record: SessionRecord,
    question: QuestionItem,
    user_answer: str,
    feedback: FeedbackResponse,
) -> None:
    ev = feedback.evaluation
    db.add(
        TurnRecord(
            session_id=session_record.id,
            question_id=question.id,
            question_text=question.question_text,
            user_answer=user_answer,
            message_to_user=feedback.interviewer_response.message_to_user,
            follow_up_type=feedback.interviewer_response.follow_up_type,
            communication_score=ev.communication_score,
            clarity_score=ev.clarity_score,
            technical_depth_score=ev.technical_depth_score,
            overall_score=ev.overall_score,
            strengths=json.dumps(ev.strengths),
            improvements=json.dumps(ev.improvements),
        )
    )

    follow_up = feedback.interviewer_response.follow_up_type
    if follow_up == "probe":
        probed = get_probed_ids(session_record)
        probed.add(question.id)
        session_record.probed_question_ids = json.dumps(list(probed))
    elif follow_up == "next_question":
        session_record.current_index += 1
    elif follow_up == "closing":
        session_record.current_index += 1
        session_record.status = "finished"

    db.add(session_record)
    await db.commit()
