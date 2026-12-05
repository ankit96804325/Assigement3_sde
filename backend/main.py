import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import admin, auth, chat, documents
from app.core.config import settings
from app.core.database import check_fts5_available, get_db
from app.documents.pdf_processor import find_tesseract_executable
from app.rag.vector_store import get_chroma_collection

app = FastAPI(
    title="RoadDocs AI – Intelligent Project Document Assistant",
    description="Enterprise RAG & Document Intelligence API for Road Construction Projects (No Docker).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(admin.router)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    sqlite_ok = False
    fts5_ok = False
    try:
        db.execute(text("SELECT 1"))
        sqlite_ok = True
        fts5_ok = check_fts5_available(db)
    except Exception:
        sqlite_ok = False

    chroma_ok = False
    chroma_count = 0
    try:
        col = get_chroma_collection()
        chroma_count = col.count()
        chroma_ok = True
    except Exception:
        chroma_ok = False

    tess_path = find_tesseract_executable()

    return {
        "status": "ok" if (sqlite_ok and chroma_ok) else "degraded",
        "app": settings.APP_NAME,
        "demo_mode": settings.DEMO_MODE,
        "services": {
            "sqlite": sqlite_ok,
            "sqlite_fts5": fts5_ok,
            "chromadb": chroma_ok,
            "chromadb_chunks": chroma_count,
            "tesseract_ocr": tess_path is not None,
            "tesseract_path": tess_path,
        },
    }


@app.get("/api/config/public")
def public_config():
    return {
        "app_name": settings.APP_NAME,
        "demo_mode": settings.DEMO_MODE,
        "assignment_variant": settings.ASSIGNMENT_VARIANT,
    }
