# RoadDocs AI – Assumptions & Limitations

## Assumptions
1. **Default Assignment Variant:** Because no single variant was pre-assigned in the environment, `ASSIGNMENT_VARIANT=A` (Exact Clause Retrieval) is configured as the default in `.env.example`, while Variants B, C, and D are independently implemented, selectable in the Chat UI and Settings, and covered by automated tests.
2. **Fictional Demo Dataset:** The 10 sample PDFs in `sample_data/` are fictional engineering documents created solely for local development and evaluation. They are clearly labelled `FICTIONAL DEMO` and are not official Rodic documents.
3. **Local-Only Execution:** All data (SQLite database, ChromaDB vectors, uploaded PDFs, extracted text, logs) persists locally under `storage/` without Docker, PostgreSQL, Redis, or Celery.
4. **LLM Provider:** In production/demo usage, the user supplies an OpenAI-compatible `LLM_API_KEY` or runs a local Ollama model. Automated Pytest suites and deterministic evaluation mode use `LLM_PROVIDER=mock` so tests run offline without paid API keys.

## Known Limitations
1. **Tesseract OCR Dependency:** Scanned image-only PDF pages require Tesseract OCR to be installed on Windows (and optionally configured via `TESSERACT_PATH`). If Tesseract is not installed, text-based PDFs still index normally, while scanned PDFs fail with a clear diagnostic error until Tesseract is installed.
2. **Single-Node SQLite Concurrency:** SQLite WAL mode with `busy_timeout=15000` handles typical team workloads cleanly, though very high-concurrency multi-worker writes would eventually benefit from a client-server database.

## Future Improvements
- Multi-column layout-aware PDF reading order for complex engineering drawings.
- Cross-encoder reranker for even higher Recall@5 on large 600+ page document sets.
- Batch ZIP upload for entire project document repositories.
