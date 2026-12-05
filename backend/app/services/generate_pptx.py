from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor


def build_presentation(output_path: Path, eval_summary: dict | None = None) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    BLUE = RGBColor(37, 99, 235)
    DARK = RGBColor(15, 23, 42)
    MUTED = RGBColor(71, 85, 105)

    def add_slide(title_text: str, bullets: list[str], subtitle: str = ""):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        title = slide.shapes.title
        title.text = title_text
        for p in title.text_frame.paragraphs:
            p.font.size = Pt(30)
            p.font.bold = True
            p.font.color.rgb = DARK

        body = slide.placeholders[1]
        tf = body.text_frame
        tf.clear()
        if subtitle:
            p0 = tf.paragraphs[0]
            p0.text = subtitle
            p0.font.size = Pt(16)
            p0.font.bold = True
            p0.font.color.rgb = BLUE

        for idx, b in enumerate(bullets):
            p = tf.paragraphs[0] if (idx == 0 and not subtitle) else tf.add_paragraph()
            p.text = b
            p.level = 0
            p.font.size = Pt(18)
            p.font.color.rgb = MUTED
            p.space_after = Pt(10)

    # Slide 1: Title
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "RoadDocs AI – Intelligent Project Document Assistant"
    s1.placeholders[1].text = (
        "Full Stack Developer Case Study Assignment No. 3\n"
        "Zero-Docker Windows Enterprise RAG Platform"
    )

    # Slide 2: Problem Statement
    add_slide(
        "Problem Statement",
        [
            "Road construction projects generate 25+ complex PDFs (600+ pages): Contract Conditions, Technical Specs, Quality Manuals, Circulars, and Meeting Minutes.",
            "Engineers waste hours manually searching across scanned pages, tables, and superseded clauses.",
            "Applying an outdated specification instead of the latest Circular creates costly compliance errors.",
            "Strict package-level confidentiality is required (Package 1 engineers must not see Package 2 restricted minutes).",
        ],
    )

    # Slide 3: Proposed Solution
    add_slide(
        "Proposed Solution – RoadDocs AI",
        [
            "AI-powered RAG chatbot that answers strictly from authorized project PDFs.",
            "Every factual claim includes exact Document Name, 1-based Page Number, and clickable PDF.js highlight.",
            "Amendment Resolution Engine automatically applies the latest effective Circular.",
            "Runs natively on Windows 10/11 without Docker, PostgreSQL, Redis, or Celery.",
        ],
    )

    # Slide 4: Technology Stack
    add_slide(
        "Technology Stack (No Docker)",
        [
            "Frontend: Next.js 15, React 19, TypeScript, Tailwind CSS, Lucide Icons, PDF.js.",
            "Backend: Python 3.11+, FastAPI, Pydantic, SQLAlchemy, Alembic.",
            "Storage: SQLite (WAL mode + FTS5) & ChromaDB persistent local vector store.",
            "AI & PDF: Sentence Transformers (all-MiniLM-L6-v2), OpenAI-compatible / Ollama LLMs, PyMuPDF, pdfplumber, Tesseract OCR.",
            "Worker & Testing: SQLite-backed Python background worker, Pytest, Playwright.",
        ],
    )

    # Slide 5: System Architecture
    add_slide(
        "System Architecture",
        [
            "3-Process Local Architecture managed safely via setup.bat, start.bat, and stop.bat.",
            "Next.js UI (localhost:3000) communicates with FastAPI (localhost:8000) via JWT & SSE streaming.",
            "Persistent Python Worker polls SQLite indexing_jobs, recovers crashed jobs on startup, and indexes PDFs without blocking the API.",
            "All PDFs, extracted text, OCR output, SQLite DB, and ChromaDB embeddings persist locally under storage/.",
        ],
    )

    # Slide 6: RAG Workflow
    add_slide(
        "Hybrid RAG Workflow",
        [
            "1. Authenticate user & compute authorized_package_ids.",
            "2. Hybrid Retrieval: ChromaDB semantic search + SQLite FTS5 keyword search + exact clause lookup.",
            "3. Pre-retrieval security filtering applied inside ChromaDB and SQLite queries.",
            "4. Amendment Resolution Engine checks effective dates and marks superseded clauses.",
            "5. Variant Handler (A/B/C/D) applies exact-clause, table, as-on-date, or conflict logic.",
            "6. Grounded LLM generation with backend-verified citations.",
        ],
    )

    # Slide 7: PDF Processing & OCR
    add_slide(
        "PDF Processing, Tables & OCR Pipeline",
        [
            "PyMuPDF extracts text, 1-based page numbers, and word/block bounding boxes.",
            "pdfplumber extracts structured tables, keeping headers together with their rows.",
            "Scanned image-only pages are detected automatically and processed via Tesseract OCR with scaled bounding boxes.",
            "Clause-aware chunking preserves numbered clauses (e.g., 4.12.3) and uses deterministic chunk IDs.",
        ],
    )

    # Slide 8: Citation & Amendment System
    add_slide(
        "Citations, PDF.js Highlighting & Amendments",
        [
            "Clicking any citation opens the exact PDF page in the split-pane PDF.js viewer.",
            "Bounding-box overlays highlight the cited passage directly on the rendered PDF canvas.",
            "Latest Circular Wins: Circular 01 (effective 2026-09-01) supersedes original Clause 4.12.3.",
            "Document Replacement: New versions are staged and activated atomically; old embeddings are purged from ChromaDB.",
        ],
    )

    # Slide 9: Package-Based Security
    add_slide(
        "Package-Based Access Control",
        [
            "Three Roles: ADMIN, ENGINEER (assigned packages + ALL), HEAD_OFFICE (all packages).",
            "PBKDF2-HMAC-SHA256 password hashing + JWT authentication.",
            "Security filtering happens BEFORE retrieval results reach the LLM.",
            "Direct PDF viewing/download endpoints (/api/documents/{id}/pdf) validate package permissions on every request.",
        ],
    )

    # Slide 10: Evaluation & Testing Results
    recall = eval_summary.get("retrieval_recall_at_5", "N/A") if eval_summary else "N/A"
    cit_rate = eval_summary.get("citation_success_rate", "N/A") if eval_summary else "N/A"
    total_q = eval_summary.get("total_questions", 26) if eval_summary else 26
    add_slide(
        "Evaluation & Automated Testing Results",
        [
            f"Benchmark Dataset: {total_q} engineering evaluation questions across Contract, Specs, Tables, Circulars, and Packages.",
            f"Retrieval Recall@5: {recall}% (measured in deterministic evaluation run).",
            f"Citation Success Rate: {cit_rate}% (measured in deterministic evaluation run).",
            "Pytest Suite: Covers PDF extraction, OCR, tables, RBAC security, amendments, replacement, worker recovery, and Variants A–D.",
            "Playwright E2E Suite: Verifies login, dashboard, document navigation, and role-based UI.",
        ],
    )

    # Slide 11: Application Demo Scenarios
    add_slide(
        "Panel Demonstration Scenarios",
        [
            "Test 1 (Latest Circular): Clause 4.12.3 resolves to Circular 01 (1 test per 500 sqm).",
            "Test 2 (Package Security): Package 1 Engineer cannot access Package 2 restricted minutes.",
            "Test 3 (No Answer): Out-of-scope queries return a clear grounded refusal.",
            "Test 4 (OCR): Scanned Page 2 memo extracted and cited accurately.",
            "Test 5 (Table): DBM testing frequency (1 per 700 tonnes) extracted from Page 3 table.",
            "Test 6 (Corrected Document): v2.0 replacement removes v1.0 from search.",
        ],
    )

    # Slide 12: Conclusion & Future Scope
    add_slide(
        "Conclusion & Future Scope",
        [
            "RoadDocs AI delivers a complete, verifiable, Docker-free engineering document assistant on Windows.",
            "Ensures zero hallucinated citations, strict package isolation, and automatic circular compliance.",
            "Future Scope: Cross-encoder reranking, multi-column CAD/drawing OCR, and batch ZIP ingestion.",
        ],
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    return output_path


if __name__ == "__main__":
    import json
    import sys

    root = Path(__file__).resolve().parents[3]
    rep_file = root / "evaluations" / "reports" / "evaluation_report.json"
    summary = json.loads(rep_file.read_text(encoding="utf-8")) if rep_file.exists() else None
    out = build_presentation(root / "docs" / "RoadDocs_AI_Presentation.pptx", summary)
    print(f"Generated presentation: {out}")
