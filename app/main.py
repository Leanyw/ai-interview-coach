import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import db_models  # noqa: F401  -- wajib diimport agar tabel terdaftar ke Base.metadata
from app.config import get_settings
from app.db import init_db
from app.routers.interview import router as interview_router

logging.basicConfig(level=logging.INFO)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()  # membuat tabel SQLite jika belum ada
    yield


app = FastAPI(
    title="AI Interview Coach",
    description=(
        "Layanan simulasi wawancara interaktif berbasis Gemini. "
        "Menghasilkan pertanyaan teknis & perilaku sesuai role, lalu mengevaluasi "
        "jawaban kandidat secara real-time (communication, clarity, technical depth)."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(interview_router)


@app.get("/health", tags=["health"])
async def health_check():
    return {"status": "ok"}
