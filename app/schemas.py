from typing import Literal, Optional
from pydantic import BaseModel, Field


# ---------- /interview/questions ----------

class QuestionsRequest(BaseModel):
    role: str = Field(..., examples=["Backend Engineer"])
    level: Literal["junior", "mid", "senior"] = "mid"
    tech_stack: str = Field(..., examples=["Laravel, MySQL, REST API, Git"])
    question_count: int = Field(8, ge=5, le=10)
    ratio_technical: int = Field(60, ge=0, le=100, description="Persentase soal technical, sisanya behavioral")
    language: Literal["id", "en"] = "id"


class QuestionItem(BaseModel):
    id: int
    type: Literal["technical", "behavioral"]
    topic: str
    difficulty: Literal["easy", "medium", "hard"]
    question_text: str
    ideal_answer_keywords: list[str]
    estimated_time_seconds: int


class QuestionsResponse(BaseModel):
    session_id: str
    questions: list[QuestionItem]


# ---------- /interview/feedback ----------

class FeedbackRequest(BaseModel):
    session_id: str
    question_id: int
    user_answer: str = Field(..., min_length=1)


class Evaluation(BaseModel):
    communication_score: float = Field(..., ge=0, le=10)
    clarity_score: float = Field(..., ge=0, le=10)
    technical_depth_score: Optional[float] = Field(None, ge=0, le=10)
    overall_score: float = Field(..., ge=0, le=10)
    strengths: list[str]
    improvements: list[str]


class InterviewerResponse(BaseModel):
    follow_up_type: Literal["probe", "next_question", "closing"]
    acknowledgment: str
    message_to_user: str
    next_question_id: Optional[int] = None


class FeedbackResponse(BaseModel):
    evaluation: Evaluation
    interviewer_response: InterviewerResponse


# ---------- /interview/summary ----------

class SummaryResponse(BaseModel):
    session_id: str
    role: str
    level: str
    total_questions: int
    answered_questions: int
    average_communication: float
    average_clarity: float
    average_technical_depth: Optional[float]
    average_overall: float
    all_strengths: list[str]
    all_improvements: list[str]
    status: Literal["in_progress", "finished"]
