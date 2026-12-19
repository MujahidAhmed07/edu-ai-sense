# EduInsight AI — Backend & Staff CRM Dashboard

EduInsight AI analyses historical student marks (with cryptographic student ID anonymisation), ranks courses by failure risk and multi-semester trends, evaluates syllabus content quality, and generates evidence-backed curriculum recommendations using **Nebius Token Factory** (`zai-org/GLM-5.4`) + live reference research (with rule-based fallback).

## Project Structure

- `backend/` — Python FastAPI backend (`app/main.py`, `routers/`, `services/`, `models/`, `prompts/`, `tests/`)
- `frontend/` — React (Vite + Recharts) Staff CRM dashboard (`src/pages/`, `src/components/`, `src/api/`)
- `data/` — Synthetic demo dataset generator (`generate_demo_data.py`) and sample CSVs

## Setup & Run

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe ..\data\generate_demo_data.py --seed-db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend
```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173/` and sign in with the demo staff account:
- Email: `staff@eduinsight.edu`
- Password: `staff1234`

You can configure `NEBIUS_API_KEY` in `backend/.env` or directly in the **AI Settings** tab of the Staff UI.

### 3. Run Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
