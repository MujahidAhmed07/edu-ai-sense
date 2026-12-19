# EduInsight AI + EDU AI Sense

**EduInsight AI + EDU AI Sense** is a privacy-first curriculum intelligence platform and Chrome Manifest V3 extension that helps university staff pinpoint at-risk courses, weak syllabus topics, outdated material, and placeholder/junk lesson content—without ever storing or sending raw student IDs to AI.

- **Live Web App:** https://edu-ai-sense.onrender.com/
- **Live Demo Lesson Page:** https://edu-ai-sense.onrender.com/demo-lesson
- **Chrome Extension (.zip):** https://edu-ai-sense.onrender.com/extension/download
- **GitHub Repository:** https://github.com/MujahidAhmed07/edu-ai-sense

---

## Core Features

1. **Privacy-First CSV Marks Upload & Column Mapping**
   - Staff map institution CSV columns in the browser and upload student marks.
   - Student IDs are anonymised with salted HMAC-SHA256 before storage—original IDs are never saved, logged, or sent to AI.
2. **Subject Risk Ranking, Weak Topics & Content Quality**
   - Ranks courses by failure rate, average mark, and multi-semester trend (`pandas` + `scikit-learn` LogisticRegression, with an automatic `<30` record small-data guardrail).
   - Evaluates syllabus currency (e.g., flagging missing modern topics like `NoSQL` in `DB202`).
3. **Dual AI Providers + Live Reference Research**
   - Supports both **OpenRouter** (`openrouter/free`) and **Nebius Token Factory** (`zai-org/GLM-5.4`) configurable in `.env` or the **Settings** tab, with deterministic rule-based fallback.
   - Cross-checks topics against live Wikipedia MediaWiki reference lookups and drops unverified links or evidence-less recommendations.
4. **EDU AI Sense Chrome Extension (Manifest V3)**
   - Reads visible lesson content on allow-listed domains (`localhost`, `127.0.0.1`, `edu-ai-sense.onrender.com`, `en.wikipedia.org`, or any user-approved domain).
   - Automatically detects matching course & syllabus topic (displays `"Topic not confirmed"` below `0.6` confidence).
   - **Teacher Content Audit**: classifies findings into **Un-Used Content**, **Needs Improvement Content**, and **Outdated Content** (both in the extension side panel and on the **Lessons & Topics** CRM page).
   - **Red Alert Junk Detector**: flags placeholder/filler content such as *Lorem ipsum*.
   - **Auto-Analyze & Agent Updates**: optional toggle automatically scans allow-listed pages on navigation and applies reversible client-side page updates/cleanups when fixes are needed (never writes back to university systems).
5. **Supabase Analysis Tracking & Roadmap**
   - Tracks lesson analyses (`Valid`, `Fake`, `Abandoned/Outdated`, `Useless`) locally and syncs to Supabase when configured (`backend/supabase_schema.sql`).
   - Includes the **Roadmap** tab previewing **Curriculum GPS** & the **Curriculum Impact Simulator**.

---

## Repository Structure

- `backend/` — FastAPI app (`app/main.py`, `routers/`, `services/`, `models/`, `prompts/`, `tests/`, `static/`, `supabase_schema.sql`, `requirements.txt`)
- `frontend/` — React + Vite + Recharts Staff CRM (`src/pages/`, `src/components/`, `src/api/`, committed `dist/` served by FastAPI at `/`)
- `data/` — Synthetic dataset scripts (`generate_demo_data.py`, `generate_1000_historical_csv.py`, `demo_marks.csv`, `historical_1000_marks.csv`)
- `requirements.txt` — Root Python requirements chaining `-r backend/requirements.txt`

---

## Local Setup & Run

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe ..\data\generate_demo_data.py --seed-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend (Development Mode)
```powershell
cd frontend
npm install
npm run dev
```

For production single-URL serving through FastAPI (`/`), build the frontend bundle so `frontend/dist` stays up to date:
```powershell
cd frontend
npm run build
```

Sign in with the demo staff account:
- **Email:** `staff@eduinsight.edu`
- **Password:** `staff1234`

Configure `OPENROUTER_API_KEY`, `NEBIUS_API_KEY`, and optional `SUPABASE_URL` / `SUPABASE_KEY` in `backend/.env` or inside the **Settings** tab of the Staff UI.

### 3. Chrome Extension
1. Download the `.zip` from `/extension/download` (or use the sibling `Edu AI sense Extension/` folder).
2. Open `chrome://extensions`, enable **Developer mode**, and click **Load unpacked**.
3. Open the side panel, accept the first-use privacy notice, and click **Analyze Visible Content** (or enable **Auto-Analyze Pages**).

### 4. Run Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
*(Runs 23 unit & API tests across auth, CSV validation, anonymisation, risk ranking, small-data guardrails, AI providers, lesson auto-detection, Teacher Content Audit, and Supabase tracking.)*

---

## Deploy on Render (Single Web Service)

- **Root Directory:** *(leave blank — repo root)*
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python data/generate_demo_data.py --seed-db && uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`
- **Environment Variables:** `PYTHON_VERSION=3.11.11`, `SECRET_KEY`, `ID_HASH_SALT`, `AI_PROVIDER=openrouter`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL=openrouter/free`, `NEBIUS_API_KEY` (optional), `SUPABASE_URL` (optional), `SUPABASE_KEY` (optional).
