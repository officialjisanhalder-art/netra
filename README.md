# NETRA

> **India's AI-Powered Political Transparency & Voter Intelligence Platform**

NETRA transforms campaign posters, election affidavits, parliamentary logs, news reports, and public speeches into structured, source-cited intelligence for Indian voters.

## Core Products

- **Netra Scan**: Multilingual campaign poster OCR (`eng`, `hin`, `ben`) + OpenCV YuNet/SFace facial recognition with instant candidate matching.
- **Netra Report Card**: Unified candidate dossier covering education, sworn Form 26 assets & liabilities, criminal case disclosures, election win/loss history, and parliamentary activity.
- **Netra Promise Intelligence**: Automated discovery, extraction, semantic clustering, and fulfillment verification across speeches, videos, news interviews, and party manifestos.
- **Netra Compare**: Neutral, side-by-side comparison across two or more candidates backed by primary public records.
- **Netra AI**: Candidate-aware, multilingual (`en`, `hi`, `bn`) RAG political research assistant with clickable source citations, semantic promise search, multi-step research, and verified-fact vs. claim separation.
- **Netra Tracker**: National database coverage and provenance tracker spanning current & former MPs, MLAs, MLCs, Ministers, Governors, and candidates across all 28 States and 8 Union Territories.

## Architecture

- **Frontend (`frontend/`)**: Next.js 15, React 19, TypeScript, Tailwind CSS v4 (mobile-first, installable PWA).
- **Backend (`backend/`)**: Python 3.11+, Flask REST API, SQLAlchemy + Alembic migrations (PostgreSQL via `DATABASE_URL` or local SQLite WAL for development).
- **AI & Vision (`backend/services/`)**: `netra_ai.py` (RAG + semantic vector search + multi-step live research + rate limiting), `promise_intelligence.py`, `ocr_pipeline.py`, `face_recognizer.py`, `india_bulk_ingestor.py`.

## Quick Start

### 1. Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe app.py
```
The API starts at `http://localhost:5000`.

Run backend tests:
```powershell
.\backend\.venv\Scripts\pytest.exe backend\tests\test_api.py -v
```

### 2. Frontend
```powershell
cd frontend
npm run dev
```
Open `http://localhost:3000` in your browser.

## Centralized Branding & Environment Variables
- **Backend branding**: `backend/branding.py` (overridable via `APP_NAME`, `APP_TAGLINE`, `APP_API_SERVICE_NAME`).
- **Frontend branding**: `frontend/src/lib/branding.ts` (overridable via `NEXT_PUBLIC_APP_NAME`).
- **Environment**: See `backend/.env.example` (`DATABASE_URL`, `ADMIN_API_KEY`, `GEMINI_API_KEY`, `CHAT_RATE_LIMIT_PER_MIN`, `UPLOAD_DIR`).
