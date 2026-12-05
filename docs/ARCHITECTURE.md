# RoadDocs AI – System Architecture

## 1. High-Level Overview
RoadDocs AI uses a local-first, Docker-free 3-process architecture on Windows:
1. **Next.js Frontend (`localhost:3000`):** React/TypeScript SaaS UI with PDF.js canvas viewer and SSE streaming client.
2. **FastAPI Backend (`localhost:8000`):** REST API, JWT authentication, RBAC enforcement, Hybrid RAG orchestrator, Amendment Resolution Engine, and Variant A/B/C/D handlers.
3. **Persistent Python Background Worker:** Polls SQLite `indexing_jobs` table, extracts PDF text/tables/OCR, chunks content, generates Sentence Transformer embeddings, and updates ChromaDB + SQLite FTS5.

## 2. RAG & Security Workflow
1. User submits a question (and optional `as_on_date` or `variant`).
2. Backend authenticates JWT and computes `authorized_package_ids` (`ADMIN`/`HEAD_OFFICE` -> all; `ENGINEER` -> assigned packages + `ALL`).
3. **Pre-Retrieval Security Filtering:**
   - ChromaDB `query()` filters on `is_active == True` and `package_id IN authorized_package_ids`.
   - SQLite FTS5 / LIKE keyword search and exact clause lookup filter on `DocumentVersion.is_active == True`, `Document.is_active == True`, and `Document.package_id IN authorized_package_ids`.
4. **Amendment Resolution Engine:** Finds any authorized active circulars amending detected clauses (respecting `as_on_date`), marks superseded clauses, and injects the latest applicable circular passages.
5. **Variant Handler (A/B/C/D):** Applies variant-specific retrieval/prompting rules.
6. **Grounded Generation:** Only authorized passages are sent to the configured LLM (`openai` or `ollama`). Citations are constructed from backend retrieval metadata, never trusted from LLM text alone.
