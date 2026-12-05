# RoadDocs AI – Intelligent Project Document Assistant

RoadDocs AI is a full-stack, Docker-free, enterprise-grade Retrieval-Augmented Generation (RAG) web application built for road construction project document management, compliance verification, and engineering Q&A.

> **Demo Mode Notice:** The repository includes a fictional demo dataset (`*_Demo.pdf`) in `sample_data/` for local development and evaluation. These files are **not** official Rodic documents.

---

## Key Features
- **Zero-Docker Windows Native Architecture:** Runs directly on Windows 10/11 with Python, Node.js, SQLite (WAL + FTS5), ChromaDB, and a persistent Python background worker—no Docker, PostgreSQL, Redis, or Celery required.
- **Grounded RAG Chatbot with Streaming:** Answers strictly from authorized uploaded PDFs using hybrid search (ChromaDB semantic search + SQLite FTS5 keyword search + exact clause lookup).
- **Interactive PDF.js Citation Viewer:** Clicking any citation opens the exact PDF page with zoom/navigation controls and highlights the cited passage using extracted PyMuPDF / Tesseract OCR bounding boxes.
- **Amendment Resolution Engine (Latest Circular Wins):** Automatically resolves official circulars amending specification or contract clauses, compares effective dates, and distinguishes current rules from superseded rules.
- **Package-Based Access Control:** Enforces `ADMIN`, `ENGINEER`, and `HEAD_OFFICE` roles. Package filtering is applied inside ChromaDB and SQLite retrieval queries *before* any text reaches the LLM, and on every PDF download/view endpoint.
- **Document Replacement & Version Control:** Stages new PDF versions in the background and atomically swaps active versions only after indexing succeeds, removing old-version embeddings from ChromaDB.
- **Configurable Assignment Variants (A, B, C, D):**
  - **Variant A (Default):** Exact Clause Retrieval
  - **Variant B:** Table Reasoning
  - **Variant C:** Historical As-On Date
  - **Variant D:** Conflicting Documents

---

## Technology Stack
- **Frontend:** Next.js 15, React 19, TypeScript, Tailwind CSS, Lucide Icons, PDF.js (`pdfjs-dist`)
- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy, Alembic
- **Database & Vector Store:** SQLite (WAL mode + FTS5), ChromaDB persistent local storage
- **AI & Embeddings:** Sentence Transformers (`all-MiniLM-L6-v2`), OpenAI-compatible LLM API, Ollama local model support
- **PDF & OCR:** PyMuPDF (`fitz`), `pdfplumber`, `pytesseract`, Tesseract OCR
- **Testing:** Pytest, Playwright

---

## One-Time Prerequisites (Windows)
1. **Python 3.11+** – [python.org/downloads](https://www.python.org/downloads/) (Check *"Add Python to PATH"*).
2. **Node.js 18+ LTS** – [nodejs.org](https://nodejs.org/) (includes `npm`).
3. **Tesseract OCR** (for scanned PDF pages) – [UB-Mannheim Tesseract Windows Installer](https://github.com/UB-Mannheim/tesseract/wiki). Install to `C:\Program Files\Tesseract-OCR` or set `TESSERACT_PATH` in `.env`.

---

## Quick Start (VS Code & Windows)
Open the `RoadDocs-AI` folder in VS Code and run:
```bat
setup.bat
start.bat
```
- **Frontend UI:** http://localhost:3000
- **Backend API:** http://localhost:8000
- **Swagger / OpenAPI Docs:** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health

To stop only RoadDocs AI processes safely without touching databases or uploaded files:
```bat
stop.bat
```

---

## Demo Accounts (Local Development Only)
| Role | Email | Password | Package Access |
|---|---|---|---|
| Admin | `admin@roaddocs.local` | `Admin@RoadDocs2026` | All Packages + Admin |
| Package 1 Engineer | `engineer1@roaddocs.local` | `Eng1@RoadDocs2026` | Package 1 + ALL |
| Package 2 Engineer | `engineer2@roaddocs.local` | `Eng2@RoadDocs2026` | Package 2 + ALL |
| Head Office | `headoffice@roaddocs.local` | `HeadOffice@RoadDocs2026` | All Packages |

---

## Environment Configuration (`.env`)
Copy `.env.example` to `.env` (done automatically by `setup.bat`):
- `LLM_PROVIDER`: `openai` (default), `ollama`, or `mock` (testing only)
- `LLM_MODEL`: `gpt-4o-mini` (or e.g. `llama3.1` for Ollama)
- `LLM_API_KEY`: Your OpenAI-compatible API key
- `LLM_BASE_URL`: `https://api.openai.com/v1`
- `OLLAMA_BASE_URL`: `http://localhost:11434`
- `ASSIGNMENT_VARIANT`: `A` (default), `B`, `C`, or `D`
- `TESSERACT_PATH`: Optional explicit path to `tesseract.exe`

---

## Running Automated Tests & Evaluation
### Backend Unit & Integration Tests (Pytest)
```bat
.venv\Scripts\python.exe -m pytest backend\tests -v
```
### Evaluation Benchmark (26 Questions)
```bat
.venv\Scripts\python.exe backend\app\evaluation\run_evaluation.py
```
Reports are generated in `evaluations/reports/` (`evaluation_report.json`, `evaluation_report.csv`, `evaluation_summary.md`).

### Frontend E2E Tests (Playwright)
With the app running (`start.bat`):
```bat
cd frontend
npx playwright test
```

---

## Additional Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Database Schema](docs/DATABASE_SCHEMA.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Testing Guide](docs/TESTING.md)
- [Demo & Screen Recording Script](docs/DEMO_SCRIPT.md)
- [Assumptions & Limitations](docs/ASSUMPTIONS.md)
- [Evaluation Results](docs/EVALUATION_RESULTS.md)
