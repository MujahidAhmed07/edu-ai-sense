"""EduInsight AI FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import BACKEND_DIR, settings
from app.database import init_db
from app.routers import (
    auth,
    courses,
    health,
    lessons,
    recommendations,
    settings as settings_router,
    upload,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema on startup."""
    init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(upload.router)
app.include_router(courses.router)
app.include_router(recommendations.router)
app.include_router(lessons.router)
app.include_router(settings_router.router)

EXTENSION_ZIP_PATH = BACKEND_DIR / "static" / "edu-ai-sense-extension.zip"
DEMO_LESSON_PATH = BACKEND_DIR / "static" / "demo_lesson.html"


@app.get("/demo-lesson", include_in_schema=False)
def serve_demo_lesson():
    """Serve the live university demo lecture page for testing EDU AI Sense."""
    if not DEMO_LESSON_PATH.is_file():
        raise HTTPException(status_code=404, detail="Demo lesson page not found.")
    return FileResponse(str(DEMO_LESSON_PATH), media_type="text/html")


@app.get("/extension/download", tags=["extension"])
def download_extension_zip():
    """Download the packaged EDU AI Sense Chrome Extension (.zip)."""
    if not EXTENSION_ZIP_PATH.is_file():
        raise HTTPException(status_code=404, detail="Extension package not found.")
    return FileResponse(
        path=str(EXTENSION_ZIP_PATH),
        media_type="application/zip",
        filename="edu-ai-sense-extension.zip",
    )


FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if (FRONTEND_DIST / "index.html").is_file():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/", include_in_schema=False)
    def serve_frontend_root():
        """Serve the built React Staff CRM application at /."""
        return FileResponse(str(FRONTEND_DIST / "index.html"))
