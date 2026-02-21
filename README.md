# PDF Translate API

FastAPI backend for English → Gujarati PDF translation using IndicTrans2.

## Architecture

```
pdf-translate-api/
├── main.py              # FastAPI entry point
├── config.py            # Centralized settings (env vars)
├── celery_app.py        # Celery task queue configuration
├── tasks.py             # Celery tasks (translate_pdf_task)
├── job_store.py         # Redis-backed job status store
├── setup_fonts.py       # Download NotoSansGujarati font
├── requirements.txt     # Python dependencies
│
├── pipeline/            # Translation pipeline modules
│   ├── extractor.py     # PDF text extraction (pdfplumber + OCR)
│   ├── chunker.py       # Semantic chunking for token limits
│   ├── translator.py    # IndicTrans2 translation engine
│   ├── pdf_builder.py   # Gujarati PDF generation (WeasyPrint)
│   └── manager.py       # Pipeline orchestration
│
├── routes/              # API endpoint modules
│   ├── health.py        # POST /health
│   ├── translate.py     # POST /translate-text
│   └── jobs.py          # POST /api/upload, GET /api/job/:id, GET /api/download/:id
│
├── fonts/               # Gujarati font (auto-downloaded)
└── storage/             # Runtime uploads & results (gitignored)
```

## Quick Start

```bash
# 1. Create virtual environment
python -m venv .venv
.venv\Scripts\activate       # Windows
# source .venv/bin/activate  # Linux/Mac

# 2. Install dependencies
pip install -r requirements.txt

# 3. Download Gujarati font
python setup_fonts.py

# 4. Start Redis
redis-server

# 5. Start Celery worker
celery -A celery_app worker --loglevel=info --concurrency=1 --pool=solo

# 6. Start FastAPI server
python main.py
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/health` | Service status & model readiness |
| `POST` | `/translate-text` | Direct text translation |
| `POST` | `/api/upload` | Upload PDF, start translation job |
| `GET` | `/api/job/{job_id}` | Poll job status & progress |
| `GET` | `/api/download/{job_id}` | Download translated PDF |

## Environment Variables

Copy `.env.example` to `.env` and configure:

```env
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/0
TORCH_NUM_THREADS=4
```

## Tech Stack

- **FastAPI** — async REST API
- **Celery + Redis** — background job queue
- **IndicTrans2** — AI4Bharat translation model (200M params)
- **pdfplumber** — PDF text extraction
- **Tesseract OCR** — scanned PDF fallback
- **WeasyPrint** — Gujarati PDF generation
