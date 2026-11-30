<div align="center">
  <img src="frontend/public/icon-192.png" alt="NETRA emblem" width="84" height="84" />
  <h1>NETRA</h1>
  <p><strong>AI-Powered Political Transparency &amp; Voter Intelligence Platform for India</strong></p>
  <p><em>Know Your Leaders. Verify Their Claims.</em></p>

  <p>
    <img src="https://img.shields.io/badge/Platform-Next.js%2015%20%2B%20Flask-0f2744?style=flat-square" alt="Next.js 15 + Flask" />
    <img src="https://img.shields.io/badge/Database-PostgreSQL%20%2F%20SQLite%20WAL-1e3a5f?style=flat-square" alt="PostgreSQL / SQLite WAL" />
    <img src="https://img.shields.io/badge/Coverage-28%20States%20%2B%208%20UTs-c8922d?style=flat-square" alt="28 States + 8 UTs" />
    <img src="https://img.shields.io/badge/Languages-EN%20%7C%20%E0%A4%B9%E0%A4%BF%E0%A4%A8%E0%A5%8D%E0%A4%A6%E0%A5%80%20%7C%20%E0%A6%AC%E0%A6%BE%E0%A6%82%E0%A6%B2%E0%A6%BE-0f2744?style=flat-square" alt="Multilingual EN HI BN" />
    <img src="https://img.shields.io/badge/Tests-13%2F13%20Passing-166534?style=flat-square" alt="13/13 Passing" />
    <img src="https://img.shields.io/badge/Stance-Non--Partisan%20Civic-475569?style=flat-square" alt="Non-Partisan Civic" />
  </p>
</div>

<p align="center">
  <img src="frontend/public/parliament-hero.png" alt="NETRA Civic Architecture Banner" width="100%" />
</p>

---

## Overview

**NETRA** connects fragmented public Indian political records into an accessible, mobile-first civic research platform. Instead of relying on static sample lists or unverified slogans, voters can scan a physical campaign poster, search any MP/MLA/candidate across India, compare sworn Form 26 disclosures side by side, audit repeated campaign promises, and run source-cited **RAG research** via **Netra AI**.

Every claim is designed around **evidentiary transparency**: official election results and sworn affidavits are strictly separated from reported campaign speeches, opinions, opposition criticism, and missing data.

---

## Product Suite

| Product | Route | Core Capabilities |
| :--- | :--- | :--- |
| **Netra Scan** | `/scan` | Multilingual poster OCR (`RapidOCR` + `Tesseract` for `eng`, `hin`, `ben`), camera & drag-and-drop PWA upload, OpenCV **YuNet + SFace** facial recognition, and ranked candidate confirmation |
| **Netra Report Card** | `/candidates/[id]` | Unified dossier covering political journey timeline, sworn Form 26 assets & liabilities, criminal case disclosures, vote-share bar charts, parliamentary metrics, and provenance links |
| **Netra Promise Intelligence** | `/candidates/[id]`, `/analytics` | Discovers speeches, YouTube video transcripts, news articles, and PDF manifestos; classifies actual promises vs. opinions/criticism; clusters repeated themes and tracks constituency-level shared commitments |
| **Netra Compare** | `/compare` | Searchable, non-partisan side-by-side comparison across winning rates, declared wealth, pending criminal cases, education, parliamentary attendance, and primary sources |
| **Netra AI** | `/chat` | Candidate-aware conversational RAG assistant supporting **English, हिन्दी, and বাংলা** with NumPy TF-IDF semantic promise retrieval, multi-step news search, comparison mode, video-timestamped citations, and opt-in session consent |
| **Netra Tracker** | `/coverage` | Live SQL coverage audit across constitutional roles (`MP`, `MLA`, `MLC`, `Minister`, `Governor`, `Candidate`) and all **28 States + 8 Union Territories** with explicit gap reporting |

---

## Architecture

```mermaid
flowchart LR
    U["Voter / Researcher Mobile PWA"] --> FE["Next.js 15 + React 19 UI<br/>(/scan, /chat, /candidates, /compare, /coverage, /admin)"]
    FE -->|/api/*| API["Flask REST API<br/>(Rate Limiter, X-Admin-Key Auth)"]

    API --> VIS["Vision & OCR<br/>RapidOCR, Tesseract, OpenCV YuNet + SFace"]
    API --> RAG["Netra AI RAG Engine<br/>NumPy Semantic Search + Multi-Step RSS + Gemini"]
    API --> PI["Promise Intelligence<br/>YouTube Transcripts, PDF Manifestos, News Clustering"]
    API --> ING["India Bulk Ingestor<br/>TCPD / in-rolls / DataMeet / Wikidata SPARQL"]

    VIS & RAG & PI & ING --> DB[("SQLAlchemy + Alembic<br/>PostgreSQL / SQLite WAL")]
```

---

## National Dataset Scope & Provenance

NETRA normalizes multi-decade public civic archives into persistent candidate identities (preserving one person profile across party switches and multiple election terms via TCPD `pid` + deterministic resolution):

- **Current & Historical Lok Sabha & Assembly Archives**: [in-rolls ECI Releases](https://github.com/in-rolls/eci_results) (`GE_2024`, `AE_2023_2026`, `2022–2026` by-elections) and [TCPD Lok Dhaba](https://github.com/tcpd/tcpd-ld-data-archive) (`All_States_GE` 1962–2019, `All_States_AE` 1962–2022).
- **Rajya Sabha (Elected & Nominated)**: [TCPD Rajya Sabha Data Release](https://github.com/tcpd/rs-data-release) (`1952–2022`).
- **Form 26 Affidavits**: [DataMeet India Election Data](https://github.com/datameet/india-election-data) MyNeta CSV archives (`2004`, `2009`, `2014`) + on-demand public source enrichment.
- **Executive & Legislative Council Roles**: [Wikidata SPARQL](https://query.wikidata.org/) linking Indian Chief Ministers, Governors, Lieutenant Governors, Union Cabinet Ministers, and State Legislative Council members (`MLCs`) with Hindi/Bengali aliases and Wikimedia portraits.

### Verified Benchmark Import Totals

| Coverage Metric | Indexed Count |
| :--- | ---: |
| Unique Politicians | **494,201** |
| Unique Election Candidates | **478,251** |
| Historical Contest Records | **616,601** |
| Current / Former MPs | **803 / 7,711** |
| Current / Former MLAs | **4,771 / 31,438** |
| Ministers, Chief Ministers & Governors | **1,093** |
| Sworn Affidavits Linked | **18,605** |
| Geographic Coverage | **28 / 28 States** &bull; **8 / 8 Union Territories** |

> **Transparency Boundary**: Interactive government portals guarded by CAPTCHA or session locks (such as `affidavit.eci.gov.in`) and unstable upstream portals (`sansad.in` HTTP `500`) are registered with direct verification links rather than bypassed. Local database binaries (`*.db`) are excluded from version control and populated on demand via `/api/admin/bulk-ingest` or CLI scripts.

---

## Repository Structure

```text
.
├── backend/
│   ├── app.py                     # Flask REST API, search ranking, rate limiting & endpoints
│   ├── branding.py                # Centralized backend brand constants
│   ├── config.py                  # Env configuration (DATABASE_URL, ADMIN_API_KEY, GEMINI_API_KEY)
│   ├── models.py                  # Normalized SQLAlchemy schema (24 civic & RAG models)
│   ├── seed.py                    # Starter sample seed for clean dev/test environments
│   ├── alembic.ini & migrations/  # Schema evolution history (PostgreSQL & SQLite batch-safe)
│   ├── services/
│   │   ├── netra_ai.py            # Multilingual RAG, semantic promise search & citation builder
│   │   ├── promise_intelligence.py# Promise classification, theme clustering & rank scoring
│   │   ├── india_bulk_ingestor.py # Batched TCPD / in-rolls / DataMeet / Wikidata importers
│   │   ├── ocr_pipeline.py        # RapidOCR / Tesseract preprocessing & multilingual NER
│   │   ├── face_recognizer.py     # OpenCV YuNet detection + SFace cosine matching
│   │   ├── live_fetcher.py        # On-demand Wikidata / Wikipedia / MyNeta enrichment
│   │   ├── source_registry.py     # Expandable source discovery & health probe engine
│   │   ├── sync_engine.py         # Background DataSyncJob runner with backoff retries
│   │   └── deduplicator.py        # Bucketed duplicate detection & non-destructive merging
│   └── tests/test_api.py          # Pytest integration suite (13 end-to-end API tests)
└── frontend/
    ├── public/                    # PWA manifest, Service Worker, NETRA SVG favicon & PNG icons
    └── src/
        ├── lib/                   # Centralized branding.ts, typed API client, TypeScript contracts
        ├── components/            # Navbar, NetraLogo, NetraChatWorkspace, CandidateAvatar, Icons
        └── app/                   # /, /scan, /candidates/[id], /compare, /chat, /coverage, /analytics, /admin
```

---

## Quick Start

### Prerequisites
- **Python 3.11+**
- **Node.js 20+** and `npm`
- Optional: **PostgreSQL 15+** (defaults to local SQLite WAL if `DATABASE_URL` is omitted), **Tesseract OCR** (`eng`, `hin`, `ben` packs — automatic fallback to bundled `rapidocr-onnxruntime` when absent)

### 1. Configure Environment (`backend/.env`)

```powershell
cd backend
Copy-Item .env.example .env
```

Edit `backend/.env` with your local credentials (**never commit `.env` files**):

```env
DATABASE_URL=sqlite:///poster_report_card.db
ADMIN_API_KEY=<generate-a-strong-random-secret>
GEMINI_API_KEY=           # Optional: enables LLM grounded synthesis in Netra AI
CHAT_RATE_LIMIT_PER_MIN=25
```

### 2. Start Backend API

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe app.py
```

The backend API listens on `http://localhost:5000`. Verify health and run the automated test suite:

```powershell
.\backend\.venv\Scripts\pytest.exe backend\tests\test_api.py -v
```

### 3. Start Frontend PWA

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` in your browser (installable as a mobile PWA with camera capture on Android/iOS).

---

## Free Cloud Deployment ($0/month)

NETRA includes ready-to-deploy blueprints for completely free cloud hosting:

### Option A: 1-Click Free Blueprint on Render (Frontend + Docker Backend + PostgreSQL)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/officialjisanhalder-art/netra)

`render.yaml` provisions all three free-tier services automatically:
- `netra-db` — Managed Free PostgreSQL
- `netra-api` — Python 3.11 + Gunicorn container (`backend/Dockerfile`) running Alembic migrations on boot and `AUTO_BOOTSTRAP_INDIA=true` (~40k recent Indian MPs/MLAs/2024 ECI results synced automatically)
- `netra-web` — Next.js 15 PWA with `BACKEND_INTERNAL_URL` wired privately to `netra-api`

### Option B: Vercel Free (Frontend) + Hugging Face Spaces Free Docker (Backend, 16 GB RAM)
Recommended for heavier OpenCV + RapidOCR workloads without free-tier RAM limits:
1. **Backend (`backend/`)**: Create a free **Docker Space** on Hugging Face Spaces (`2 vCPU, 16 GB RAM, $0`), set `PORT=7860`, `ADMIN_API_KEY`, `AUTO_BOOTSTRAP_INDIA=true` (and optional `DATABASE_URL` from Neon/Supabase Free PostgreSQL), and point it at `backend/Dockerfile`.
2. **Frontend (`frontend/`)**: Import `officialjisanhalder-art/netra` on **Vercel Hobby ($0)** with Root Directory `frontend`, and set environment variable `BACKEND_INTERNAL_URL=https://<your-space>.hf.space`.

---

## Core API Endpoints

| Method & Path | Access | Purpose |
| :--- | :--- | :--- |
| `GET /api/health`, `GET /api/brand` | Public | Service status & centralized NETRA branding payload |
| `GET /api/candidates`, `/api/candidates/<id>` | Public | Ranked search (`q`, `state`, `party`, `role_category`, `house`, `is_current`) & full report cards |
| `GET /api/compare?a=<id>&b=<id>` | Public | Side-by-side factual record comparison |
| `POST /api/scan` | Public | Poster OCR + OpenCV facial recognition matching |
| `GET /api/coverage`, `GET /api/states` | Public | National counts & 28 States / 8 UTs coverage breakdown |
| `GET /api/analytics`, `GET /api/promises/analytics` | Public | Party, verification, state & promise fulfillment analytics |
| `POST /api/chat/message` | Rate-limited | **Netra AI** RAG research, citations & transparency audit |
| `GET /api/chat/suggestions`, `GET /api/chat/source-inspect` | Public | Contextual multilingual prompts & citation metadata modal |
| `GET`, `DELETE /api/chat/session/<token>` | Public | Retrieve or wipe user-consented chat sessions |
| `POST /api/admin/bulk-ingest`, `/api/admin/sources/discover` | `X-Admin-Key` | Discover online datasets & enqueue national sync jobs |
| `GET`, `PUT /api/admin/conflicts` | `X-Admin-Key` | Review & resolve ambiguous cross-source candidate matches |

---

## Centralized Branding

All product names, titles, taglines, color tokens, and PWA metadata are managed from two single-source modules:
- **Backend**: [backend/branding.py](backend/branding.py) (`APP_NAME`, `APP_TAGLINE`, `APP_API_SERVICE_NAME`)
- **Frontend**: [frontend/src/lib/branding.ts](frontend/src/lib/branding.ts) (`NEXT_PUBLIC_APP_NAME`)

---

## Civic Neutrality & Privacy Safeguards

- **Non-Partisan Guarantee**: No endorsement recommendations, candidate scoring verdicts, or partisan color identities; pending criminal cases explicitly carry legal presumption-of-innocence notices.
- **No Fabricated Evidence**: Missing fields explicitly state *"Not available in verified sources"* and **Netra AI** outputs an explicit **Unavailable Info** list alongside citations.
- **Consent-First Conversations**: Chat transcripts are kept ephemeral unless the user explicitly enables session storage consent, and can be deleted anytime.
- **Ephemeral Poster Uploads**: Uploaded poster images are discarded by default unless explicitly saved (`keep_image=true`) and can be deleted immediately via `DELETE /api/scan/<scan_id>`.
