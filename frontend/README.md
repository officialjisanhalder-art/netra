# NETRA Web Application (Next.js 15 + PWA)

Frontend interface for **NETRA** — India's AI-powered political transparency and voter intelligence platform featuring:
- **Netra Scan** (`/scan`): Poster OCR + OpenCV YuNet/SFace facial recognition
- **Netra Report Card** (`/candidates/[id]`): Verified affidavits, elections, parliamentary records & provenance
- **Netra Promise Intelligence** (`/candidates/[id]`, `/analytics`): Repeated promises & fulfillment verification
- **Netra Compare** (`/compare`): Side-by-side leader comparison
- **Netra AI** (`/chat`): Multilingual (`en`, `hi`, `bn`) source-cited RAG political research assistant
- **Netra Tracker** (`/coverage`): Live coverage audit across all 28 Indian States & 8 Union Territories

## Local Run
```bash
npm install
npm run dev
```
Configure `BACKEND_INTERNAL_URL` (default `http://127.0.0.1:5000`) or `NEXT_PUBLIC_APP_NAME` via environment variables without committing secrets.
