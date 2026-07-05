# AI Interview Coach — FastAPI Service

Layanan simulasi wawancara interaktif berbasis Gemini. Terdiri dari 2 endpoint utama:

- `POST /interview/questions` — generate 5-10 pertanyaan (technical + behavioral) sesuai role.
- `POST /interview/feedback` — evaluasi jawaban kandidat (communication, clarity, technical depth) sekaligus menyusun kalimat lanjutan interviewer secara natural (probe / next question / closing).
- `GET /interview/summary/{session_id}` — agregasi laporan akhir (murni lokal, tanpa panggil Gemini lagi).

## 1. Setup

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# lalu isi GEMINI_API_KEY di file .env dengan API key dari Google AI Studio
```

## 2. Menjalankan server

```bash
uvicorn app.main:app --reload --port 8000
```

- Health check: http://127.0.0.1:8000/health
- **Dokumentasi API otomatis (Swagger UI)**: http://127.0.0.1:8000/docs
- ReDoc (alternatif): http://127.0.0.1:8000/redoc

## 3. Menjalankan test (laporan pengujian)

Test menggunakan mock untuk Gemini (`FakeGeminiService`) supaya deterministik dan tidak butuh API key asli:

```bash
GEMINI_API_KEY=dummy-for-tests pytest -v
```

Untuk melihat coverage:

```bash
pip install pytest-cov
GEMINI_API_KEY=dummy-for-tests pytest --cov=app --cov-report=term-missing
```

## 4. Contoh pemakaian (curl)

```bash
# 1. Generate pertanyaan
curl -X POST http://127.0.0.1:8000/interview/questions \
  -H "Content-Type: application/json" \
  -d '{
    "role": "Backend Engineer",
    "level": "mid",
    "tech_stack": "Laravel, MySQL, REST API",
    "question_count": 8,
    "ratio_technical": 60,
    "language": "id"
  }'

# 2. Jawab pertanyaan pertama (pakai session_id & question_id dari response di atas)
curl -X POST http://127.0.0.1:8000/interview/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "<uuid-dari-response-sebelumnya>",
    "question_id": 1,
    "user_answer": "Saya lulusan Informatika dengan 2 tahun pengalaman di Laravel..."
  }'

# 3. Setelah semua pertanyaan dijawab, ambil ringkasan
curl http://127.0.0.1:8000/interview/summary/<session_id>
```

## 5. Struktur Project

```
app/
  main.py               # entry point FastAPI, CORS, health check, init_db() saat startup
  config.py             # pydantic-settings, baca .env
  db.py                 # koneksi database (async engine, session maker)
  db_models.py          # skema tabel SQLAlchemy (sessions, questions, turns)
  repository.py         # query DB: create session, get session, simpan evaluasi, dst
  schemas.py            # semua request/response model (Pydantic, untuk kontrak API)
  routers/
    interview.py        # 3 endpoint: questions, feedback, summary
  services/
    prompts.py          # template system+user prompt untuk Gemini
    gemini_service.py   # wrapper panggil Gemini, timeout, fallback
tests/
  test_interview.py     # test end-to-end pakai mock Gemini + DB SQLite terpisah
```

## 6. Database

Sudah memakai **Supabase (PostgreSQL)** lewat SQLAlchemy async (`asyncpg`), menggantikan SQLite agar kompatibel dengan *ephemeral filesystem* saat di-deploy ke Vercel. Tabel dibuat otomatis saat server pertama kali start (lihat `lifespan` di `main.py` -> `init_db()`), jadi tidak perlu migrasi manual untuk setup awal.

3 tabel yang dipakai:

| Tabel | Isi |
|---|---|
| `interview_sessions` | 1 baris per sesi wawancara: role, level, current_index, status |
| `interview_questions` | Bank soal per sesi (hasil dari `/interview/questions`) |
| `interview_turns` | Setiap giliran tanya-jawab + hasil evaluasinya (hasil `/interview/feedback`) -- inilah yang dipakai `/interview/summary` untuk agregasi |

URL Koneksi Database diatur lewat `DATABASE_URL` di `.env`. Untuk lingkungan *serverless* seperti Vercel, sangat disarankan menggunakan **Transaction Pooler URL** milik Supabase (biasanya berjalan di port 6543) agar koneksi di-handle secara efisien dan mencegah kebocoran koneksi (connection leaks).

Contoh koneksi di `.env`:
```env
DATABASE_URL=postgresql+asyncpg://postgres.your_project:[YOUR-PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres
```

Kalau butuh histori skema formal (migrations) untuk kolaborasi tim / deployment berulang, tambahkan **Alembic** -- belum disertakan di scaffold ini karena `create_all()` di `init_db()` sudah cukup untuk tahap awal.

## 7. Catatan Desain Penting

- **SLA ≤3 detik**: dikontrol lewat `GEMINI_TIMEOUT_SECONDS` di `.env`. Kalau Gemini lebih lambat dari itu, `gemini_service.fallback_feedback()` otomatis dipakai supaya user tidak menunggu lama.
- **Model**: default `gemini-2.0-flash` (bisa diganti via `.env`) -- dipilih karena latency rendah, cocok untuk chat real-time.
- **response_mime_type="application/json"** dipakai di `gemini_service.py` supaya Gemini dipaksa mengembalikan JSON murni.
- **NullPool** dipakai di `db.py` untuk SQLite -- tiap operasi buka koneksi baru, aman dipakai lintas event loop (penting terutama saat testing).
- **Integrasi dengan Laravel** (kalau masih dipakai untuk fitur lain): Laravel tinggal `Http::post('http://interview-service:8000/interview/...')` ke service ini, tidak perlu manggil Gemini ataupun database interview langsung dari Laravel lagi.
